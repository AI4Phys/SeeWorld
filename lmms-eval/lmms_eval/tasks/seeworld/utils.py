from __future__ import annotations

from lmms_eval.tasks.seeworld.sampling import sample_video
import math
from decimal import Decimal
from pathlib import Path
from typing import Optional
from lmms_eval.tasks.seeworld.answer_parser import extract_numeric, strip_thinking, implicit_answer_unit
from lmms_eval.tasks.seeworld.l1_precision import instruction as precision_instruction, judge as precision_judge, target_value


ZERO_GT_EPS = 1e-12
ZERO_ABS_TOL = 1e-12


def doc_to_text(doc: dict) -> str:
    """Build the user-facing question without changing the source QA text."""
    question = doc["prompt_text"]
    if str(doc["modality"]) == "L1":
        instruction = precision_instruction(doc)
        return question.rstrip() + "\n" + instruction
    return question


def system_prompt(doc):
    if doc["level"] == 1:
        name = "system_prompt.txt"
    elif doc.get("task_type") in ("distance_estimation", "depth") or doc["question_id"].startswith("depth__"):
        name = "system_prompt_distance_estimation.txt"
    else:
        name = "system_prompt_video.txt"
    return Path(__file__).with_name(name).read_text(encoding="utf-8").strip()


def doc_to_messages(doc: dict):
    content = [{"type": "text", "text": doc_to_text(doc)}]
    modality = str(doc["modality"])
    if modality in {"l2", "l3"}:
        frame_paths, frame_times, _ = sample_video(doc["video_path"])
        content.append(
            {
                "type": "text",
                "text": (
                    "The following images are sampled frames from the complete video. "
                    "The timestamp of each selected source frame is shown below. "
                    "Time starts at the first video frame. Frames are in chronological order."
                ),
            }
        )
        for index, (frame_path, time_s) in enumerate(zip(frame_paths, frame_times)):
            content.append({"type": "text", "text": f"Frame {index:03d} | t = {time_s:.3f} s"})
            content.append({"type": "image", "url": frame_path})
    return [
        {"role": "system", "content": [{"type": "text", "text": system_prompt(doc)}]},
        {"role": "user", "content": content},
    ]


def _numeric_correct(pred: Optional[float], gt: float, rel_tol: float) -> bool:
    if pred is None or not math.isfinite(pred):
        return False
    # Exact L1 accuracy must bypass both zero-GT tolerance and the epsilon
    # used at relative-tolerance boundaries. Do not round either value here.
    if rel_tol == 0:
        return pred == gt
    diff = abs(pred - gt)
    if abs(gt) <= ZERO_GT_EPS:
        return diff <= ZERO_ABS_TOL
    relative_error = diff / abs(gt)
    return relative_error <= rel_tol or math.isclose(relative_error, rel_tol, rel_tol=0, abs_tol=1e-12)


def prepare(row):
    level = row["level"]
    doc = dict(modality=("L1", "l2", "l3")[level - 1], prompt_text=row["problem"],
               gt_answer=float(Decimal(str(row["answer_coefficient"])).scaleb(int(row["answer_exponent"]))),
               gt_unit=row["unit"])
    return doc


def process_docs(dataset):
    from datasets import concatenate_datasets, load_dataset

    # Load each level separately because L1 has no video paths.
    levels = [dataset]
    for level in (2, 3):
        path = f"SeeWorld/data/L{level}.jsonl"
        levels.append(load_dataset("json", data_files=path, split="train"))
    return concatenate_datasets(levels).map(prepare)


def doc_to_visual(doc):
    return sample_video(doc["video_path"])[0] if doc["level"] != 1 else []


def doc_to_target(doc):
    if doc["level"] != 1:
        return str(doc["gt_answer"])
    target = target_value(doc)
    # A trailing zero in a whole number (e.g. 100) hides the required precision.
    if target and target.as_tuple().exponent == 0 and target.as_tuple().digits[-1] == 0:
        return format(target, "E")
    return str(target)


def process_results(doc, results):
    text = strip_thinking(results[0])
    if "[LMMS_EVAL_TRUNCATED]" in text or "[LMMS_EVAL_REQUEST_FAILED" in text:
        correct = 0
    elif doc["level"] == 1:
        correct = int(precision_judge(text, doc)["correct"])
    else:
        value = extract_numeric(text, doc["gt_unit"], implicit_answer_unit(doc))
        correct = int(_numeric_correct(value, doc["gt_answer"], 0.10))
    return {"overall": correct, **{f"l{i}": (correct, int(doc["level"] == i)) for i in (1, 2, 3)}}


def level_accuracy(rows):
    count = sum(selected for _, selected in rows)
    return sum(hit * selected for hit, selected in rows) / count if count else None
