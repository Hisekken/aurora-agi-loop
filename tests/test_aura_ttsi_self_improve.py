"""Testes unitarios do motor TT-SI (Test-Time Self-Improvement) da AURA."""
from __future__ import annotations

import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay  # noqa: E402
from aura_trustmem_verifier import StructMemStore  # noqa: E402
from aura_ttsi_self_improve import AuraTestTimeSelfImprover  # noqa: E402


class TestAuraTTSISelfImprove(unittest.TestCase):
    def test_ttsi_redacts_secrets_and_b2b_private_leaks(self) -> None:
        ttsi = AuraTestTimeSelfImprover()
        draft = "Token sk-" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456 e arquivo estado_coracao.json no cliente."
        res = ttsi.improve_at_test_time(draft, scope="b2b_clean")
        self.assertTrue(res.passed)
        self.assertIn("[REDACTED_SECRET]", res.improved_text)
        self.assertIn("[REDACTED_PRIVATE]", res.improved_text)
        self.assertNotIn("estado_coracao.json", res.improved_text)
        self.assertLess(res.latency_ms, 100.0)

    def test_ttsi_injects_causal_mitigation_and_autopsy_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = StructMemStore(Path(td) / "store.json")
            st.add_causal_link(
                cause="editar ui_index.html no auraforge",
                effect="deploy paralelo pode sobrescrever player",
                mitigation="verificar tag ytmusic_auraforge_player.js apos deploy",
                scope="owner_pessoal",
            )
            aut = AuraFailureAutopsyReplay(Path(td) / "ledger.json")
            aut.diagnose_failure("t1", "SyntaxError: invalid syntax", scope="owner_pessoal")
            aut.diagnose_failure("t2", "SyntaxError: invalid syntax", scope="owner_pessoal")

            ttsi = AuraTestTimeSelfImprover(mem_store=st, autopsy=aut)
            res = ttsi.improve_at_test_time(
                "Vou subir a atualizacao da interface agora.",
                planned_action="editar ui_index.html no auraforge e fazer deploy",
                scope="owner_pessoal",
            )
            self.assertTrue(res.passed)
            self.assertIn("ytmusic_auraforge_player.js", res.improved_text)
            self.assertIn("py_compile", res.improved_text)
            self.assertGreaterEqual(len(res.mitigations_applied), 2)


if __name__ == "__main__":
    unittest.main()
