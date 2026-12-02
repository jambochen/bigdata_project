"""Power BI research relationships, privacy boundary and selection invariants."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_public_demo import build
from powerbi_research import flatten, install_model, TYPES


class PowerBIResearchTests(unittest.TestCase):
    def test_public_tables_keys_and_weights_do_not_filter_official_ranking(self):
        with TemporaryDirectory() as temp, patch("powerbi_research.read_sql_candidates", side_effect=AssertionError("Private SQL forbidden")):
            root = Path(temp)
            build(root)
            model = json.loads((root / "EMI_Public.SemanticModel/model.bim").read_text(encoding="utf-8"))
            self.assertEqual(len(model["model"]["tables"]), 10)
            original = json.loads((root / "data/Candidates.json").read_text(encoding="utf-8"))
            fit = json.loads((root / "data/ResearchFit.json").read_text(encoding="utf-8"))
            trials = json.loads((root / "data/ResearchTrials.json").read_text(encoding="utf-8"))
            keys = {c["CandidateKey"] for c in original}
            self.assertEqual({c["CandidateKey"] for c in fit}, keys)
            self.assertEqual(len(trials), 3 * len(original))
            self.assertEqual(len({c["TrialKey"] for c in trials}), len(trials))
            self.assertTrue(all(c["SourceURL"] == "" for c in fit))
            page = json.loads((root / "EMI_Public.Report/definition/pages/CandidateDetail/page.json").read_text(encoding="utf-8"))
            interactions = page["visualInteractions"]
            self.assertIn({"source": "ResearchWeightSelector", "target": "TeacherScores", "type": "NoFilter"}, interactions)
            self.assertIn({"source": "TeacherScores", "target": "ResearchProfiles", "type": "DataFilter"}, interactions)
            for table in model["model"]["tables"]:
                expression = "\n".join(table["partitions"][0]["source"]["expression"])
                self.assertIn("#table", expression)
                for forbidden in ("Sql.Database", "File.Contents", "Web.Contents", "outputs/"):
                    self.assertNotIn(forbidden, expression)

    def test_missing_research_is_not_zero_and_original_scores_untouched(self):
        candidates = [{"CandidateKey": "TEST|R1", "CourseCode": "TEST", "Teacher": "測試O師", "TotalScore": 77}]
        before = copy.deepcopy(candidates)
        tables = flatten(candidates, {})
        self.assertEqual(tables["ResearchFit"][0]["FitText"], "未知")
        self.assertTrue(all(r["BScore"] is None and r["BRank"] is None for r in tables["ResearchTrials"]))
        self.assertEqual(candidates, before)

    def test_tmdl_install_is_idempotent_and_m_lines_are_indented(self):
        with TemporaryDirectory() as temp:
            semantic = Path(temp)
            (semantic / "definition/tables").mkdir(parents=True)
            (semantic / "definition/model.tmdl").write_text("model Model\n\nref table Candidates\n", encoding="utf-8")
            (semantic / "definition/relationships.tmdl").write_text("", encoding="utf-8")
            tables = flatten([{"CandidateKey": "TEST|R1", "CourseCode": "TEST", "Teacher": "測試"}], {})
            install_model(semantic, tables)
            first = {p.name: p.read_bytes() for p in semantic.rglob("*.tmdl")}
            install_model(semantic, tables)
            self.assertEqual(first, {p.name: p.read_bytes() for p in semantic.rglob("*.tmdl")})
            for name in TYPES:
                text = (semantic / f"definition/tables/{name}.tmdl").read_text(encoding="utf-8")
                self.assertTrue(all(l.startswith("\t\t\t\t") for l in text.split("\t\tsource =\n")[1].splitlines()))


if __name__ == "__main__":
    unittest.main()
