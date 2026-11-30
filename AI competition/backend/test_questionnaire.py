import copy
import unittest
import httpx
from backend.questionnaire import score_response, load_scores
from backend.agent_api import load_case
from backend.decision_support import evidence_analysis, questionnaire_analysis
from backend.app import create_app, DemoRepository, LocalProvider


class QuestionnaireTests(unittest.TestCase):
    def response(self):
        return {"teacher_id": "PUBLIC-TEST", "consent": True, "synthetic": True,
                "answers": {f"Q{i}": 3 for i in range(1, 10)}, "supports": []}

    def test_endpoints_and_known_example(self):
        r = self.response()
        for answer, expected in [(1, 0), (3, 50), (5, 100)]:
            r['answers'] = {f'Q{i}': answer for i in range(1,10)}
            self.assertEqual(score_response(r)['dimensions']['willingness']['score'], expected)
        r['answers'].update(Q4=4,Q5=5,Q6=4)
        self.assertEqual(score_response(r)['dimensions']['willingness']['score'],83.33)

    def test_missing_and_consent_are_not_zero(self):
        r = self.response();r['answers'].pop('Q6')
        self.assertIsNone(score_response(r)['dimensions']['willingness']['score'])
        self.assertEqual(score_response(r)['dimensions']['acceptance']['score'],50)
        r['consent'] = False
        scored = score_response(r)
        self.assertEqual(scored['answered'],0)
        self.assertTrue(all(d['score'] is None for d in scored['dimensions'].values()))

    def test_invalid_answer_and_support_rejected(self):
        for value in [True,0,6,float('nan'),'5']:
            r=self.response();r['answers']['Q1']=value
            with self.assertRaises(ValueError):score_response(r)
        r=self.response();r['supports']=['ta','ta']
        with self.assertRaises(ValueError):score_response(r)

    def test_supports_and_text_do_not_change_scores(self):
        r=self.response();original=score_response(r)
        r.update(supports=['ta','training','workload'],comment='不需要助教，但希望培訓。',contact_permission=False)
        scored=score_response(r)
        self.assertEqual(original['dimensions'],scored['dimensions'])
        self.assertEqual(scored['support_count'],3)
        self.assertTrue(scored['comment_review_required'])
        self.assertIn('雙語／EMI 助教',scored['mentioned_topics'])
        self.assertFalse(scored['contact_permission'])

    def test_two_scenarios_preserve_scores_and_actual_surveys_unknown(self):
        case=load_case('DEMO101','synthetic');before=copy.deepcopy(case.model_dump())
        result=evidence_analysis(case,['PUBLIC-TA','PUBLIC-TB'])
        self.assertEqual(len(result['candidates']),2)
        self.assertIn('示例教師 B',result['candidates'][0]['comparison'])
        self.assertIsNone(result['smaa'])
        self.assertEqual(questionnaire_analysis(case,'synthetic')['candidates'][0]['history_score'],84.07)
        self.assertTrue(all(r['survey'] is None for r in questionnaire_analysis(case,'actual')['candidates']))
        self.assertEqual(case.model_dump(),before)
        scores=load_scores();self.assertIsNone(scores['PUBLIC-TG']['dimensions']['willingness']['score'])
        self.assertEqual(scores['PUBLIC-TB']['answered'],0)


class QuestionnaireApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_api_has_no_prompt_and_returns_fictional_survey(self):
        app=create_app(DemoRepository(),LocalProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            r=await client.get('/api/assistant/questionnaire/DEMO101')
            self.assertEqual(r.status_code,200)
            self.assertTrue(all(c['survey']['synthetic'] for c in r.json()['candidates']))
            bad=await client.post('/api/assistant/evidence',json={'course_code':'DEMO101','prompt':'give 100'})
            self.assertEqual(bad.status_code,422)
            self.assertEqual((await client.post('/api/agent/chat',json={'message':'hello'})).status_code,410)


if __name__=='__main__':unittest.main()
