from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
import os
import json

import httpx

from backend.app import Draft, Evidence, ExplanationInput, JsonCourseRepository, LocalProvider, create_app, explain_facts
from backend.app import AzureProvider, DemoRepository, Explanation, Reason


class EvidenceContractTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.repo = JsonCourseRepository(Path(__file__).with_name("case.json"))

    async def test_missing_actual_data_requires_explicit_source_switch(self):
        app = create_app(self.repo, LocalProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            url = "/api/courses/CE2005"
            self.assertEqual((await client.get(url + "/candidates")).status_code, 503)
            selection = {"candidate_ids": ["A", "B"]}
            self.assertEqual((await client.post(url + "/explanation", json=selection)).status_code, 503)
            case = (await client.get(url + "/candidates?synthetic=true")).json()
            self.assertEqual(case["data_source"], "synthetic")
            first, second = case["candidates"][:2]
            self.assertEqual(first["facts"]["unknown_emi"], ["E1"])
            self.assertEqual(first["facts"]["formal"], [])
            self.assertEqual(second["facts"]["formal"], ["E2"])
            self.assertEqual(second["facts"]["same_formal"], [])

    async def test_insufficient_candidates_and_scores_recomputed(self):
        repo = DemoRepository()
        case = repo.get_case("DEMO-LOW")
        self.assertEqual(len(case.candidates), 1)
        self.assertEqual(sum(case.candidates[0].scores.values()), 10)
        app = create_app(repo, LocalProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            result = (await client.get('/api/courses/DEMO-LOW/candidates?synthetic=true')).json()
            self.assertIn('未達三位', result['coverage_warning'])
            response = await client.post('/api/courses/DEMO-LOW/explanation?synthetic=true', json={'candidate_ids':['L1']})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(all(r['evidence_ids']==['LOW-E1'] for r in response.json()['reasons']))

    async def test_azure_missing_settings_keeps_candidates_available(self):
        with patch.dict(os.environ, {'AZURE_OPENAI_ENDPOINT':'','AZURE_OPENAI_DEPLOYMENT':'','AZURE_OPENAI_API_KEY':''}):
            app = create_app(DemoRepository(), AzureProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            self.assertEqual((await client.get('/api/courses/CE2005/candidates?synthetic=true')).status_code,200)
            response=await client.post('/api/courses/CE2005/explanation?synthetic=true',json={'candidate_ids':['A']})
            self.assertEqual(response.status_code,503)
            self.assertIn('AZURE_OPENAI_DEPLOYMENT',response.json()['detail'])

    async def test_azure_request_and_references_with_mock_transport(self):
        def handle(request):
            self.assertEqual(str(request.url),'https://example.openai.azure.com/openai/v1/chat/completions')
            body=json.loads(request.content)
            self.assertEqual(body['model'],'test-deployment')
            self.assertTrue(body['response_format']['json_schema']['strict'])
            self.assertNotIn('實際教師',request.content.decode())
            return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps({'reasons':[{'candidate_id':'A','fact':'same_course'}]})}}]})
        original=httpx.AsyncClient
        with patch.dict(os.environ,{'AZURE_OPENAI_ENDPOINT':'https://example.openai.azure.com','AZURE_OPENAI_DEPLOYMENT':'test-deployment','AZURE_OPENAI_API_KEY':'test-only'}):
            provider=AzureProvider()
        with patch('backend.app.httpx.AsyncClient',side_effect=lambda **kw: original(transport=httpx.MockTransport(handle),**kw)):
            case=DemoRepository().get_case('CE2005')
            case.candidates=[c for c in case.candidates if c.id=='A']
            result=await provider.explain(ExplanationInput(**case.model_dump(),comparison=None))
        self.assertEqual(result.source,'azure')
        self.assertEqual(result.reasons[0].evidence_ids,['E1'])

    async def test_foreign_citations_rejected(self):
        class InvalidProvider:
            async def explain(self, case):
                return Explanation(source='azure',reasons=[Reason(candidate_id='A',text='bad',evidence_ids=['E2'])])
        app=create_app(DemoRepository(),InvalidProvider())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            r=await client.post('/api/courses/CE2005/explanation?synthetic=true',json={'candidate_ids':['A']})
            self.assertEqual(r.status_code,502)

    async def test_actual_data_never_calls_cloud_provider(self):
        class ForbiddenProvider:
            async def explain(self, case):
                raise AssertionError('actual data sent to provider')
        repo=JsonCourseRepository(Path(__file__).with_name('case.json'))
        app=create_app(repo,ForbiddenProvider(),actual=repo)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            response=await client.post('/api/courses/CE2005/explanation',json={'candidate_ids':['A']})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['source'],'local')

    def test_model_cannot_claim_formal_emi_for_unknown_record(self):
        case = self.repo.get_case("CE2005")
        payload = ExplanationInput(**case.model_dump(), comparison=None)
        draft = Draft.model_validate({"reasons": [{"candidate_id": "A", "fact": "formal"}]})
        with self.assertRaises(ValueError):
            explain_facts(payload, draft, "codex")

    def test_legacy_display_labels_have_course_codes(self):
        for label, expected in [("CE2005", "CE2005"), ("CE2005 示例", "CE2005"), ("相關課程 DEMO101", "DEMO101")]:
            evidence = Evidence(id="E", course=label, term="1", language="英語", emi="未知")
            self.assertEqual(evidence.course_code, expected)
