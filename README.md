<p align="center">
  <img src="assets/figures/seeworld_logo.png" width="680" alt="SeeWorld">
</p>

<h3 align="center">From Solving Physics to Seeing Physics</h3>

<p align="center">
  <a href="https://arxiv.org/abs/2612.14728"><img src="https://img.shields.io/badge/arXiv-2612.14728-B31B1B" alt="arXiv 2612.14728"></a>
  <a href="https://seeworld2026.github.io/"><img src="https://img.shields.io/badge/Project-Page-007EC6" alt="Project Page"></a>
  <a href="https://huggingface.co/datasets/Yina-Zhuang/SeeWorld"><img src="https://img.shields.io/badge/HF-Benchmark-DFB317" alt="HF Benchmark"></a>
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2612.14728">Paper</a> | <a href="https://seeworld2026.github.io/">Project Page</a> | <a href="https://huggingface.co/datasets/Yina-Zhuang/SeeWorld">Benchmark</a>
</p>

## Overview

**SeeWorld** is a benchmark for assessing how physical reasoning transfers across problems presented on paper, in simulated videos, and in real-world videos. It comprises **551 physically aligned problem triplets (1,653 questions)**, each comprising three questions based on exactly the same physical scenario.

<p align="center">
  <img src="assets/figures/seeworld_benchmark_overview.png" width="90%" alt="Pendulum bob A strikes ball B. What is the magnitude of the net impulse on A?">
</p>

<p align="center"><b>Figure 1. Overview of SeeWorld.</b> Level 1 explicitly provides the conditions needed to solve IPhO-style problems, whereas Levels 2 and 3 require models to recover relevant physical states from simulated and real-world videos, respectively.</p>

## Benchmark

🛠️ **Construction.** For each pair of simulated and real-world scenes, we select corresponding events or motion stages and formulate L2 and L3 questions targeting the same physical quantity. We then construct the L1 counterpart by explicitly stating the conditions needed for calculation while preserving the object roles, interactions, and target quantity. All questions and candidate solutions are manually reviewed for physical correctness and cross-level correspondence.

![Construction of the three levels from a shared physical scenario](assets/figures/seeworld_data_pipeline.png)

<p align="center"><b>Figure 2.</b> Construction pipeline for SeeWorld.</p>

<br>📊 **Statistics.** SeeWorld comprises **551 physically aligned triplets** drawn from **57 pairs of simulated and real-world scenes** (114 videos). Questions are grouped into five task categories according to the target physical quantity.

<p align="center">
  <img src="assets/figures/seeworld_benchmark_statistics.png" width="90%" alt="Scene families (a) and task taxonomy (b)">
</p>

<p align="center"><b>Figure 3.</b> (a) Distribution of triplets (inner ring) and paired scenes (outer ring) across seven mechanics families. (b) Triplet counts across five task categories, colored by mechanics family.</p>

<br>🎞️ **Examples.** Within each example, the simulated and real-world videos are aligned by physical event or motion stage.

<pre><a href="assets/figures/examples/seeworld_pendulum.png"><img width="405" src="assets/figures/examples/seeworld_pendulum.png" alt="Pendulum"></a>  <a href="assets/figures/examples/seeworld_spring.png"><img width="405" src="assets/figures/examples/seeworld_spring.png" alt="Spring"></a>  <a href="assets/figures/examples/seeworld_collision.png"><img width="405" src="assets/figures/examples/seeworld_collision.png" alt="Collision"></a>  <a href="assets/figures/examples/seeworld_incline_rolling.png"><img width="405" src="assets/figures/examples/seeworld_incline_rolling.png" alt="Incline rolling"></a>  <a href="assets/figures/examples/seeworld_distance_estimation.png"><img width="405" src="assets/figures/examples/seeworld_distance_estimation.png" alt="Distance change"></a>  <a href="assets/figures/examples/seeworld_incline_sliding.png"><img width="405" src="assets/figures/examples/seeworld_incline_sliding.png" alt="Incline sliding"></a>  <a href="assets/figures/examples/seeworld_pulley.png"><img width="405" src="assets/figures/examples/seeworld_pulley.png" alt="Pulley"></a>  <a href="assets/figures/examples/seeworld_projectile.png"><img width="405" src="assets/figures/examples/seeworld_projectile.png" alt="Projectile"></a></pre>

<p align="center"><b>Figure 4.</b> Representative examples of cross-level alignment across seven mechanics families.</p>

## Leaderboard

Across 28 models, mean accuracy drops from **59.6%** on paper to **21.2%** in simulation and **8.7%** on real-world recordings. Only three models exceed 20% accuracy on real-world recordings.

<div align="center">
<table>
  <thead>
    <tr><th align="left">Model</th><th align="center" width="135">L1 · Paper</th><th align="center" width="135">L2 · Simulation</th><th align="center" width="135">L3 · Real world</th></tr>
  </thead>
  <tbody>
    <tr><th colspan="4" align="left">Closed source</th></tr>
    <tr><td align="left">GPT-6.1-Sol</td><td align="center"><strong>96.4</strong></td><td align="center"><ins>52.6</ins></td><td align="center"><strong>25.6</strong></td></tr>
    <tr><td align="left">GPT-6-Astra</td><td align="center"><strong>96.4</strong></td><td align="center">50.5</td><td align="center"><ins>23.0</ins></td></tr>
    <tr><td align="left">GPT-6-Sol</td><td align="center">94.6</td><td align="center">49.7</td><td align="center">18.7</td></tr>
    <tr><td align="left">GPT-6-Luna</td><td align="center">88.9</td><td align="center">41.6</td><td align="center">13.8</td></tr>
    <tr><td align="left">Gemini-4-Argon</td><td align="center"><ins>96.2</ins></td><td align="center">41.9</td><td align="center">16.7</td></tr>
    <tr><td align="left">Gemini-3.8-Flash</td><td align="center">94.4</td><td align="center">39.0</td><td align="center">17.4</td></tr>
    <tr><td align="left">Gemini-3.5-Flash</td><td align="center">93.8</td><td align="center">29.9</td><td align="center">14.0</td></tr>
    <tr><td align="left">Claude-Opus-5.5</td><td align="center"><strong>96.4</strong></td><td align="center"><strong>57.7</strong></td><td align="center">22.1</td></tr>
    <tr><td align="left">Claude-Sonnet-5</td><td align="center">85.5</td><td align="center">23.2</td><td align="center">8.5</td></tr>
    <tr><th colspan="4" align="left">Open source</th></tr>
    <tr><td align="left">Qwen3.8-27B</td><td align="center">85.3</td><td align="center">27.0</td><td align="center">10.7</td></tr>
    <tr><td align="left">Qwen3.5-27B</td><td align="center">78.6</td><td align="center">16.7</td><td align="center">10.0</td></tr>
    <tr><td align="left">Qwen3.5-9B</td><td align="center">50.8</td><td align="center">8.2</td><td align="center">3.8</td></tr>
    <tr><td align="left">Qwen3-VL-32B-Thinking</td><td align="center">74.8</td><td align="center">10.7</td><td align="center">4.0</td></tr>
    <tr><td align="left">Qwen3-VL-32B-Instruct</td><td align="center">62.6</td><td align="center">14.2</td><td align="center">6.2</td></tr>
    <tr><td align="left">Qwen3-VL-8B-Instruct</td><td align="center">41.9</td><td align="center">6.4</td><td align="center">1.3</td></tr>
    <tr><th colspan="4" align="left">Video reasoning</th></tr>
    <tr><td align="left">OneThinker-8B</td><td align="center">34.1</td><td align="center">11.6</td><td align="center">5.3</td></tr>
    <tr><td align="left">VideoKR-Qwen3-VL-8B</td><td align="center">22.1</td><td align="center">11.3</td><td align="center">3.3</td></tr>
    <tr><td align="left">VideoKR-Qwen2.5-VL-7B</td><td align="center">9.6</td><td align="center">7.6</td><td align="center">3.1</td></tr>
    <tr><td align="left">Video-R2</td><td align="center">14.9</td><td align="center">9.4</td><td align="center">4.0</td></tr>
    <tr><th colspan="4" align="left">Embodied</th></tr>
    <tr><td align="left">Hy-Embodied-VLM-1.0</td><td align="center">68.4</td><td align="center">15.8</td><td align="center">8.3</td></tr>
    <tr><td align="left">Cosmos-Reason2-32B</td><td align="center">54.8</td><td align="center">9.6</td><td align="center">1.6</td></tr>
    <tr><td align="left">Cosmos-Reason2-8B</td><td align="center">32.5</td><td align="center">8.7</td><td align="center">2.7</td></tr>
    <tr><td align="left">Cosmos3-Super (Reasoner)</td><td align="center">47.4</td><td align="center">13.4</td><td align="center">4.5</td></tr>
    <tr><td align="left">Cosmos3-Super (Reasoner + Generator)</td><td align="center">48.5</td><td align="center">7.8</td><td align="center">4.4</td></tr>
    <tr><td align="left">Cosmos3-Nano</td><td align="center">25.8</td><td align="center">8.3</td><td align="center">3.1</td></tr>
    <tr><td align="left">RynnBrain1.1-9B</td><td align="center">28.1</td><td align="center">3.8</td><td align="center">2.2</td></tr>
    <tr><td align="left">RynnBrain-8B</td><td align="center">15.2</td><td align="center">5.3</td><td align="center">2.4</td></tr>
    <tr><td align="left">RynnUnify-Reasoner-8B</td><td align="center">32.1</td><td align="center">10.3</td><td align="center">3.6</td></tr>
  </tbody>
</table>
</div>

<p align="center"><b>Table 1.</b> Overall accuracy (%) of 28 models on 551 physically aligned triplets.</p>

**Note.** L1 uses exact numerical matching to three significant figures. L2 and L3 use Accuracy@10%. **Bold** and <ins>underline</ins> indicate the best and second-best scores in each column, respectively.

## Quick start

### Installation

Clone the repository and install the bundled LMMS-Eval v0.7.2.

```bash
git clone https://github.com/AI4Phys/SeeWorld.git
cd SeeWorld
conda create -n seeworld python=3.12 -y
conda activate seeworld
python -m pip install -e ./lmms-eval filelock==3.20.3
```

For local inference on a GPU, also install vLLM in the same environment.

```bash
python -m pip install vllm==0.31.0
```

### Dataset

From the repository root, download the questions and videos from [Hugging Face](https://huggingface.co/datasets/Yina-Zhuang/SeeWorld):

```bash
hf download Yina-Zhuang/SeeWorld --repo-type dataset --local-dir lmms-eval/SeeWorld
```

If you already have the dataset, link its root directory instead:

```bash
ln -s /absolute/path/to/SeeWorld lmms-eval/SeeWorld
```

```text
lmms-eval/SeeWorld/
├── data/
│   ├── L1.jsonl
│   ├── L2.jsonl
│   └── L3.jsonl
└── videos/
    ├── simulation/
    └── real/
```

### Evaluation

**Local evaluation** with [Qwen3-VL-8B-Instruct](lmms-eval/configs/seeworld_local.yaml) via vLLM

```bash
cd lmms-eval
python -m lmms_eval eval --config configs/seeworld_local.yaml
```

**API evaluation** with [Gemini 3.5 Flash](lmms-eval/configs/seeworld_api.yaml) via OpenRouter

This sends questions and sampled frames to OpenRouter and incurs API charges. A full run evaluates 1,653 questions.

```bash
cd lmms-eval
export OPENROUTER_API_KEY="<your_api_key>"
python -m lmms_eval eval --config configs/seeworld_api.yaml
```

**Evaluation protocol.** All models are evaluated in a zero-shot setting using the same [task configuration](lmms-eval/lmms_eval/tasks/seeworld/seeworld.yaml), [prompts](lmms-eval/lmms_eval/tasks/seeworld/), and [scoring rules](lmms-eval/lmms_eval/tasks/seeworld/utils.py).

- **Level 1.** Predictions must be expressed to three significant figures and exactly match the rounded ground truth after unit conversion.
- **Levels 2 and 3.** Predictions are evaluated using Accuracy@10%, allowing a relative error of at most 10%.

**Evaluation results.** The evaluator reports accuracy at each level (`l1`, `l2`, `l3`) and across all questions (`overall`) as fractions.

## Citation

```bibtex
@misc{xiang2026seeworld,
  title = {SeeWorld: From Solving Physics to Seeing Physics},
  author = {Kun Xiang and Yina Zhuang and Terry Jingchen Zhang and Bokai Zhou and Tao Su and Rishit Dagli and Haoyuan Li and Quanlin Chen and Boqi Chen and Wenyuan Jiang and Lijing Luo and Jingbin Tan and Xiaodan Liang},
  year = {2026},
  eprint = {2612.14728},
  archivePrefix = {arXiv},
  primaryClass = {cs.CV},
  url = {https://arxiv.org/abs/2612.14728}
}
```

## Acknowledgements

We thank the [LMMS-Eval](https://github.com/EvolvingLMMs-Lab/lmms-eval/tree/v0.7.2) team for developing and maintaining the open-source framework used to evaluate models on SeeWorld.
