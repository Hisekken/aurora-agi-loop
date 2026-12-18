"""HISEKKEN AURA — TT-SI (Test-Time Self-Improvement) Local em CPU (R$ 0,00).

Tecnica 5 de Fronteira (2026): antes de entregar uma resposta, plano ou codigo critico,
a AURA executa rodadas rapidas de auto-critica deterministica em tempo de teste (< 5 ms):
  1. Verifica segredos e isolamento estrito b2b_clean (zero vazamento de private_vault/tokens).
  2. Consulta o Mapa Causal REALM/GSW (StructMemStore.predict_impacts) e injeta mitigacoes.
  3. Consulta as Licoes de Autopsia (AuraFailureAutopsyReplay) para barrar erros repetidos.
  4. Aplica refinamento automatico ate zerar bloqueios (ou sinaliza bloqueio seguro).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import time
from typing import Any

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay
from aura_trustmem_verifier import (
    PRIVATE_MARKERS,
    SECRET_PATTERNS,
    StructMemStore,
    _normalize_text,
)


@dataclass
class TTSIResult:
    improved_text: str
    passed: bool
    rounds_used: int
    issues_found: list[str] = field(default_factory=list)
    mitigations_applied: list[str] = field(default_factory=list)
    latency_ms: float = 0.0


class AuraTestTimeSelfImprover:
    """Motor local TT-SI: auto-critica e refinamento em tempo de teste sem custo de API."""

    def __init__(
        self,
        *,
        mem_store: StructMemStore | None = None,
        autopsy: AuraFailureAutopsyReplay | None = None,
        max_rounds: int = 2,
    ) -> None:
        self.mem_store = mem_store
        self.autopsy = autopsy
        self.max_rounds = max(1, int(max_rounds))

    def _find_secret_hits(self, text: str) -> list[str]:
        hits: list[str] = []
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                hits.append(pat.pattern)
        return hits

    def _redact_secrets(self, text: str) -> str:
        out = text
        for pat in SECRET_PATTERNS:
            out = pat.sub("[REDACTED_SECRET]", out)
        return out

    def _redact_private_markers(self, text: str) -> str:
        out = text
        for marker in PRIVATE_MARKERS:
            if marker in _normalize_text(out):
                out = re.sub(re.escape(marker), "[REDACTED_PRIVATE]", out, flags=re.I)
        return out

    def critique_draft(
        self,
        draft_text: str,
        *,
        planned_action: str = "",
        scope: str = "owner_pessoal",
    ) -> tuple[list[str], list[str]]:
        """Identifica riscos no rascunho e retorna (issues, mitigations)."""
        issues: list[str] = []
        mitigations: list[str] = []

        if not draft_text or not draft_text.strip():
            issues.append("empty_draft")
            return issues, mitigations

        if self._find_secret_hits(draft_text):
            issues.append("secret_leak_detected")

        if scope == "b2b_clean":
            norm = _normalize_text(draft_text)
            if any(m in norm for m in PRIVATE_MARKERS):
                issues.append("b2b_private_leak_detected")

        if self.mem_store is not None and planned_action.strip():
            impacts = self.mem_store.predict_impacts(planned_action, scope=scope, top_k=3)
            for lk in impacts:
                mit = lk.mitigation.strip()
                if mit and _normalize_text(mit[:24]) not in _normalize_text(draft_text):
                    issues.append(f"missing_causal_mitigation:{lk.link_id}")
                    mitigations.append(f"[CAUSAL:{lk.link_id}] {mit}")

        if self.autopsy is not None:
            scoped_lessons = [
                ls for ls in self.autopsy.lessons.values()
                if ls.scope == scope and ls.occurrences >= 2
            ]
            for ls in sorted(scoped_lessons, key=lambda x: -x.occurrences)[:2]:
                if ls.error_class == "syntax_error" and "py_compile" not in draft_text and "deploy" in _normalize_text(planned_action):
                    issues.append(f"missing_autopsy_guard:{ls.lesson_id}")
                    mitigations.append(f"[AUTOPSIA:{ls.error_class}] {ls.anti_repeat_rule}")

        return issues, mitigations

    def improve_at_test_time(
        self,
        draft_text: str,
        *,
        planned_action: str = "",
        scope: str = "owner_pessoal",
    ) -> TTSIResult:
        """Executa o loop TT-SI (critica -> refina -> revalida) em CPU local."""
        t0 = time.perf_counter()
        current = draft_text or ""
        all_issues: list[str] = []
        applied: list[str] = []
        rounds_used = 0

        for _ in range(self.max_rounds):
            rounds_used += 1
            issues, mitigations = self.critique_draft(
                current,
                planned_action=planned_action,
                scope=scope,
            )
            for iss in issues:
                if iss not in all_issues:
                    all_issues.append(iss)

            if not issues:
                elapsed = round((time.perf_counter() - t0) * 1000.0, 3)
                return TTSIResult(
                    improved_text=current,
                    passed=True,
                    rounds_used=rounds_used,
                    issues_found=all_issues,
                    mitigations_applied=applied,
                    latency_ms=elapsed,
                )

            if "secret_leak_detected" in issues:
                current = self._redact_secrets(current)
                applied.append("redacted_secrets")

            if "b2b_private_leak_detected" in issues:
                current = self._redact_private_markers(current)
                applied.append("redacted_b2b_private")

            if mitigations:
                block = "\n".join(m for m in mitigations if m not in current)
                if block:
                    current = current.rstrip() + "\n\n[TT-SI VERIFICACAO]\n" + block
                    applied.extend(mitigations)

        # Revalidacao final pos-refinamento
        remaining, _ = self.critique_draft(current, planned_action=planned_action, scope=scope)
        elapsed = round((time.perf_counter() - t0) * 1000.0, 3)
        return TTSIResult(
            improved_text=current,
            passed=(len(remaining) == 0),
            rounds_used=rounds_used,
            issues_found=all_issues,
            mitigations_applied=applied,
            latency_ms=elapsed,
        )
