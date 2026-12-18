"""Testes unitarios do Aurora AGI Loop v1 (5 motores integrados a R$ 0,00)."""
from __future__ import annotations

import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay  # noqa: E402
from aura_trustmem_verifier import StructMemStore  # noqa: E402
from aurora_agi_loop import AuroraAGILoop  # noqa: E402


class TestAuroraAGILoop(unittest.TestCase):
    def test_loop_recovers_via_autopsy_replay_and_applies_ttsi_and_sleep(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store.json")
            st.add_causal_link(
                cause="editar ui_index.html no auraforge",
                effect="deploy paralelo pode sobrescrever player",
                mitigation="verificar tag ytmusic_auraforge_player.js apos deploy",
                scope="owner_pessoal",
            )
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger.json")
            loop = AuroraAGILoop(mem_store=st, autopsy=aut, max_attempts=3)

            def step_fn(attempt: int, ctx: str, best_cp):
                if attempt == 1:
                    return "rascunho_com_bug", 1
                # Na tentativa 2, o loop ja deve ter injetado autopsia + checkpoint parcial
                self.assertIn("AUTOPSIA DE ERROS", ctx)
                self.assertIsNotNone(best_cp)
                return "Correcao aplicada em ui_index.html com sucesso.", 5

            def verify_fn(out: str) -> tuple[bool, str]:
                if "rascunho_com_bug" in out:
                    return False, "AttributeError: 'NoneType' object has no attribute 'strip'"
                return True, "OK"

            res = loop.run_task(
                task_id="fix_ui_player",
                goal="editar ui_index.html no auraforge sem quebrar player",
                step_fn=step_fn,
                verify_fn=verify_fn,
                scope="owner_pessoal",
            )
            self.assertTrue(res.success)
            self.assertEqual(res.attempts, 2)
            self.assertIsNotNone(res.restored_from_checkpoint)
            self.assertEqual(len(res.autopsy_lessons_triggered), 1)
            self.assertIn("ytmusic_auraforge_player.js", res.final_output)
            self.assertGreaterEqual(res.sleep_summary.get("active_records", 0), 1)

    def test_loop_enforces_b2b_cleanroom_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store_b2b.json")
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger_b2b.json")
            loop = AuroraAGILoop(mem_store=st, autopsy=aut, max_attempts=2)

            res = loop.run_task(
                task_id="b2b_entrega",
                goal="gerar resumo para cliente externo",
                step_fn=lambda a, c, cp: ("Relatorio pronto com token sk-" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456 e estado_coracao.json.", 3),
                verify_fn=lambda out: (True, "OK"),
                scope="b2b_clean",
            )
            self.assertTrue(res.success)
            self.assertIn("[REDACTED_SECRET]", res.final_output)
            self.assertIn("[REDACTED_PRIVATE]", res.final_output)
            self.assertNotIn("estado_coracao.json", res.final_output)

    def test_loop_reports_failure_honestly_when_attempts_exhausted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store_fail.json")
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger_fail.json")
            loop = AuroraAGILoop(mem_store=st, autopsy=aut, max_attempts=2)

            res = loop.run_task(
                task_id="always_fail",
                goal="rodar tarefa impossivel",
                step_fn=lambda a, c, cp: (f"tentativa_{a}", 0),
                verify_fn=lambda out: (False, "AssertionError: contrato invalido"),
                scope="owner_pessoal",
            )
            self.assertFalse(res.success)
            self.assertEqual(res.attempts, 2)
            self.assertEqual(len(res.autopsy_lessons_triggered), 2)

    def test_loop_catches_step_exception_and_recovers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store_exc.json")
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger_exc.json")
            loop = AuroraAGILoop(mem_store=st, autopsy=aut, max_attempts=2)

            def flaky_step(attempt: int, ctx: str, cp):
                if attempt == 1:
                    raise TimeoutError("timed out")
                return "Recuperado apos timeout com sucesso.", 4

            res = loop.run_task(
                task_id="recover_timeout",
                goal="testar recuperacao de timeout",
                step_fn=flaky_step,
                verify_fn=lambda out: (True, "OK"),
                scope="owner_pessoal",
            )
            self.assertTrue(res.success)
            self.assertEqual(res.attempts, 2)
            self.assertEqual(len(res.autopsy_lessons_triggered), 1)

    def test_hybrid_stand_escalates_from_local_to_cloud_on_attempt_2(self) -> None:
        from aurora_agi_loop import make_hybrid_stand_step_fn  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store_hyb.json")
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger_hyb.json")
            loop = AuroraAGILoop(mem_store=st, autopsy=aut, max_attempts=2)

            calls: list[str] = []

            def local_fn(attempt: int, ctx: str, cp):
                calls.append("local")
                raise TimeoutError("local 6GB VRAM timeout")

            def cloud_fn(attempt: int, ctx: str, cp):
                calls.append("cloud_stand")
                self.assertIn("AUTOPSIA DE ERROS", ctx)
                return "Solucao completa gerada pelo Stand Nuvem com sucesso.", 5

            hyb = make_hybrid_stand_step_fn(local_step_fn=local_fn, cloud_step_fn=cloud_fn)
            res = loop.run_task(
                task_id="hybrid_stand_test",
                goal="escalar para o Stand na nuvem quando local der timeout",
                step_fn=hyb,
                verify_fn=lambda out: (True, "OK"),
                scope="owner_pessoal",
            )
            self.assertTrue(res.success)
            self.assertEqual(calls, ["local", "cloud_stand"])


if __name__ == "__main__":
    unittest.main()
