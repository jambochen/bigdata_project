"""Offline two-scenario Power BI snapshots; actual surveys stay unknown."""
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.models import CourseCase
from backend.decision_support import evidence_analysis
from backend.questionnaire import load_scores
from powerbi_research import m_literal, lit, field, read_sql_candidates

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
TYPES = {
    "ScenarioEvidence": {k: "string" for k in ("CandidateKey", "Teacher", "Comparison", "EvidenceIDs", "LatestEnglish", "MissingData")},
    "TeacherSurvey": {**{k: "string" for k in ("CandidateKey", "Teacher", "AcceptanceText", "WillingnessText", "ConfidenceText",
        "Contact", "Supports", "SupportCountText", "Comment", "Status", "Coverage", "ResponseID")},
        "Acceptance": "double", "Willingness": "double", "Confidence": "double", "SupportCount": "int64"},
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def tables_for(candidates, cases, public):
    survey = load_scores() if public else {}
    output = {name: [] for name in TYPES}
    evidence = {}
    for case in cases:
        for row in evidence_analysis(case)["candidates"]:
            evidence[case.course_code + "|" + row["candidate_id"]] = row
    for c in candidates:
        key, teacher = c["CandidateKey"], c["Teacher"]
        row = evidence.get(key)
        output["ScenarioEvidence"].append({"CandidateKey": key, "Teacher": teacher,
            "Comparison": row["comparison"] if row else "尚無通過鍵值驗證的完整比較快照，原排名保留。",
            "EvidenceIDs": "、".join(row["comparison_evidence_ids"]) if row else "請由下方授課紀錄查證",
            "LatestEnglish": row["latest_english_term"] or "未見紀錄" if row else "未知",
            "MissingData": "當期資格、排課與教師確認意願仍需人工確認。"})
        s = survey.get(key.split("|", 1)[1])
        dims = s["dimensions"] if s else {}
        scores = {col: dims.get(name, {}).get("score") for col, name in
                  [("Acceptance", "acceptance"), ("Willingness", "willingness"), ("Confidence", "confidence")]}
        output["TeacherSurvey"].append({"CandidateKey": key, "Teacher": teacher, **scores,
            **{col + "Text": "未知" if v is None else f"{v:.2f}" for col, v in scores.items()},
            "Contact": "可聯繫" if s and s["contact_permission"] is True else "不同意聯繫" if s and s["contact_permission"] is False else "未知／尚未決定",
            "Supports": "、".join(s["supports"]) or "未勾選" if s and s["consent"] else "未知",
            "SupportCountText": str(s["support_count"]) if s and s["support_count"] is not None else "未知",
            "Comment": s["comment"] or "未提供" if s and s["consent"] else "未知／未同意分析",
            "Status": s["status"] if s else "無已授權可對應問卷",
            "Coverage": f"{s['answered']}/9" if s else "0/9（未知）", "ResponseID": s["response_id"] if s else "",
            "SupportCount": s["support_count"] if s else None})
    return output


def install_model(semantic, tables, schemas=None):
    schemas = schemas or TYPES
    def m(name):
        types = schemas[name]
        kinds = {"string": "type text", "double": "type number", "int64": "Int64.Type"}
        return ["let", "    Source = #table({" + ", ".join(m_literal(c) for c in types) + "}, {",
                ",\n".join("        {" + ", ".join(m_literal(r[c]) for c in types) + "}" for r in tables[name]),
                "    }),", "    Typed = Table.TransformColumnTypes(Source, {" + ", ".join("{" + m_literal(c) + ", " + kinds[t] + "}" for c, t in types.items()) + "})", "in", "    Typed"]
    identifiers = {name: str(uuid.uuid5(uuid.NAMESPACE_URL, "emi-scenario:" + name)) for name in schemas}
    bim = semantic / "model.bim"
    if bim.is_file():
        model = json.loads(bim.read_text(encoding="utf-8-sig"))
        model["model"]["tables"] = [t for t in model["model"]["tables"] if t["name"] not in schemas]
        for name, cols in schemas.items():
            model["model"]["tables"].append({"name": name,
                "columns": [{"name": c, "sourceColumn": c, "dataType": t, "summarizeBy": "none"} for c, t in cols.items()],
                "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": m(name)}}]})
        for table in model["model"]["tables"]:
            table["measures"] = [v for v in table.get("measures", []) if v["name"] != "AgentLaunchUrl"]
        rel = [r for r in model["model"].get("relationships", []) if r["name"] not in identifiers.values()]
        rel += [{"name": identifiers[name], "fromTable": name, "fromColumn": "CandidateKey",
                 "toTable": "Candidates", "toColumn": "CandidateKey", "crossFilteringBehavior": "oneDirection"} for name in schemas]
        model["model"]["relationships"] = rel
        save(bim, model)
    else:
        definition = semantic / "definition"
        for name, cols in schemas.items():
            text = [f"table {name}"]
            for c, t in cols.items():
                text += [f"\n\tcolumn {c}", f"\t\tdataType: {t}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}"]
            text += [f"\n\tpartition {name} = m", "\t\tmode: import", "\t\tsource ="]
            text += ["\t\t\t\t" + line for part in m(name) for line in part.splitlines()]
            (definition / f"tables/{name}.tmdl").write_text("\n".join(text) + "\n", encoding="utf-8")
        p = definition / "model.tmdl"; text = p.read_text(encoding="utf-8-sig")
        for name in schemas:
            if f"ref table {name}\n" not in text: text += f"\nref table {name}\n"
        p.write_text(text, encoding="utf-8")
        p = definition / "relationships.tmdl"; text = p.read_text(encoding="utf-8-sig")
        for name, identifier in identifiers.items():
            if f"relationship {identifier}" not in text:
                text += f"\nrelationship {identifier}\n\tfromColumn: {name}.CandidateKey\n\ttoColumn: Candidates.CandidateKey\n"
        p.write_text(text, encoding="utf-8")
        p = definition / "tables/Courses.tmdl"; text = p.read_text(encoding="utf-8-sig")
        text = re.sub(r"(?ms)^\tmeasure AgentLaunchUrl =.*?(?=^\t(?:measure|column|partition)\b|\Z)", "", text)
        p.write_text(text, encoding="utf-8")


def install_page(report, public):
    for p in report.glob("definition/pages/*/visuals/OpenAgent/visual.json"):
        p.unlink()
    for p in report.glob("definition/pages/*/page.json"):
        config = json.loads(p.read_text(encoding="utf-8-sig"))
        config["visualInteractions"] = [i for i in config.get("visualInteractions", []) if "OpenAgent" not in (i["source"], i["target"])]
        save(p, config)
    page = report / "definition/pages/CandidateDetail"
    config = json.loads((page / "page.json").read_text(encoding="utf-8-sig"))
    config.update(height=1080, displayOption="FitToWidth")
    positions = {"SelectedCourseCard": [35, 80, 280, 105], "TeacherScores": [350, 80, 880, 180],
        "Reasons" if public else "ReasonDetail": [35, 235, 280, 170],
        "Evidence" if public else "EvidenceDetail": [350, 675, 880, 160],
        "ResearchProfiles": [350, 875, 880, 165], "ResearchTrialStatus": [350, 840, 880, 32],
        "ResearchWeightSelector": [35, 735, 280, 90], "ResearchTrialRanks": [35, 850, 280, 190]}
    for name, rect in positions.items():
        p = page / f"visuals/{name}/visual.json"
        v = json.loads(p.read_text(encoding="utf-8-sig"));v["position"].update(dict(zip(["x", "y", "width", "height"], rect)));save(p, v)
    def table(name, source, columns, rect, title):
        v = {"$schema": SCHEMA + "visualContainer/2.1.0/schema.json", "name": name,
            "position": dict(zip(["x", "y", "width", "height"], rect), z=3, tabOrder=10),
            "visual": {"visualType": "tableEx", "query": {"queryState": {"Values": {"projections": [
                {"field": field(source, c), "queryRef": source + "." + c, "displayName": label} for c, label in columns]}}},
            "objects": {"columnHeaders": [{"properties": {"fontSize": lit("10D")}}],
                        "values": [{"properties": {"fontSize": lit("10D"), "wordWrap": lit("true")}}]},
            "visualContainerObjects": {"title": [{"properties": {"show": lit("true"), "text": lit("'" + title + "'"), "fontSize": lit("12D"),
                "fontColor": {"solid": {"color": lit("'#243746'")}}}}],
                "background": [{"properties": {"transparency": lit("0D"), "color": {"solid": {"color": lit("'#FFFFFF'")}}}}]}}}
        save(page / f"visuals/{name}/visual.json", v)
    table("ScenarioEvidence", "ScenarioEvidence", [("Teacher", "教師"), ("Comparison", "分數差異與比較依據"),
          ("LatestEnglish", "最近英語授課"), ("EvidenceIDs", "查證紀錄 ID")], [350, 290, 880, 140], "情境一｜推薦證據比較（點選教師橫條連動）")
    table("SurveyScores", "TeacherSurvey", [("Teacher", "教師"), ("AcceptanceText", "接受程度"), ("WillingnessText", "承接意願"),
          ("ConfidenceText", "自評準備"), ("Contact", "聯繫許可"), ("Coverage", "有效題數"), ("Status", "填答狀態"),
          ("SupportCountText", "支援項數"),
          ("Supports", "支援需求，不扣分")], [350, 465, 880, 165], "情境二｜虛構教師問卷量化（三構面 0–100，各自解讀）")
    table("SurveyComments", "TeacherSurvey", [("Teacher", "教師"), ("Comment", "虛構回答原文（人工核對）")],
          [35, 465, 280, 215], "問卷原文｜不以文字推定好壞")
    def note(name, text, rect):
        v = {"$schema": SCHEMA + "visualContainer/2.1.0/schema.json", "name": name,
             "position": dict(zip(["x", "y", "width", "height"], rect), z=4, tabOrder=11),
             "visual": {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
                 {"textRuns": [{"value": text, "textStyle": {"fontFamily": "Microsoft JhengHei", "fontSize": "11pt", "color": "#243746"}}]}]}}]}}}
        save(page / f"visuals/{name}/visual.json", v)
    note("ScenarioNote", "兩個情境：授課證據比較／問卷量化。無語言模型、無詢問 AI 連結。向下捲動可看研究專長。", [35, 190, 280, 45])
    note("SurveyNote", "問卷與回答完全虛構，未驗證信效度；缺答不補零，三構面不加入授課總分。" if public else
         "真人尚無獲授權問卷，均顯示未知；未配對任何虛構回答。", [350, 632, 880, 36])
    controlled = {"ScenarioEvidence", "SurveyScores", "SurveyComments"}
    interactions = [i for i in config.get("visualInteractions", []) if i["source"] not in controlled and i["target"] not in controlled]
    interactions += [{"source": "TeacherScores", "target": target, "type": "DataFilter"} for target in controlled]
    names = [p.parent.name for p in (page / "visuals").glob("*/visual.json")]
    interactions += [{"source": source, "target": target, "type": "NoFilter"} for source in controlled for target in names if source != target]
    interactions += [{"source": source, "target": target, "type": "NoFilter"}
        for source in ("ResearchProfiles", "ResearchTrialRanks", "ResearchTrialStatus", "ResearchWeightSelector")
        for target in controlled | {"ScenarioNote", "SurveyNote"}]
    interactions += [{"source": "SelectedCourseCard", "target": target, "type": "NoFilter"}
                     for target in ("ScenarioNote", "SurveyNote")]
    config["visualInteractions"] = [dict(zip(("source", "target", "type"), key))
        for key in sorted({(i["source"], i["target"], i["type"]) for i in interactions})]
    save(page / "page.json", config)


def install(destination, public):
    destination = Path(destination);prefix = "EMI_Public" if public else "EMI"
    candidates = json.loads((destination / "data/Candidates.json").read_text(encoding="utf-8")) if public else read_sql_candidates()
    cases = []
    case_dir = destination / "cases" if public else ROOT / "outputs/demo"
    for p in case_dir.glob("*.json"):
        if not p.stem.startswith("DEMO" if public else "CE"):
            continue
        case = CourseCase.model_validate_json(p.read_text(encoding="utf-8"))
        if not public:
            sql = {r["CandidateKey"].split("|", 1)[1]: r for r in candidates if r["CourseCode"] == case.course_code}
            if any(c.id not in sql or abs(sum(c.scores.values()) - float(sql[c.id]["TotalScore"])) > .03 for c in case.candidates):
                continue
            for c in case.candidates:
                c.name = sql[c.id]["Teacher"]
        cases.append(case)
    tables = tables_for(candidates, cases, public)
    install_model(destination / f"{prefix}.SemanticModel", tables)
    install_page(destination / f"{prefix}.Report", public)
    for name, rows in tables.items():save(destination / f"data/{name}.json", rows)
    from powerbi_integrated import install as install_integrated
    install_integrated(destination, public, candidates=candidates, cases=cases)
    return tables


if __name__ == "__main__":
    install(ROOT / "public_demo", True)
    install(ROOT / "outputs/powerbi_hiring_style", False)
    print("Updated both two-scenario reports; removed model-chat URL buttons.")
