# AuroraAGILoop — Public Clean-Room Research Release (HISEKKEN Labs)

Reproducible reference implementation and experimental benchmarks for **verifiable hybrid agent orchestration**, **continual self-improvement memory**, and **sleep-time compute without overthinking**.

## Core Architecture

1. **`aura_trustmem_verifier.py`** — **TRUSTMEM + REALM/GSW + Merge-before-Forget**:
   - Causal transition gate, contradiction/duplication detection (`superseded`), immutable anchor protection, and `sleep_consolidate()` (`merged_archived`).
2. **`aura_failure_autopsy_replay.py`** — **Failure-Driven Autopsy & SWE-Replay**:
   - Deterministic root-cause extraction (`diagnose_failure`), persistent anti-regression guardrails, and verified checkpoint rollback (`best_replay_checkpoint`).
3. **`aura_ttsi_self_improve.py`** — **Test-Time Self-Improvement (`<5 ms` CPU)**:
   - Deterministic pre-output verification applying causal mitigations, autopsy guardrails, and strict scope/secret isolation.
4. **`aura_sleeptime_reasoner.py`** — **Sleep-Time Compute + Adaptive Budget (`Thinking-Optimal`)**:
   - Pre-compiles procedural micro-rules offline during idle cycles and allocates compact token budgets to prevent *negative flips* from overthinking.
5. **`aurora_agi_loop.py`** — **Unified Verifiable Loop**:
   - Orchestrates `Pre-Flight Context -> Execution -> Deterministic Verification -> Autopsy/Replay -> TT-SI -> Sleep Consolidation`.

## Quick Verification (`0` external API cost)

```bash
python audit_clean_room.py
```

`audit_clean_room.py` runs:
1. Strict Clean-Room static scan across every file (zero secrets, zero private paths, zero internal tokens).
2. `python -B -W error -m py_compile` on all modules.
3. Full unit test suite (`unittest`) under `-B -W error`.

## Public Benchmark Highlights (`v1.1.0` · Local `RTX 3060 6 GB`, `qwen2.5-coder:7b`, `$0.00` API cost)

- **EvalPlus Combined (`n = 542`: HumanEval+ `164` + MBPP+ `378`):** `461/542` (`85.1%`) raw `pass@1` -> **`522/542` (`96.3%`, `+11.2 p.p.`)** with execution-verified loop.
- **LiveCodeBench `test6` (Jan–Feb 2025, `n = 25` unseen):** `7B` + loop **`13/25` pub / `9/25` priv** (exceeding raw `Qwen2.5-Coder-14B` 4-bit at `8/25` / `6/25`).
- **Compute-Matched Ablation (`Blind Best-of-4` vs. `Aurora Loop 4`, `n = 25`):** matched accuracy (`13/25` pub, `9/25` priv, exact McNemar `p = 1.0`) with **`-11.5%` tokens** (`15,051 -> 13,325`) and **`-11.3%` latency** (`631.1s -> 559.7s`).

## Paper

See [`PAPER_AURORA_AGI_2026_PUBLIC.md`](./PAPER_AURORA_AGI_2026_PUBLIC.md) for the full technical report, public benchmark tables, compute-matched ablation, limitations, and methodology.
