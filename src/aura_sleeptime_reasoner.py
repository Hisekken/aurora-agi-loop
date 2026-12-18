"""Aurora Sleep-Time Compute & Adaptive Budget Reasoner (R$ 0,00 CPU/Local).

Implementa tres principios de fronteira para raciocinio eficiente sem overthinking:
  1. SleepTimeCompiler: pre-compila em repouso (offline) micro-regras procedurais (1-2 linhas)
     a partir de falhas passadas (AuraFailureAutopsyReplay) e fatos verificados (StructMemStore).
  2. AdaptiveBudgetRouter: estima dificuldade da tarefa e aloca orcamento enxuto de tokens,
     evitando 'negative flips' por raciocinio excessivo em tarefas diretas.
  3. CompactPromptInjector: injeta apenas as <= 3 micro-regras relevantes ao problema atual.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay
from aura_trustmem_verifier import MemoryCandidate, StructMemStore


_COMPLEX_MARKERS = re.compile(
    r"(?i)\b(dag|topolog|closure|ast|parser|concorren|lock|deadlock|rate.?limiter|lru|regex|unicode|dp|din[aâ]mica|backtrack)\b"
)


@dataclass(frozen=True)
class BudgetDecision:
    tier: str
    num_predict: int
    temperature: float
    allow_cot: bool
    reason: str


@dataclass(frozen=True)
class SleepCompiledRule:
    rule_id: str
    keywords: tuple[str, ...]
    directive: str


class AdaptiveBudgetRouter:
    """Aloca orcamento de geracao proporcional a complexidade real (anti-overthinking)."""

    def decide(self, prompt: str) -> BudgetDecision:
        txt = str(prompt or "").strip()
        n_words = len(txt.split())
        has_complex = bool(_COMPLEX_MARKERS.search(txt))
        if has_complex or n_words > 70:
            return BudgetDecision(
                tier="focused",
                num_predict=320,
                temperature=0.1,
                allow_cot=False,
                reason="complex_or_long_prompt_focused_code",
            )
        return BudgetDecision(
            tier="fast_direct",
            num_predict=180,
            temperature=0.05,
            allow_cot=False,
            reason="simple_or_medium_direct_no_cot",
        )


class SleepTimeCompiler:
    """Pre-compila licoes de falhas e regras de borda durante o repouso (offline)."""

    def __init__(
        self,
        *,
        mem_store: StructMemStore,
        autopsy: AuraFailureAutopsyReplay,
    ) -> None:
        self.mem_store = mem_store
        self.autopsy = autopsy

    def compile_sleep_rules(
        self,
        seed_lessons: list[tuple[str, tuple[str, ...], str]],
        *,
        scope: str = "b2b_clean",
    ) -> list[SleepCompiledRule]:
        compiled: list[SleepCompiledRule] = []
        for idx, (topic_key, keywords, directive) in enumerate(seed_lessons, 1):
            clean_dir = " ".join(str(directive).split())[:220]
            self.mem_store.ingest(
                MemoryCandidate(
                    topic="SLEEP_COMPILED_RULES",
                    fact_key=f"rule_{topic_key}",
                    content=clean_dir,
                    source="sleep_time_compiler",
                    scope=scope,
                    confidence=0.95,
                    immutable_anchor=True,
                )
            )
            compiled.append(
                SleepCompiledRule(
                    rule_id=f"slp_{idx:02d}_{topic_key}",
                    keywords=tuple(k.lower() for k in keywords),
                    directive=clean_dir,
                )
            )
        self.mem_store.sleep_consolidate()
        return compiled

    def select_rules_for_prompt(
        self,
        prompt: str,
        rules: list[SleepCompiledRule],
        *,
        limit: int = 3,
    ) -> list[SleepCompiledRule]:
        low = str(prompt or "").lower()
        scored: list[tuple[int, SleepCompiledRule]] = []
        for r in rules:
            hits = sum(1 for kw in r.keywords if kw in low)
            if hits > 0:
                scored.append((hits, r))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [r for _, r in scored[:limit]]

    def build_sleep_augmented_prompt(
        self,
        task_prompt: str,
        rules: list[SleepCompiledRule],
        *,
        limit: int = 3,
    ) -> str:
        picked = self.select_rules_for_prompt(task_prompt, rules, limit=limit)
        if not picked:
            return task_prompt
        bullets = "\n".join(f"- {r.directive}" for r in picked)
        return (
            f"{task_prompt}\n\n"
            f"[Regras pré-compiladas em Sleep-Time — aplique direto sem explicar passos:]\n"
            f"{bullets}"
        )
