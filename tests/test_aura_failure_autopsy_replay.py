"""Testes unitarios da Autopsia de Erros (Failure-Driven Learning), SWE-Replay e Mapa Causal TRUSTMEM."""
from __future__ import annotations

import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay  # noqa: E402
from aura_trustmem_verifier import StructMemStore  # noqa: E402


class TestAuraFrontierUpgrades2026(unittest.TestCase):
    def test_failure_autopsy_extracts_rule_and_counts_occurrences(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            eng = AuraFailureAutopsyReplay(Path(td) / "ledger.json")
            l1 = eng.diagnose_failure("task_1", "AttributeError: 'NoneType' object has no attribute 'encode'")
            self.assertEqual(l1.error_class, "null_dereference")
            self.assertIn("encode", l1.anti_repeat_rule)
            self.assertEqual(l1.occurrences, 1)

            l2 = eng.diagnose_failure("task_2", "AttributeError: 'NoneType' object has no attribute 'encode'")
            self.assertEqual(l2.occurrences, 2)
            block = eng.format_prompt_guardrails()
            self.assertIn("AUTOPSIA DE ERROS", block)
            self.assertIn("2x", block)

    def test_swe_replay_returns_best_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            eng = AuraFailureAutopsyReplay(Path(td) / "ledger.json")
            eng.save_checkpoint("fix_ytm", "passo_1", 2, "v1")
            eng.save_checkpoint("fix_ytm", "passo_2", 5, "v2_melhor")
            eng.save_checkpoint("fix_ytm", "passo_3_regressao", 3, "v3_pior")
            best = eng.best_replay_checkpoint("fix_ytm")
            self.assertIsNotNone(best)
            assert best is not None
            self.assertEqual(best.step_name, "passo_2")
            self.assertEqual(best.tests_passed, 5)
            self.assertEqual(best.code_snapshot, "v2_melhor")

    def test_causal_world_model_predicts_impact_and_blocks_b2b_leak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store.json")
            lk = st.add_causal_link(
                cause="editar ui_index.html no auraforge",
                effect="deploy paralelo pode sobrescrever script de musica ou cinema",
                mitigation="verificar tags ytmusic_auraforge_player.js e cinema_one_click_widget.js apos deploy",
                scope="owner_pessoal",
            )
            self.assertIsNotNone(lk)
            # Bloqueia vazamento privado em b2b_clean
            blocked = st.add_causal_link(
                cause="ler estado_coracao.json",
                effect="vazamento privado",
                mitigation="bloquear",
                scope="b2b_clean",
            )
            self.assertIsNone(blocked)
            st.save()

            st2 = StructMemStore(Path(td) / "store.json")
            preds = st2.predict_impacts("vou editar ui_index.html no auraforge agora", scope="owner_pessoal")
            self.assertEqual(len(preds), 1)
            self.assertIn("ytmusic_auraforge_player.js", preds[0].mitigation)

    def test_merge_before_forget_preserves_unique_facts_and_archives(self) -> None:
        from aura_trustmem_verifier import MemoryCandidate  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store_mbf.json")
            c1 = MemoryCandidate(
                topic="AURA_MOTOR",
                fact_key="latencia_v1",
                content="Motor AURA local roda AtomFlow V3.9 Warp-96 em CPU pura.",
                source="bench_1",
                scope="b2b_clean",
                confidence=0.95,
            )
            c2 = MemoryCandidate(
                topic="AURA_MOTOR",
                fact_key="latencia_v2",
                content="Motor AURA local roda AtomFlow V3.9 em CPU pura a 49 FPS.",
                source="bench_2",
                scope="b2b_clean",
                confidence=0.80,
            )
            self.assertEqual(st.ingest(c1).decision, "APPROVE")
            self.assertEqual(st.ingest(c2).decision, "APPROVE")

            stats = st.sleep_consolidate()
            self.assertEqual(stats["merged_groups"], 1)
            self.assertEqual(stats["merged_archived_records"], 1)
            self.assertEqual(stats["active_records"], 1)

            active = [r for r in st.records if r.status == "active"]
            archived = [r for r in st.records if r.status == "merged_archived"]
            self.assertEqual(len(active), 1)
            self.assertEqual(len(archived), 1)
            self.assertIn("49 FPS", active[0].content)
            self.assertEqual(archived[0].merged_into, active[0].record_id)


if __name__ == "__main__":
    unittest.main()
