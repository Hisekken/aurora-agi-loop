"""HISEKKEN AURA — FAILURE-DRIVEN LEARNING (AUTOPSIA DE ERROS) + SWE-REPLAY CHECKPOINTS (R$ 0,00)

Implementa duas tecnicas de fronteira 2026 para modelos leves baterem gigantes em codigo:
  1. Failure-Driven Learning: em vez de descartar tentativas falhas, extrai a causa raiz,
     gera uma regra anti-repeticao verificavel e salva no ledger para evitar o mesmo erro.
  2. SWE-Replay: guarda checkpoints de estados intermediarios que passaram nos testes,
     permitindo ramificar a partir do ultimo passo verde sem recomecar do zero.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any

DEFAULT_LEDGER = Path("state")

_ERROR_RULES: tuple[tuple[str, str, str], ...] = (
    (r"ModuleNotFoundError:\s*No module named ['\"]([^'\"]+)['\"]", "missing_dependency",
     "Verificar dependencias no venv alvo antes de importar '{m1}' ou usar stdlib equivalente."),
    (r"AssertionError:\s*(.*)", "assertion_mismatch",
     "Validar pre-condicoes e contrato de entrada/saida antes de rodar a mutacao ({m1})."),
    (r"AttributeError:\s*'NoneType' object has no attribute '([^']+)'", "null_dereference",
     "Sempre checar `isinstance(obj, dict)` / `if obj is not None:` antes de acessar '.{m1}'."),
    (r"CUDA out of memory|OutOfMemoryError", "gpu_vram_oom",
     "Liberar VRAM (`/free` no ComfyUI ou `torch.cuda.empty_cache()`) e reduzir batch/resolucao."),
    (r"SyntaxError|IndentationError", "syntax_error",
     "Sempre rodar `python -B -W error -m py_compile` antes de executar ou subir em producao."),
    (r"dictionary changed size during iteration", "mutating_during_iteration",
     "Iterar sobre copia (`list(d.items())`) sempre que chaves puderem ser modificadas no loop."),
    (r"TIMEOUT|TimeoutExpired", "timeout",
     "Evitar deadlock de `stderr=PIPE` sem leitura concorrente e aplicar timeout explicito com fallback."),
)


@dataclass
class AutopsyLesson:
    lesson_id: str
    task_id: str
    error_class: str
    raw_error: str
    anti_repeat_rule: str
    scope: str
    created_at: str
    occurrences: int = 1


@dataclass
class ReplayCheckpoint:
    checkpoint_id: str
    task_id: str
    step_name: str
    tests_passed: int
    code_snapshot: str
    created_at: str


class AuraFailureAutopsyReplay:
    """Motor local de Autopsia de Erros + Checkpoints SWE-Replay."""

    def __init__(self, ledger_path: Path | str = DEFAULT_LEDGER) -> None:
        self.ledger_path = Path(ledger_path)
        self.lessons: dict[str, AutopsyLesson] = {}
        self.checkpoints: dict[str, list[ReplayCheckpoint]] = {}
        self._load()

    def _load(self) -> None:
        if not self.ledger_path.is_file():
            return
        try:
            data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            for row in data.get("lessons", []):
                ls = AutopsyLesson(**row)
                self.lessons[ls.lesson_id] = ls
            for tid, rows in (data.get("checkpoints") or {}).items():
                self.checkpoints[tid] = [ReplayCheckpoint(**r) for r in rows]
        except Exception:
            self.lessons = {}
            self.checkpoints = {}

    def save(self) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "lessons": [asdict(v) for v in self.lessons.values()],
            "checkpoints": {k: [asdict(c) for c in v] for k, v in self.checkpoints.items()},
        }
        tmp = self.ledger_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.ledger_path)

    def diagnose_failure(self, task_id: str, error_text: str, *, scope: str = "owner_pessoal") -> AutopsyLesson:
        """Extrai causa raiz e regra anti-repeticao a partir de uma falha real."""
        clean_err = (error_text or "").strip()[:500]
        err_class = "runtime_error"
        rule = f"Inspecionar stack trace e criar teste unitario cobrindo: {clean_err[:120]}"

        for pat, cls_name, template in _ERROR_RULES:
            m = re.search(pat, clean_err, flags=re.I)
            if m:
                err_class = cls_name
                m1 = (m.group(1) if m.lastindex else "").strip()[:80]
                rule = template.format(m1=m1)
                break

        lid = hashlib.sha256(f"{scope}:{err_class}:{rule}".encode("utf-8")).hexdigest()[:12]
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if lid in self.lessons:
            self.lessons[lid].occurrences += 1
            self.lessons[lid].raw_error = clean_err
        else:
            self.lessons[lid] = AutopsyLesson(
                lesson_id=lid,
                task_id=task_id,
                error_class=err_class,
                raw_error=clean_err,
                anti_repeat_rule=rule,
                scope=scope,
                created_at=now,
            )
        self.save()
        return self.lessons[lid]

    def save_checkpoint(self, task_id: str, step_name: str, tests_passed: int, code_snapshot: str) -> ReplayCheckpoint:
        """Salva um ponto de controle SWE-Replay de um passo que passou nos testes."""
        cid = hashlib.sha256(f"{task_id}:{step_name}:{len(code_snapshot)}".encode("utf-8")).hexdigest()[:12]
        cp = ReplayCheckpoint(
            checkpoint_id=cid,
            task_id=task_id,
            step_name=step_name,
            tests_passed=int(tests_passed),
            code_snapshot=code_snapshot,
            created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self.checkpoints.setdefault(task_id, []).append(cp)
        self.save()
        return cp

    def best_replay_checkpoint(self, task_id: str) -> ReplayCheckpoint | None:
        """Retorna o melhor checkpoint SWE-Replay (mais testes verdes, mais recente) para ramificar sem recomecar."""
        cps = self.checkpoints.get(task_id) or []
        if not cps:
            return None
        return max(cps, key=lambda c: (c.tests_passed, c.created_at))

    def format_prompt_guardrails(self, *, scope: str = "owner_pessoal", limit: int = 6) -> str:
        """Formata as licoes aprendidas de erros reais para injetar antes da AURA gerar codigo."""
        scoped = [l for l in self.lessons.values() if l.scope == scope]
        scoped.sort(key=lambda x: (-x.occurrences, x.created_at))
        if not scoped:
            return ""
        lines = ["[AUTOPSIA DE ERROS — REGRAS ANTI-REPETICAO]"]
        for ls in scoped[:limit]:
            lines.append(f"- ({ls.error_class}, {ls.occurrences}x) {ls.anti_repeat_rule}")
        return "\n".join(lines)
