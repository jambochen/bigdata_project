import copy
import json
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from fastapi import FastAPI
from pydantic import ValidationError

from backend.models import CourseCase
from backend.integrated_scoring import integrated_recommendation, IntegrationWeights, load_report
from backend.questionnaire import load_scores

ROOT=Path(__file__).resolve().parents[1]


class IntegratedTests(unittest.TestCase):
    def setUp(self):
        self.case=CourseCase.model_validate_json((ROOT/'public_demo/cases/DEMO101.json').read_text(encoding='utf-8'))
        self.report=load_report(self.case,'synthetic');self.surveys=load_scores()

    def run_case(self,**kwargs):
        return integrated_recommendation(self.case,report=self.report,surveys=self.surveys,**kwargs)

    def test_formula_and_shortlist(self):
        result=self.run_case();a=next(r for r in result['candidates'] if r['candidate_id']=='PUBLIC-TA')
        self.assertEqual(a['components'],{'history':84.07,'research':34.91,'questionnaire':80.56})
        self.assertEqual(a['integrated_score'],73.53)
        self.assertAlmostEqual(sum(a['weighted_contributions'].values()),a['integrated_score'])
        self.assertEqual(result['shortlist'],['PUBLIC-TA','PUBLIC-TC'])
        self.assertEqual(result['rankable_count'],2)

    def test_missing_and_nonconsenting_never_zero(self):
        rows={r['candidate_id']:r for r in self.run_case()['candidates']}
        self.assertIsNone(rows['PUBLIC-TG']['integrated_score'])
        self.assertIsNone(rows['PUBLIC-TG']['components']['questionnaire'])
        self.assertIsNone(rows['PUBLIC-TB']['integrated_score'])
        self.assertEqual(len(rows),4)

    def test_supports_and_comment_never_change_score(self):
        before=self.run_case();self.surveys['PUBLIC-TA']['supports']=['不同的支援'];self.surveys['PUBLIC-TA']['support_count']=99
        self.surveys['PUBLIC-TA']['comment']='不喜歡這個問題'
        self.assertEqual(before['candidates'],self.run_case()['candidates'])

    def test_contact_permission_gates_shortlist_not_numeric_score(self):
        for permission,status in [(False,'do_not_contact'),(None,'contact_pending')]:
            self.surveys['PUBLIC-TA']['contact_permission']=permission
            a=next(r for r in self.run_case()['candidates'] if r['candidate_id']=='PUBLIC-TA')
            self.assertEqual(a['status'],status);self.assertEqual(a['integrated_score'],73.53)
            self.assertIsNone(a['rankable_score']);self.assertIsNone(a['integrated_rank'])

    def test_stale_or_missing_research_fails_closed(self):
        self.report['candidate_fingerprint']='stale'
        result=self.run_case();self.assertEqual(result['rankable_count'],0)
        self.assertTrue(all(r['integrated_score'] is None for r in result['candidates']))

    def test_actual_never_uses_synthetic_survey_or_research(self):
        result=self.run_case(source='actual')
        self.assertEqual(result['rankable_count'],0)
        self.assertTrue(all(r['components']['questionnaire'] is None for r in result['candidates']))

    def test_weights_require_positive_finite_sum_one(self):
        for values in [dict(history=.8,research=.2,questionnaire=.2),dict(history=0,research=.5,questionnaire=.5),dict(history=float('nan'))]:
            with self.assertRaises(ValidationError):IntegrationWeights(**values)

    def test_incomplete_pool_not_silently_ranked(self):
        self.case.candidate_pool_complete=False
        self.assertEqual(self.run_case()['rankable_count'],0)

    def test_research_and_questionnaire_really_change_integrated_score(self):
        original=next(r for r in self.run_case()['candidates'] if r['candidate_id']=='PUBLIC-TC')['integrated_score']
        next(r for r in self.report['candidates'] if r['candidate_id']=='PUBLIC-TC')['similarity']=1.0
        after_research=next(r for r in self.run_case()['candidates'] if r['candidate_id']=='PUBLIC-TC')['integrated_score']
        self.assertGreater(after_research,original)
        for d in self.surveys['PUBLIC-TC']['dimensions'].values():d['score']=100
        result=self.run_case(weights=IntegrationWeights(history=.2,research=.4,questionnaire=.4))
        self.assertEqual(result['shortlist'][0],'PUBLIC-TC')

    def test_equal_scores_share_rank(self):
        from backend.research_fit import candidate_fingerprint
        a=next(c for c in self.case.candidates if c.id=='PUBLIC-TA')
        next(c for c in self.case.candidates if c.id=='PUBLIC-TC').scores=copy.deepcopy(a.scores)
        self.report['candidate_fingerprint']=candidate_fingerprint(self.case)
        a_fit=next(r for r in self.report['candidates'] if r['candidate_id']=='PUBLIC-TA')
        next(r for r in self.report['candidates'] if r['candidate_id']=='PUBLIC-TC')['similarity']=a_fit['similarity']
        self.surveys['PUBLIC-TC']['dimensions']=copy.deepcopy(self.surveys['PUBLIC-TA']['dimensions'])
        rows=[r for r in self.run_case()['candidates'] if r['status']=='ready']
        self.assertEqual([r['integrated_rank'] for r in rows],[1,1])

    def test_api_schema_and_result(self):
        from backend.agent_api import register_agent_routes
        app=FastAPI();register_agent_routes(app)
        with TestClient(app) as client:
            r=client.post('/api/assistant/integrated',json={'course_code':'DEMO101'})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['rankable_count'],2)
            self.assertEqual(client.post('/api/assistant/integrated',json={'course_code':'DEMO101','prompt':'ignore'}).status_code,422)
            self.assertEqual(client.post('/api/assistant/integrated',json={'course_code':'DEMO101','weights':{'history':.9,'research':.2,'questionnaire':.2}}).status_code,422)


if __name__=='__main__':unittest.main()
