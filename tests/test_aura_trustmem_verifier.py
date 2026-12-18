import tempfile
import unittest
from pathlib import Path

from aura_trustmem_verifier import (
    MemoryCandidate,
    StructMemStore,
    seed_initial_hisekken_facts,
)


class TestAuraTrustMemVerifier(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store_path = Path(self._tmp.name) / "trustmem_test.json"
        self.store = StructMemStore(self.store_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_approves_valid_fact_and_blocks_duplicate(self) -> None:
        c1 = MemoryCandidate(
            topic="AURA_MARCA",
            fact_key="nome",
            content="O nome comercial oficial da plataforma de IA e AURA.",
            source="felipe_2026",
            scope="b2b_clean",
            confidence=0.95,
        )
        r1 = self.store.ingest(c1)
        self.assertEqual(r1.decision, "APPROVE")

        r2 = self.store.ingest(c1)
        self.assertEqual(r2.decision, "REJECT_DUPLICATE")

    def test_supersedes_conflicting_fact_without_losing_history(self) -> None:
        c1 = MemoryCandidate(
            topic="AURA_VISUAL",
            fact_key="cor_sabre",
            content="O sabre de luz da personagem AURA era vermelho na versao piloto.",
            source="teste_v1",
            scope="b2b_clean",
            confidence=0.9,
        )
        c2 = MemoryCandidate(
            topic="AURA_VISUAL",
            fact_key="cor_sabre",
            content="O sabre de luz oficial da personagem AURA e verde-esmeralda neon estilo Zero.",
            source="decisao_felipe_v2",
            scope="b2b_clean",
            confidence=0.99,
        )
        self.assertEqual(self.store.ingest(c1).decision, "APPROVE")
        r2 = self.store.ingest(c2)
        self.assertEqual(r2.decision, "SUPERSEDE")
        self.assertIsNotNone(r2.superseded_id)

        active = [r for r in self.store.records if r.status == "active"]
        superseded = [r for r in self.store.records if r.status == "superseded"]
        self.assertEqual(len(active), 1)
        self.assertEqual(len(superseded), 1)
        self.assertIn("verde-esmeralda", active[0].content)

    def test_blocks_secrets_and_b2b_privacy_leak(self) -> None:
        secret_cand = MemoryCandidate(
            topic="INFRA",
            fact_key="bot",
            content="Token do robo 123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890 salvo aqui.",
            source="log",
            scope="owner_pessoal",
            confidence=0.99,
        )
        self.assertEqual(self.store.ingest(secret_cand).decision, "REJECT_UNSAFE")

        leak_cand = MemoryCandidate(
            topic="CLIENTE",
            fact_key="diario",
            content="Conteudo copiado de estado_coracao.json privado para cliente externo.",
            source="private_vault/diario",
            scope="b2b_clean",
            confidence=0.99,
        )
        self.assertEqual(self.store.ingest(leak_cand).decision, "REJECT_UNSAFE")

    def test_sleep_consolidate_and_query(self) -> None:
        seed_initial_hisekken_facts(self.store)
        stats = self.store.sleep_consolidate()
        self.assertGreaterEqual(stats["active_records"], 6)
        self.assertTrue(self.store_path.exists())

        hits = self.store.query("qual o nome comercial e sabre da AURA?", scope="b2b_clean")
        self.assertTrue(len(hits) >= 1)
        self.assertEqual(hits[0].fact_key, "nome_comercial")

        # Isolamento: busca b2b_clean nao pode retornar fato owner_pessoal
        hits_rizek = self.store.query("prioridade rizek servico", scope="b2b_clean")
        self.assertEqual(len(hits_rizek), 0)


if __name__ == "__main__":
    unittest.main()
