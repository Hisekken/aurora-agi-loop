"""HISEKKEN AURORA AGI LOOP v1 — Orquestrador Unificado Verificavel (R$ 0,00).

Conecta em um unico ciclo fechado as 5 tecnicas de fronteira da Aurora/AURA:
  1. TRUSTMEM + REALM/GSW (StructMemStore): consulta fatos e preve impactos causais antes de agir.
  2. Failure-Driven Learning (AuraFailureAutopsyReplay): injeta regras anti-repeticao e faz autopsia de falhas.
  3. SWE-Replay: salva checkpoints verdes e restaura o melhor estado em caso de regressao.
  4. TT-SI (AuraTestTimeSelfImprover): revisa a entrega final em <5ms CPU (mitigacoes + trava B2B/segredos).
  5. Merge before Forget (sleep_consolidate): consolida aprendizado verificado sem perder historico.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import time
from typing import Any, Callable
import urllib.request

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay, ReplayCheckpoint
from aura_trustmem_verifier import MemoryCandidate, StructMemStore
from aura_ttsi_self_improve import AuraTestTimeSelfImprover, TTSIResult


StepFn = Callable[[int, str, ReplayCheckpoint | None], tuple[str, int]]
VerifyFn = Callable[[str], tuple[bool, str]]


@dataclass
class AGILoopOutcome:
    task_id: str
    goal: str
    scope: str
    success: bool
    attempts: int
    final_output: str
    ttsi: TTSIResult
    causal_warnings: list[str] = field(default_factory=list)
    autopsy_lessons_triggered: list[str] = field(default_factory=list)
    restored_from_checkpoint: str | None = None
    sleep_summary: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0


class AuroraAGILoop:
    """Loop unificado da Aurora: Planeja -> Executa -> Verifica -> Autopsia/Replay -> TT-SI -> Sono."""

    def __init__(
        self,
        *,
        mem_store: StructMemStore,
        autopsy: AuraFailureAutopsyReplay,
        max_attempts: int = 3,
    ) -> None:
        self.mem_store = mem_store
        self.autopsy = autopsy
        self.max_attempts = max(1, int(max_attempts))
        self.ttsi = AuraTestTimeSelfImprover(mem_store=mem_store, autopsy=autopsy)

    def build_pre_flight_context(self, goal: str, *, scope: str = "owner_pessoal") -> tuple[str, list[str]]:
        """Reune memoria verificada, mapa causal REALM/GSW e guardrails de autopsia."""
        parts: list[str] = []
        causal_warnings: list[str] = []

        facts = self.mem_store.query(goal, scope=scope, top_k=4)
        if facts:
            parts.append("[MEMORIA TRUSTMEM]")
            for rec in facts:
                parts.append(f"- ({rec.topic}/{rec.fact_key}) {rec.content}")

        impacts = self.mem_store.predict_impacts(goal, scope=scope, top_k=3)
        if impacts:
            parts.append("[MAPA CAUSAL REALM/GSW]")
            for lk in impacts:
                warn = f"{lk.cause} -> {lk.effect} | Mitigacao: {lk.mitigation}"
                causal_warnings.append(warn)
                parts.append(f"- {warn}")

        guardrails = self.autopsy.format_prompt_guardrails(scope=scope, limit=5)
        if guardrails:
            parts.append(guardrails)

        return "\n".join(parts), causal_warnings

    def run_task(
        self,
        *,
        task_id: str,
        goal: str,
        step_fn: StepFn,
        verify_fn: VerifyFn,
        scope: str = "owner_pessoal",
        consolidate_on_success: bool = True,
    ) -> AGILoopOutcome:
        """Executa uma tarefa com verificacao real, autopsia em falha, SWE-Replay e TT-SI final."""
        t0 = time.perf_counter()
        context_block, causal_warnings = self.build_pre_flight_context(goal, scope=scope)
        lessons_triggered: list[str] = []
        restored_cp_id: str | None = None
        last_output = ""
        best_score = -1

        for attempt in range(1, self.max_attempts + 1):
            best_cp = self.autopsy.best_replay_checkpoint(task_id) if attempt > 1 else None
            if best_cp is not None:
                restored_cp_id = best_cp.checkpoint_id

            try:
                candidate_output, tests_passed = step_fn(attempt, context_block, best_cp)
                ok, verify_msg = verify_fn(candidate_output)
            except Exception as exc:  # noqa: BLE001
                candidate_output = ""
                tests_passed = 0
                ok = False
                verify_msg = f"{type(exc).__name__}: {exc}"

            if ok:
                self.autopsy.save_checkpoint(task_id, f"attempt_{attempt}_green", tests_passed, candidate_output)
                last_output = candidate_output
                ttsi_res = self.ttsi.improve_at_test_time(
                    last_output,
                    planned_action=goal,
                    scope=scope,
                )
                sleep_summary: dict[str, Any] = {}
                if consolidate_on_success and ttsi_res.passed:
                    self.mem_store.ingest(
                        MemoryCandidate(
                            topic="AURORA_AGI_TASKS",
                            fact_key=f"task_{task_id}",
                            content=f"Objetivo '{goal[:80]}' resolvido e verificado em {attempt} tentativa(s).",
                            source=f"aurora_agi_loop:{task_id}",
                            scope=scope,
                            confidence=0.92,
                        )
                    )
                    sleep_summary = self.mem_store.sleep_consolidate()

                return AGILoopOutcome(
                    task_id=task_id,
                    goal=goal,
                    scope=scope,
                    success=bool(ttsi_res.passed),
                    attempts=attempt,
                    final_output=ttsi_res.improved_text,
                    ttsi=ttsi_res,
                    causal_warnings=causal_warnings,
                    autopsy_lessons_triggered=lessons_triggered,
                    restored_from_checkpoint=restored_cp_id,
                    sleep_summary=sleep_summary,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                )

            # Falha verificada: autopsia + atualiza contexto para proxima tentativa
            lesson = self.autopsy.diagnose_failure(task_id, verify_msg, scope=scope)
            lessons_triggered.append(f"{lesson.error_class}:{lesson.lesson_id}")
            if tests_passed > best_score:
                best_score = tests_passed
                self.autopsy.save_checkpoint(task_id, f"partial_{attempt}", tests_passed, candidate_output)
            last_output = candidate_output
            context_block, causal_warnings = self.build_pre_flight_context(goal, scope=scope)

        # Esgotou tentativas: passa pelo TT-SI mesmo no estado final para garantir seguranca
        ttsi_res = self.ttsi.improve_at_test_time(
            last_output or f"Tarefa '{goal}' nao passou na verificacao apos {self.max_attempts} tentativas.",
            planned_action=goal,
            scope=scope,
        )
        return AGILoopOutcome(
            task_id=task_id,
            goal=goal,
            scope=scope,
            success=False,
            attempts=self.max_attempts,
            final_output=ttsi_res.improved_text,
            ttsi=ttsi_res,
            causal_warnings=causal_warnings,
            autopsy_lessons_triggered=lessons_triggered,
            restored_from_checkpoint=restored_cp_id,
            sleep_summary={},
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )


def make_ollama_step_fn(
    *,
    goal: str = "",
    model: str = "aurora-pessoal-v5-e4b:latest",
    base_url: str = "http://127.0.0.1:11434",
    temperature: float = 0.35,
    num_predict: int = 450,
    timeout_s: float = 180.0,
    output_instruction: str = "Responda em portugues claro, direto e tecnico, com 3 passos concretos e verificaveis por teste automatizado.",
) -> StepFn:
    """Cria um StepFn conectado ao Ollama local (R$ 0,00) para o AuroraAGILoop."""

    def _step(attempt: int, context_block: str, best_cp: ReplayCheckpoint | None) -> tuple[str, int]:
        cp_note = ""
        if best_cp is not None:
            cp_note = f"\n[CHECKPOINT ANTERIOR ({best_cp.step_name}, score={best_cp.tests_passed})]\n{best_cp.code_snapshot[:600]}\n"
        prompt = (
            "Voce e a Aurora operando dentro do AuroraAGILoop com travas de seguranca.\n"
            f"Objetivo: {goal}\n"
            f"Tentativa: {attempt}\n"
            f"{context_block}\n"
            f"{cp_note}\n"
            f"{output_instruction}"
        )
        body = json.dumps(
            {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": num_predict},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = str(data.get("response") or "").strip()
        return text, (3 if len(text) >= 250 else 1)

    return _step


def make_hybrid_stand_step_fn(
    *,
    local_step_fn: StepFn,
    cloud_step_fn: StepFn,
    escalate_from_attempt: int = 2,
) -> StepFn:
    """Escalonamento automatico da Aurora: Tier 1 Local (R$ 0) -> Tier 2 Stand Nuvem.

    Na tentativa 1 usa o motor local; se falhar ou der timeout, chama o Stand na nuvem
    ja levando a autopsia de erro e o melhor checkpoint SWE-Replay.
    """

    def _hybrid(attempt: int, context_block: str, best_cp: ReplayCheckpoint | None) -> tuple[str, int]:
        if attempt < escalate_from_attempt:
            return local_step_fn(attempt, context_block, best_cp)
        return cloud_step_fn(attempt, context_block, best_cp)

    return _hybrid


def make_modal_step_fn(
    *,
    endpoint_url: str,
    goal: str = "",
    model: str = "aurora-stand-modal",
    api_token: str = "",
    temperature: float = 0.25,
    max_tokens: int = 2048,
    timeout_s: float = 90.0,
) -> StepFn:
    """Cria um StepFn para o Stand Serverless no Modal (L40S, R$ 0,00 parado)."""

    def _modal_step(attempt: int, context_block: str, best_cp: ReplayCheckpoint | None) -> tuple[str, int]:
        cp_note = ""
        if best_cp is not None:
            cp_note = f"\n[CHECKPOINT ANTERIOR ({best_cp.step_name})]\n{best_cp.code_snapshot[:600]}\n"
        prompt = (
            "Voce e a Aurora operando com o Stand Serverless no Modal.\n"
            f"Objetivo: {goal}\n"
            f"Tentativa: {attempt}\n"
            f"{context_block}\n"
            f"{cp_note}\n"
            "Responda em portugues claro, direto e verificavel."
        )
        headers = {"Content-Type": "application/json"}
        if api_token.strip():
            headers["Authorization"] = f"Bearer {api_token.strip()}"
        body = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        ).encode("utf-8")
        req = urllib.request.Request(endpoint_url.strip(), data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if "choices" in data and data["choices"]:
            text = str((data["choices"][0].get("message") or {}).get("content") or "").strip()
        else:
            text = str(data.get("response") or data.get("reply") or "").strip()
        return text, (4 if len(text) >= 200 else 1)

    return _modal_step
