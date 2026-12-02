import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from build_public_demo import build
from powerbi_scenarios import tables_for


class PowerBIScenarioTests(unittest.TestCase):
    def test_no_model_links_and_course_teacher_relationships(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);build(root)
            model=json.loads((root/'EMI_Public.SemanticModel/model.bim').read_text(encoding='utf-8'))
            self.assertFalse(any(m['name']=='AgentLaunchUrl' for t in model['model']['tables'] for m in t.get('measures',[])))
            report=root/'EMI_Public.Report/definition/pages'
            self.assertFalse(list(report.glob('*/visuals/OpenAgent/visual.json')))
            page=json.loads((report/'CandidateDetail/page.json').read_text(encoding='utf-8'))
            for target in ['SurveyScores','SurveyComments','ScenarioEvidence','IntegratedBreakdown']:
                self.assertIn({'source':'TeacherScores','target':target,'type':'DataFilter'},page['visualInteractions'])
            original=json.loads((root/'data/Candidates.json').read_text(encoding='utf-8'))
            survey=json.loads((root/'data/TeacherSurvey.json').read_text(encoding='utf-8'))
            self.assertEqual({r['CandidateKey'] for r in original},{r['CandidateKey'] for r in survey})
            g=next(r for r in survey if r['CandidateKey']=='DEMO101|PUBLIC-TG')
            self.assertIsNone(g['Willingness']);self.assertEqual(g['WillingnessText'],'未知')
            b=next(r for r in survey if r['CandidateKey']=='DEMO101|PUBLIC-TB')
            self.assertIsNone(b['Acceptance']);self.assertEqual(b['Status'],'未同意分析')
            integrated=json.loads((root/'data/IntegratedRecommendation.json').read_text(encoding='utf-8'))
            self.assertEqual({r['CandidateKey'] for r in original},{r['CandidateKey'] for r in integrated})
            a=next(r for r in integrated if r['CandidateKey']=='DEMO101|PUBLIC-TA')
            self.assertEqual(a['IntegratedScore'],73.53);self.assertEqual(a['IntegratedRank'],1)
            self.assertTrue(all(r['IntegratedScore'] is None for r in integrated if r['CandidateKey']=='DEMO101|PUBLIC-TG'))
            bar=json.loads((report/'CandidateDetail/visuals/TeacherScores/visual.json').read_text(encoding='utf-8'))
            self.assertIn('SelectedCourseIntegratedScore',json.dumps(bar))
            self.assertNotIn('Candidates.SelectedCourseScore',json.dumps(bar))

    def test_actual_teacher_never_receives_synthetic_answers_even_if_id_matches(self):
        rows=[{'CandidateKey':'CE2005|PUBLIC-TA','Teacher':'真實教師遮罩'}]
        out=tables_for(rows,[],False)['TeacherSurvey'][0]
        self.assertIsNone(out['Acceptance']);self.assertEqual(out['AcceptanceText'],'未知')
        self.assertEqual(out['Status'],'無已授權可對應問卷')


if __name__=='__main__':unittest.main()
