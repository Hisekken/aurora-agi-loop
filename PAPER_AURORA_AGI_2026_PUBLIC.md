# AuroraAGILoop: Hybrid Verifiable Orchestration, Failure-Driven Autopsy, and Sleep-Time Compute Without Overthinking

**Date:** December 19, 2026 (v1.1.0)  
**Authors:** Felipe dos Santos Medina (HISEKKEN Labs)  
**License:** Apache-2.0 (`CITATION.cff` included)  
**Scope:** Clean-Room Public Research Release (100% reproducible, deterministic verification, zero proprietary secrets)

---

## Abstract

Large frontier reasoning models achieve high accuracy on open-ended tasks through heavy test-time compute, yet suffer from unpredictable latency, synchronous timeout failures, and high cloud cost. Conversely, naive chain-of-thought (CoT) scaling on local consumer hardware frequently triggers *overthinking*—exhausting latency budgets or inducing negative flips.

We present **`AuroraAGILoop`**, a hybrid verifiable orchestration architecture combining a lightweight local model (`qwen2.5-coder:7b` on an `RTX 3060 6 GB`, zero API cost) with on-demand serverless escalation (`Qwen2.5-Coder-14B` on `NVIDIA L40S 48 GB` / `32B` on `A100-80GB`) and five deterministic layers:
1. **TRUSTMEM + REALM/GSW Causal Gate** (`aura_trustmem_verifier.py`)
2. **Failure-Driven Learning (Autopsy)** (`aura_failure_autopsy_replay.py`)
3. **SWE-Replay Checkpoints** (`aura_failure_autopsy_replay.py`)
4. **Merge-before-Forget Consolidation** (`sleep_consolidate()`)
5. **Test-Time Self-Improvement (`TT-SI`, `<5 ms` CPU)** (`aura_ttsi_self_improve.py`)
6. **Sleep-Time Compute & Adaptive Budget** (`aura_sleeptime_reasoner.py`)

Across six experimental batteries and a local `HumanEval-10` run (`10/10` in `32.69s`), `AuroraAGILoop` matches or exceeds frontier synchronous reliability at a fraction of the latency (`5/5` in `39.23s` vs `247.65s` — **`6.3x` faster**). Furthermore, our local *Overthinking vs. Sleep-Time* ablation on `RTX 3060` confirms that forcing verbose CoT (`650` token cap) causes **`0/6` (`100%` timeout at `90s`)**, whereas direct execution achieves **`4/6` (`151.56s`)**, while revealing a critical lower bound on token truncation (`>= 260` tokens required for complete Python implementations).

---

## 1. Architecture (`src/`)

- **`aurora_agi_loop.py`**: Closed-loop orchestrator (`Pre-Flight Context -> Execution -> Deterministic Verification -> Autopsy/Replay -> TT-SI -> Sleep Consolidation`).
- **`aura_trustmem_verifier.py`**: Prevents duplicate/contradictory writes (`superseded`), enforces strict scope isolation (`b2b_clean` vs internal scopes), protects immutable anchors, and merges unique facts before archiving (`merged_archived`).
- **`aura_failure_autopsy_replay.py`**: Diagnoses root causes from execution tracebacks (`diagnose_failure`), injects persistent anti-regression guardrails, and restores the highest-scoring green checkpoint (`best_replay_checkpoint`).
- **`aura_ttsi_self_improve.py`**: `<5 ms` deterministic CPU gate that applies causal mitigations, autopsy guardrails, and automatic secret/scope redaction prior to output delivery.
- **`aura_sleeptime_reasoner.py`**: Offline `SleepTimeCompiler` + `AdaptiveBudgetRouter` designed to avoid overthinking while preserving code completeness.

---

## 2. Experimental Results (Observed Data)

### Table 1 — Consolidated Multi-Battery Benchmark

| Battery | System | Configuration | Score | Total Time | Key Observation |
|---|---|---|---:|---:|---|
| **Battery 1 (4 quick tasks)** | **Aurora Local** | `qwen2.5-coder:7b` (`RTX 3060`) | **4/4** | **55.44s** | `1` attempt/task · `$0.00` |
| **Battery 1 (4 quick tasks)** | `gemini-4-neon` | Vertex AI (`250–450` tok, `45s`) | 0/4 | 223.97s | Budget exhausted in thinking |
| **Battery 2 (5 full tasks)** | **Aurora + Stand Modal** | `Qwen2.5-Coder-14B` (`L40S 48 GB`) | **5/5** | **39.23s** | **`6.3x` faster** than Neon |
| **Battery 2 (5 full tasks)** | `gemini-4-neon` | Vertex AI (`4096` tok, `90s`) | **5/5** | 247.65s | `t4` required `2` attempts (`137.5s`) |
| **Battery 3 (Boss Fight)** | **Aurora + Stand Modal** | `Qwen2.5-Coder-14B` (`L40S`, 1-shot) | **1/3** | **70.79s** | `boss_2_rate_limiter` PASS in `9.53s` |
| **Battery 3 (Boss Fight)** | `gemini-4-carbon` | Vertex AI (`HIGH`, `8192` tok, `120s`) | 0/3 | 348.90s | `TimeoutError` / `IncompleteRead` / `KeyError` |
| **Battery 4 (Boss + Autopsy)** | **Aurora + Stand Modal** | `Qwen2.5-Coder-14B` (`L40S`, `3` att.) | **2/3** | **237.48s** | Solved `CausalDAG` (`att=3`) & `Limiter` (`att=1`) |
| **Battery 5 (Unlimited Final)** | **Aurora xhigh (`32B`)** | `Qwen2.5-Coder-32B` (`A100-80GB`, `4` att.) | **2/3** | **420.52s** | `boss_1` (`30.8s`) + `boss_2` (`14.2s`) 1st-try |
| **Battery 5 (Unlimited Final)** | `gemini-4-carbon` | Vertex AI (`HIGH`, `16,384` tok, `600s`) | **1/3** | 619.94s | `boss_1` (`166.1s`); `boss_2`/`boss_3` FAIL |
| **Battery 6 (Offline CPU)** | **Aurora (`AuroraAGILoop`)** | `20` tests + `20` cycles + `6` challenges | **20/20 · 6/6** | **0.12s** | `4/4` anchors preserved; Base `0/6` -> Loop `6/6` |
| **Linear Compression (CPU)** | **MPO + `1.58-bit`** | `1024x1024` · `rank=128` · `Top-75%` | **cos `0.9432`** | **0.494 ms** | **`21.17x` smaller** (`4096 -> 193.5 KB`), **`2.77x` faster** |
| **HumanEval-10 Local** | **Aurora Local (`RTX 3060`)** | `qwen2.5-coder:7b` (`10` problems, `$0.00`) | **10/10 (100%)** | **32.69s** | Base `9/10` -> Loop `10/10` (`HE_09` saved by TDD Autopsy) |

### Table 2 — Local Overthinking vs. Sleep-Time Ablation (`RTX 3060`, `qwen2.5-coder:7b`, 6 Trap Problems)

| Regime | Score | Total Time | Generated Tokens | Observed Failure Mode |
|---|---:|---:|---:|---|
| **A: Direct Baseline** (`num_predict=260`) | **4/6** | **151.56s** | `875` | Edge-case traps (`LRUCache(0)`, `topo_sort` tie-break) |
| **B: Overthinking / Long CoT** (`num_predict=650`) | **0/6** | `540.00s` | `0` (timeout) | `100%` synchronous `TimeoutError (>90s)` on `6 GB` GPU |
| **C: Sleep-Time + Ultra-Tight Cap** (`num_predict=180`) | **2/6** | `175.78s` | `872` | `180`-token cap truncated valid code (`p5_roman` needed `184` tok) |

**Key Takeaway:** Verbose CoT (`B`) completely collapses local throughput (`0/6` timeouts), while an overly aggressive `180`-token cap (`C`) truncates valid implementations. Optimal local code generation requires **direct execution without verbose CoT** combined with a **minimum safe completion budget (`>= 260` tokens)** and **TDD Autopsy retries**.

### Table 3 — Official Public Code Benchmarks on Consumer `6 GB` GPU (`RTX 3060`, `qwen2.5-coder:7b`, `$0.00` API cost)

| Benchmark | Split / Contamination | Raw `pass@1` | Execution-Verified Loop | Delta / Notes |
|---|---|---:|---:|---|
| **EvalPlus HumanEval+ v0.1.10** | `n = 164` (standard) | `143/164` (`87.2%`) | **`161/164` (`98.2%`)** | `+18` solved (`+11.0 p.p.`), iterative feedback rounds |
| **EvalPlus MBPP+ v0.2.0** | `n = 378` (standard) | `318/378` (`84.1%`) | **`361/378` (`95.5%`)** | `+43` solved (`+11.4 p.p.`), iterative feedback rounds |
| **EvalPlus Combined** | `n = 542` total | `461/542` (`85.1%`) | **`522/542` (`96.3%`)** | **`+61` solved (`+11.2 p.p.`)** on local `7B` |
| **LiveCodeBench `test6`** | `n = 25` (Jan–Feb 2025, unseen) | `8/25` pub · `7/25` priv (`7B`) | **`13/25` pub (`52.0%`) · `9/25` priv (`36.0%`)** | Exceeds raw `Qwen2.5-Coder-14B` 4-bit (`8/25` pub · `6/25` priv) |

### Table 4 — Compute-Matched Ablation (`LiveCodeBench test6`, `n = 25`, `qwen2.5-coder:7b`, `max_attempts = 4`)

| Strategy (`max_attempts = 4`) | Public Passed | Private Passed | Total Tokens | Avg Tokens/Prob | Total Time |
|---|---:|---:|---:|---:|---:|
| **Blind Best-of-4** (independent retries + verifier) | `13/25` (`52.0%`) | `9/25` (`36.0%`) | `15,051` | `602.0` | `631.1s` |
| **Aurora Loop 4** (traceback autopsy + verifier) | `13/25` (`52.0%`) | `9/25` (`36.0%`) | **`13,325` (`-11.5%`)** | **`533.0`** | **`559.7s` (`-11.3%`)** |

- **Statistical test (exact two-sided McNemar, Aurora vs. Blind):** `p = 1.0` (`only_aurora = 1, only_blind = 1` on public; `0, 0` on private).
- **Honest scientific conclusion:** The raw pass-rate jump on unseen 2025 problems (`8/25 -> 13/25`) comes predominantly from **test-time compute scaling with executable verification**, while feedback-guided autopsy achieves the **same accuracy using `11.5%` fewer tokens and `11.3%` less wall-clock time**.

---

## 3. Limitations & Scope Clarification

1. **Software Name (`AuroraAGILoop`):** The repository/package name is a software identifier for a verifiable orchestration loop—not a claim of Artificial General Intelligence.
2. **Small Exploratory Batteries (`n = 3..6`):** Batteries 1–5 and Table 2 in this report are exploratory latency/timeout diagnostics; Battery 1 intentionally constrained frontier thinking tokens (`250–450`), and synchronous `TimeoutError`/`KeyError` failures in Batteries 3–5 reflect synchronous harness/latency limits rather than theoretical reasoning ceilings. For generalizable coding accuracy, refer to **Tables 3 and 4** (`EvalPlus n = 542` and `LiveCodeBench 2025 n = 25`).
3. **Need for Larger Unseen Ablations:** While Table 4 establishes token/latency savings (`-11.5%` tokens, `-11.3%` time) at matched compute on `n = 25` unseen problems, demonstrating statistically significant accuracy separation (`p < 0.05`) over blind best-of-`k` requires larger unseen problem sets.

---

## 4. Reproducibility

Run the standalone Clean-Room audit and unit test suite (`17/17` tests, zero external API calls):

```bash
python audit_clean_room.py
```
