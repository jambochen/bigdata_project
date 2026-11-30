import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from backend.app import Candidate, CourseCase, Evidence, DemoRepository, LocalProvider, create_app
from backend.smaa import CRITERIA, SMAAOptions, analyze
from fastapi import FastAPI


def pool(points):
    return CourseCase(course_code="TEST101", version="test", candidate_pool_complete=True,
        candidates=[Candidate(id=str(i), name=f"Teacher {i}", scores=dict(zip(CRITERIA, row)),
            evidence=[Evidence(id=f"E{i}", term="1141", course="test", course_code="TEST101", language="英語", emi="未知")])
            for i, row in enumerate(points)])


class SMAATests(unittest.TestCase):
    def test_dominance_normalization_and_all_candidates(self):
        case = pool([[30, 30, 15, 15, 10], [15, 15, 7.5, 7.5, 5],
                     [9, 9, 4.5, 4.5, 3], [0, 0, 0, 0, 0]])
        result = analyze(case, SMAAOptions(samples=1000))
        self.assertEqual(result["candidate_count"], 4)
        self.assertEqual([r["baseline_score"] for r in result["candidates"]], [100, 50, 30, 0])
        self.assertEqual(result["candidates"][0]["first_rank_acceptability"], 1)
        self.assertEqual(result["candidates"][3]["top3_acceptability"], 0)
        self.assertIn("0", result["candidates"][3]["pareto_dominated_by"])
        self.assertAlmostEqual(sum(r["top3_acceptability"] for r in result["candidates"]), 3)

    def test_ties_share_ranks_and_do_not_depend_on_candidate_id(self):
        case = pool([[15, 15, 7.5, 7.5, 5]] * 4)
        result = analyze(case, SMAAOptions(samples=1000))
        for row in result["candidates"]:
            self.assertEqual(row["rank_acceptability"], [0.25] * 4)
            self.assertEqual(row["top3_acceptability"], 0.75)
            self.assertEqual(row["expected_rank"], 2.5)
            self.assertEqual(row["pareto_dominated_by"], [])

    def test_uniform_weight_tradeoff_has_both_possible_winners(self):
        case = pool([[30, 0, 0, 0, 0], [0, 30, 0, 0, 0]])
        options = SMAAOptions(samples=5000, preset="uniform")
        first = analyze(case, options)
        self.assertEqual(first, analyze(case, options))
        for row in first["candidates"]:
            self.assertTrue(0.46 < row["first_rank_acceptability"] < 0.54)
            self.assertAlmostEqual(sum(row["rank_acceptability"]), 1)

    def test_incomplete_pool_missing_criteria_and_invalid_numbers_rejected(self):
        case = pool([[0, 0, 0, 0, 0]])
        case.candidate_pool_complete = False
        with self.assertRaisesRegex(ValueError, "完整候選池"):
            analyze(case, SMAAOptions())
        case.candidate_pool_complete = True
        case.candidates[0].scores.pop("新近性")
        with self.assertRaisesRegex(ValueError, "未知分數"):
            analyze(case, SMAAOptions())
        case.candidates[0].scores["新近性"] = float("nan")
        with self.assertRaisesRegex(ValueError, "有限值"):
            analyze(case, SMAAOptions())


class WorkflowApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_smaa_and_retired_chat(self):
        app = create_app(DemoRepository(), LocalProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            plain = await client.post('/api/assistant/evidence', json={'course_code':'DEMO101'})
            self.assertEqual(plain.status_code, 200)
            self.assertIsNone(plain.json()['smaa'])
            self.assertNotIn('analyze_smaa', plain.json()['tools'])
            detailed = await client.post('/api/assistant/evidence', json={'course_code':'DEMO101','include_smaa':True,'smaa':{'samples':1000}})
            self.assertEqual(detailed.status_code, 200)
            self.assertEqual(detailed.json()['smaa']['candidate_count'], 4)
            self.assertEqual((await client.post('/api/agent/chat',json={})).status_code, 410)
            self.assertFalse((await client.get('/api/agent/status')).json()['llm_enabled'])

    async def test_foreign_candidate_and_private_source_rejected(self):
        app = create_app(DemoRepository(), LocalProvider())
        with patch.dict(os.environ, {'AGENT_ALLOW_ACTUAL':'false','AGENT_MODE':'foundry_local'}):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                for body in [{'course_code':'../app.py'}, {'course_code':'DEMO101','candidate_ids':['OTHER']}, {'course_code':'DEMO101','message':'change scores'}]:
                    self.assertEqual((await client.post('/api/assistant/evidence',json=body)).status_code,422)
                self.assertEqual((await client.post('/api/assistant/evidence',json={'course_code':'CE2005','data_source':'actual'})).status_code,403)


if __name__ == '__main__':
    unittest.main()
