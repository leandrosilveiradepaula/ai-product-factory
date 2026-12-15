import json
import unittest
from pathlib import Path

from ai_product_factory.resident_agent_planner import load_backlog

ROOT = Path(__file__).resolve().parents[1]


class CommittedBacklog(unittest.TestCase):
    def setUp(self):
        self.backlog = load_backlog(json.loads(
            (ROOT / "docs/option-c/backlog/agente-financeiro.json").read_text(encoding="utf-8")))

    def test_backlog_is_valid_and_targets_the_resident_agent(self):
        self.assertEqual(self.backlog["repository"], "leandrosilveiradepaula/Agente-Financeiro")
        self.assertGreaterEqual(len(self.backlog["items"]), 1)

    def test_every_item_stays_inside_safe_scope(self):
        for item in self.backlog["items"]:
            for path in item.get("allowed_paths", []):
                self.assertFalse(path.startswith((".github", "scripts", "migrations", "workflows")), path)
            self.assertEqual(item.get("risk_class", "low"), "low")
            self.assertTrue(item["acceptance_criteria"])

    def test_cost_is_bounded_by_one_slot_and_a_daily_limit(self):
        # Owner decision 15/12: no tight daily cap; the real bound is one task in flight plus the agent USD guard.
        self.assertLessEqual(self.backlog["max_dispatch_per_day"], 50)
        self.assertLessEqual(self.backlog["expiry_days"], 14)


if __name__ == "__main__":
    unittest.main()
