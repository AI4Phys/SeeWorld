import math
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2


def frame_indices(count, fps):
    duration = count / fps
    if 4 <= duration <= 5:
        return {int(k * (count - 1) / 4 + 0.5) for k in range(5)}
    rate = 4 if duration < 1 else 2 if duration < 2 else 1
    steps = math.floor((count - 1) / fps * rate + 1e-9)
    indices = {int(k / rate * fps + 0.5) for k in range(steps + 1)}
    return indices | {0, count - 1}


@lru_cache(maxsize=None)
def sample_video(video_path):
    path = Path("SeeWorld") / video_path
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise OSError(path)
    folder = TemporaryDirectory(prefix="seeworld-")
    files, times = [], []
    try:
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        selected = frame_indices(count, fps)
        for index in range(count):
            if not cap.grab():
                raise OSError(f"Cannot decode frame {index} of {path}")
            if index not in selected:
                continue
            _, image = cap.retrieve()
            h, w = image.shape[:2]
            scale = 720 / max(h, w)
            if scale < 1:
                image = cv2.resize(image, (round(w * scale), round(h * scale)),
                                   interpolation=cv2.INTER_AREA)
            target = Path(folder.name) / f"{index}.jpg"
            target.write_bytes(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
            files.append(str(target))
            times.append(index / fps)
    finally:
        cap.release()
    return files, times, folder
