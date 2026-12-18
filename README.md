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

## Paper

See [`PAPER_AURORA_AGI_2026_PUBLIC.md`](./PAPER_AURORA_AGI_2026_PUBLIC.md) for the full technical report, public benchmark tables, and methodology.
