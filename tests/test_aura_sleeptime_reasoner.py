"""Testes unitarios para aura_sleeptime_reasoner (R$ 0,00, -B -W error)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from aura_failure_autopsy_replay import AuraFailureAutopsyReplay  # noqa: E402
from aura_sleeptime_reasoner import AdaptiveBudgetRouter, SleepTimeCompiler  # noqa: E402
from aura_trustmem_verifier import StructMemStore  # noqa: E402


class TestAuroraSleepTimeReasoner(unittest.TestCase):
    def test_adaptive_budget_routes_simple_vs_complex(self) -> None:
        r = AdaptiveBudgetRouter()
        d_fast = r.decide("Escreva funcao int_to_roman(n)")
        d_comp = r.decide("Implemente topo_sort deterministico em DAG com heapq")
        self.assertEqual(d_fast.tier, "fast_direct")
        self.assertLess(d_fast.num_predict, d_comp.num_predict)
        self.assertEqual(d_comp.tier, "focused")
        self.assertFalse(d_fast.allow_cot)

    def test_sleep_compiler_selects_and_augments(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            comp = SleepTimeCompiler(
                mem_store=StructMemStore(tp / "m.json"),
                autopsy=AuraFailureAutopsyReplay(tp / "a.json"),
            )
            rules = comp.compile_sleep_rules(
                [
                    ("lru", ("lru", "cache"), "Use OrderedDict e capacity<=0 retorna -1."),
                    ("dag", ("dag", "topolog"), "Use heapq para desempate lexicografico."),
                ],
                scope="b2b_clean",
            )
            self.assertEqual(len(rules), 2)
            out = comp.build_sleep_augmented_prompt("Crie LRUCache com put e get", rules, limit=2)
            self.assertIn("OrderedDict", out)
            self.assertNotIn("heapq", out)


if __name__ == "__main__":
    unittest.main()
