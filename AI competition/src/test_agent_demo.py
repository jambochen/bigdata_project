"""Power BI and Agent share reproducible fictional full pools and evidence IDs."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_agent_demo import build
from build_public_demo import build_cases, fictional_offerings


class AgentDemoTests(unittest.TestCase):
    def test_full_pool_is_not_truncated_to_pbix_top_three(self):
        with TemporaryDirectory() as temp, patch("recommend_teachers.frame", side_effect=AssertionError("no DB")):
            cases = build(Path(temp))
            main = next(case for case in cases if case["course_code"] == "DEMO101")
            original = next(case for case in build_cases(fictional_offerings()) if case["course_code"] == "DEMO101")
            self.assertEqual(len(original["candidates"]), 3)
            self.assertEqual(len(main["candidates"]), 4)
            self.assertTrue(all(case["candidate_pool_complete"] for case in cases))
            public = Path(__file__).resolve().parents[1] / "public_demo/agent_cases"
            for case in cases:
                self.assertEqual(case, json.loads((public / f"{case['course_code']}.json").read_text(encoding="utf-8")))
                pbi = public.parent / "cases" / f"{case['course_code']}.json"
                self.assertEqual(case, json.loads(pbi.read_text(encoding="utf-8")))
                for c in case["candidates"]:
                    self.assertTrue(c["name"].startswith("示例教師 "))
                    self.assertTrue(all(e["id"].startswith("PUBLIC-") for e in c["evidence"]))


if __name__ == "__main__":
    unittest.main()
