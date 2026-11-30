import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from backend.app import Candidate, CourseCase, DemoRepository, Evidence, LocalProvider, create_app
from backend.research_fit import DEPARTMENT, OFFICIAL_URL, build_report, compare, find_profile, parse_faculty, topics
from backend.smaa import CRITERIA, SMAAOptions, analyze

ROOT = Path(__file__).resolve().parents[1]


def case():
    return CourseCase(course_code="TEST101", version="test-v1", candidate_pool_complete=True,
        candidates=[Candidate(id=key, name="示例教師" + key,
            scores={k: v * ratio for k, v in CRITERIA.items()},
            evidence=[Evidence(id="E" + key, term="1141", course="Test", course_code="TEST101", language="英語", emi="未知")])
            for key, ratio in [("A", .60), ("B", .55)]])


def snapshot():
    return {"synthetic": True, "collected_at": None, "profiles": [
        {"candidate_id": "A", "profile_id": "FAKE-A", "research_raw": ["Database systems"],
         "research_topics": ["資料庫"], "department": DEPARTMENT},
        {"candidate_id": "B", "profile_id": "FAKE-B", "research_raw": ["Computer networks", "Network security"],
         "research_topics": ["網路通訊", "資訊安全"], "department": DEPARTMENT}]}


class ResearchFitTests(unittest.TestCase):
    def test_parser_preserves_provenance_and_missing_research(self):
        html = '''<h2 class="section-title">Full-time Faculty</h2>
        <div class="profile-card"><div class="card-image"><img alt="測試甲"></div>
        <a class="name" href="/teacher-a">Test A</a><div class="tags"><span class="tag">Network security</span></div></div>
        <div class="profile-card"><div class="card-image"><img alt="測試乙"></div>
        <a class="name">Test B</a></div>'''
        result = parse_faculty(html, "2026-11-30T00:00:00+00:00")
        first, second = result["profiles"]
        self.assertEqual(first["source_url"], OFFICIAL_URL)
        self.assertEqual(first["research_topics"], ["資訊安全"])
        self.assertIsNone(first["source_updated_at"])
        self.assertEqual(second["research_raw"], [])
        self.assertEqual(result["snapshot_sha256"], first["snapshot_sha256"])
        with self.assertRaises(ValueError):
            parse_faculty("<h1>Sign in or broken page</h1>", "today")

    def test_name_department_match_is_not_confirmed_identity_and_duplicates_block(self):
        p = {"name_zh": "測試甲", "department": DEPARTMENT, "profile_id": "P"}
        _, status = find_profile(" 測試 甲 ", DEPARTMENT, [p])
        self.assertEqual(status, "exact_name_department_pending_review")
        self.assertEqual(find_profile("測試甲", DEPARTMENT, [p, dict(p)])[1], "ambiguous_profile")
        self.assertEqual(find_profile("測試甲", "別系", [p])[1], "no_profile_match")
        with self.assertRaises(ValueError):
            find_profile("測試甲", DEPARTMENT, [p], {"測試甲": {"profile_id": "BAD", "reviewed_at": "today"}})

    def test_bilingual_matching_and_actual_objective_passage(self):
        c = case()
        report = build_report(c, {"course_code": c.course_code, "course_name": "計算機網路", "department": DEPARTMENT,
            "objectives": "介紹 TCP/IP 通訊協定。討論網路安全及路由。"}, snapshot())
        a, b = report["candidates"]
        self.assertGreater(b["similarity"], a["similarity"])
        self.assertIn("網路安全", "".join(b["matching_course_passages"]))
        self.assertIn("資訊安全", b["matched_topics"])
        self.assertNotIn("人工智慧", topics("Taiwan mail railway"))

    def test_unknown_keeps_whole_pool_and_disables_b_not_zero_imputation(self):
        s = snapshot()
        s["profiles"][0]["research_raw"] = []
        c = case()
        report = build_report(c, {"course_name": "Networks", "department": DEPARTMENT}, s)
        self.assertIsNone(report["candidates"][0]["similarity"])
        result = compare(c, report, SMAAOptions(samples=1000))
        self.assertEqual(result["a_history_only"]["candidate_count"], 2)
        self.assertEqual(result["missing_candidates"], ["A"])
        self.assertEqual(result["b_research_scenarios"], [])
        self.assertFalse(result["official_ranking_changed"])

    def test_research_weights_renormalize_and_zero_exactly_reproduces_a(self):
        c, options = case(), SMAAOptions(samples=1000)
        original = c.model_dump()
        a = analyze(c, options)
        self.assertEqual(a, analyze(c, options, research_scores={"A": 0, "B": 1}, research_weight=0))
        b = analyze(c, options, research_scores={"A": 0, "B": 1}, research_weight=.1)
        self.assertEqual(b["candidates"][0]["candidate_id"], "B")
        self.assertAlmostEqual(b["candidates"][0]["baseline_score"], 59.5)
        self.assertAlmostEqual(sum(b["weight_distribution"]["mean"]), 1)
        self.assertEqual(c.model_dump(), original)
        with self.assertRaises(ValueError):
            analyze(c, options, research_scores={"A": 0}, research_weight=.1)
        with self.assertRaises(ValueError):
            analyze(c, options, research_scores={"A": 0, "B": 1}, research_weight=.9)

    def test_report_staleness_and_pool_mismatch_blocked(self):
        c = case()
        report = build_report(c, {"course_name": "Networks", "department": DEPARTMENT}, snapshot())
        report["version"] = "wrong"
        with self.assertRaises(ValueError):
            compare(c, report, SMAAOptions(samples=1000))
        report["version"] = c.version
        c.candidates[0].scores["新近性"] += 0.1
        with self.assertRaises(ValueError):
            compare(c, report, SMAAOptions(samples=1000))
        c.candidates[0].scores["新近性"] -= 0.1
        report["candidates"].pop()
        with self.assertRaises(ValueError):
            compare(c, report, SMAAOptions(samples=1000))

    def test_synthetic_reports_are_reproducible_and_do_not_read_official_data(self):
        import sys
        sys.path.insert(0, str(ROOT / "src"))
        from build_research_fit import build_demo
        with TemporaryDirectory() as tmp:
            build_demo(Path(tmp))
            for file in (Path(tmp) / "cases").glob("*.json"):
                regenerated = json.loads(file.read_text(encoding="utf-8"))
                checked_in = json.loads((ROOT / "public_demo/research_fit/cases" / file.name).read_text(encoding="utf-8"))
                self.assertEqual(regenerated, checked_in)
                self.assertTrue(all(row["source_url"] is None for row in regenerated["candidates"]))


class ResearchApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_research_endpoint_and_private_gate(self):
        app = create_app(DemoRepository(), LocalProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r = await client.post("/api/courses/DEMO101/research-fit", json={"samples": 1000})
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertEqual(data["a_history_only"]["candidate_count"], 4)
            self.assertEqual(len(data["b_research_scenarios"]), 3)
            with patch.dict(os.environ, {"AGENT_ALLOW_ACTUAL": "false"}):
                private = await client.post("/api/courses/CE2005/research-fit?source=actual", json={})
            self.assertEqual(private.status_code, 403)
            self.assertEqual((await client.post("/api/teachers/A/courses", json={})).status_code, 404)

    async def test_existing_agent_includes_fit_without_changing_score(self):
        app = create_app(DemoRepository(), LocalProvider())
        with patch.dict(os.environ, {"AGENT_MODE": "rules"}):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                data = (await client.post("/api/agent/chat", json={"course_code": "DEMO101", "message": "推薦"})).json()
        self.assertTrue(data["candidates"][0]["research_fit"] is not None)
        self.assertEqual(data["candidates"][0]["baseline_score"], 84.07)


if __name__ == "__main__":
    unittest.main()
