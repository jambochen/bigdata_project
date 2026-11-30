"""Add offline research evidence to existing Power BI models and page two.

Original SQL tables and official scores are untouched. Research trial snapshots
are embedded separately; no web/LLM query runs from Power BI refresh.
"""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.models import CourseCase
from backend.research_fit import build_report, candidate_fingerprint, compare
from backend.smaa import SMAAOptions

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/"
TYPES = {
    "ResearchFit": {"CandidateKey": "string", "CourseCode": "string", "Teacher": "string",
        "FitText": "string", "ResearchRaw": "string", "ResearchDisplay": "string", "MatchedTopics": "string",
        "SourceURL": "string", "CollectedAt": "string", "IdentityStatus": "string", "Note": "string"},
    "ResearchTrials": {"TrialKey": "string", "CandidateKey": "string", "CourseCode": "string", "Teacher": "string", "ARank": "int64", "WeightLabel": "string",
        "BScore": "double", "BRank": "int64", "BTop3": "double"},
    "ResearchWeights": {"WeightLabel": "string"},
    "ResearchStatus": {"CourseCode": "string", "StatusText": "string"},
}
RELATIONS = [("ResearchFit", "CandidateKey", "Candidates", "CandidateKey"),
             ("ResearchTrials", "CandidateKey", "Candidates", "CandidateKey"),
             ("ResearchTrials", "WeightLabel", "ResearchWeights", "WeightLabel"),
             ("ResearchStatus", "CourseCode", "Courses", "CourseCode")]
MEASURES = {
    "TrialRankText": 'IF(COUNTROWS(ResearchTrials)=0, BLANK(), IF(HASONEVALUE(ResearchWeights[WeightLabel]) && NOT ISBLANK(MAX(ResearchTrials[BRank])), FORMAT(MAX(ResearchTrials[BRank]), "0"), "未計算"))',
    "TrialScoreText": 'IF(COUNTROWS(ResearchTrials)=0, BLANK(), IF(HASONEVALUE(ResearchWeights[WeightLabel]) && NOT ISBLANK(MAX(ResearchTrials[BScore])), FORMAT(MAX(ResearchTrials[BScore]), "0.00"), "未計算"))',
}
STATUS_MEASURE = 'IF(HASONEVALUE(Courses[CourseCode]), SELECTEDVALUE(ResearchStatus[StatusText]), "請第一頁選擇單一課程")'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_sql_candidates():
    query = "SET NOCOUNT ON; SELECT * FROM pbi.Candidates ORDER BY CourseCode,Rank FOR JSON PATH, INCLUDE_NULL_VALUES;"
    result = subprocess.run(["sqlcmd", "-S", r".\SQLEXPRESS", "-E", "-C", "-d", "EMI_Demo",
        "-b", "-l", "15", "-f", "65001", "-y", "0", "-w", "65535", "-Q", query],
        capture_output=True, check=True)
    text = "".join(result.stdout.decode("utf-8-sig").splitlines()).strip()
    # sqlcmd disallows -h -1 with -y 0, so skip its generated JSON-column header.
    start = text.find("[")
    if start < 0:
        raise ValueError("SQL Server did not return candidate JSON.")
    return json.JSONDecoder().raw_decode(text[start:])[0]


def identity_label(status):
    return {"synthetic": "完全虛構示例", "exact_name_department_pending_review": "姓名＋系所對應，待人工核對",
            "manually_reviewed_profile_link": "已核對公開頁對應，非人事資格認證"}.get(status, "未知／待核對")


def flatten(candidates, bundles):
    tables = {name: [] for name in TYPES}
    tables["ResearchWeights"] = [{"WeightLabel": f"{w}%"} for w in (5, 10, 15)]
    codes = sorted({c["CourseCode"] for c in candidates})
    for code in codes:
        bundle = bundles.get(code)
        if not bundle:
            status = "尚無可對應的研究報告；原排名保留，B 版未計算。"
        else:
            missing = len(bundle["missing_candidates"])
            n = bundle["a_history_only"]["candidate_count"]
            status = (f"完整池 {n} 位；{missing} 位缺研究資料，B 版停用。" if missing else
                      f"完整池 {n} 位；B 為研究權重試驗，不更動原推薦。")
            if bundle["unreviewed_candidates"]:
                status += "教師網頁對應待核對。"
            if bundle["report"]["source_kind"] == "synthetic":
                status = "完全虛構；" + status
        tables["ResearchStatus"].append({"CourseCode": code, "StatusText": status})
    for c in candidates:
        code, identifier = c["CourseCode"], c["CandidateKey"].split("|", 1)[1]
        bundle = bundles.get(code)
        fit = next((r for r in bundle["report"]["candidates"] if r["candidate_id"] == identifier), None) if bundle else None
        similarity = fit["similarity"] if fit else None
        raw_research = "；".join(fit["research_raw"]) if fit else "尚無比對報告"
        tables["ResearchFit"].append({
            "CandidateKey": c["CandidateKey"], "CourseCode": code, "Teacher": c["Teacher"],
            "FitText": f"{similarity:.3f}" if similarity is not None else "未知",
            "ResearchRaw": raw_research,
            "ResearchDisplay": raw_research[:155] + ("…（完整原文見來源）" if len(raw_research) > 155 else ""),
            "MatchedTopics": "、".join(fit["matched_topics"]) if fit and fit["matched_topics"] else "未確認領域交集",
            "SourceURL": fit["source_url"] if fit and fit["source_url"] else "",
            "CollectedAt": fit["collected_at"] if fit and fit["collected_at"] else "合成示例／日期未知",
            "IdentityStatus": identity_label(fit["identity_status"]) if fit else "未知／待核對",
            "Note": (fit["missing_reason"] or fit.get("match_note") or "文字契合不代表授課能力或意願。") if fit else "資料尚未建置，B 版未計算。",
        })
        for w in (5, 10, 15):
            b = next((s for s in bundle["b_research_scenarios"] if abs(s["research_weight"] - w / 100) < 1e-9), None) if bundle else None
            result = next((r for r in b["result"]["candidates"] if r["candidate_id"] == identifier), None) if b else None
            tables["ResearchTrials"].append({"TrialKey": c["CandidateKey"] + f"|{w}",
                "CandidateKey": c["CandidateKey"], "WeightLabel": f"{w}%",
                "CourseCode": code, "Teacher": c["Teacher"], "ARank": c.get("Rank", 0),
                "BScore": result["baseline_score"] if result else None,
                "BRank": result["baseline_rank"] if result else None,
                "BTop3": result["top3_acceptability"] if result else None})
    return tables


def actual_tables():
    candidates = read_sql_candidates()
    bundles = {}
    for path in sorted((ROOT / "outputs/research_fit/cases").glob("*.json")):
        code = path.stem
        study_path = ROOT / f"outputs/research_fit/candidate_cases/{code}.json"
        original_path = ROOT / f"outputs/demo/{code}.json"
        if not study_path.is_file() or not original_path.is_file():
            continue
        study = CourseCase.model_validate(load(study_path))
        original = CourseCase.model_validate(load(original_path))
        # Verify rank-based IDs refer to the same evidence, not just same labels.
        subset = study.model_copy(deep=True)
        subset.candidates = [c for c in subset.candidates if c.id in {x.id for x in original.candidates}]
        if candidate_fingerprint(subset) != candidate_fingerprint(original):
            continue
        by_id = {c.id: c for c in original.candidates}
        sql_rows = [c for c in candidates if c["CourseCode"] == code]
        if any(row["CandidateKey"].split("|", 1)[1] not in by_id or
               abs(float(row["TotalScore"]) - sum(by_id[row["CandidateKey"].split("|", 1)[1]].scores.values())) > .03
               for row in sql_rows):
            continue
        bundles[code] = compare(study, load(path), SMAAOptions())
    return flatten(candidates, bundles)


def public_tables(candidates, full_cases):
    from build_research_fit import fictional_research_inputs
    texts, snapshot = fictional_research_inputs()
    bundles = {}
    for raw in full_cases:
        case = CourseCase.model_validate(raw)
        title, objective = texts[case.course_code]
        report = build_report(case, {"course_name": title, "objectives": objective,
            "department": "資訊工程學系", "source_reference": "Invented Power BI curriculum"}, snapshot)
        bundles[case.course_code] = compare(case, report, SMAAOptions())
    return flatten(candidates, bundles)


def m_literal(value):
    if value is None:
        return "null"
    if isinstance(value, str):
        return '"' + value.replace('"', '""').replace("\r", "#(cr)").replace("\n", "#(lf)") + '"'
    return str(value)


def m_expression(name, rows):
    types = TYPES[name]
    column_types = {"string": "type text", "double": "type number", "int64": "Int64.Type"}
    values = ["        {" + ", ".join(m_literal(row[col]) for col in types) + "}" for row in rows]
    transforms = ", ".join("{" + m_literal(col) + ", " + column_types[t] + "}" for col, t in types.items())
    return ["let", "    Source = #table({" + ", ".join(m_literal(col) for col in types) + "}, {",
            ",\n".join(values), "    }),", "    Typed = Table.TransformColumnTypes(Source, {" + transforms + "})", "in", "    Typed"]


def relationship_ids():
    return [(str(uuid.uuid5(uuid.NAMESPACE_URL, "emi-research:" + ":".join(r))), r) for r in RELATIONS]


def install_model(semantic, tables):
    bim = semantic / "model.bim"
    if bim.is_file():
        model = load(bim)
        model["model"]["tables"] = [t for t in model["model"]["tables"] if t["name"] not in TYPES]
        for name, rows in tables.items():
            table = {"name": name, "columns": [{"name": col, "dataType": kind, "sourceColumn": col,
                     "summarizeBy": "none", **({"dataCategory": "WebUrl"} if col == "SourceURL" else {})}
                    for col, kind in TYPES[name].items()],
                "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": m_expression(name, rows)}}]}
            if name == "ResearchTrials":
                table["measures"] = [{"name": key, "expression": val} for key, val in MEASURES.items()]
            elif name == "ResearchStatus":
                table["measures"] = [{"name": "ResearchStatusDisplay", "expression": STATUS_MEASURE}]
            model["model"]["tables"].append(table)
        relation_ids = {identifier for identifier, _ in relationship_ids()}
        relations = [r for r in model["model"].get("relationships", []) if r["name"] not in relation_ids]
        relations += [{"name": identifier, "fromTable": r[0], "fromColumn": r[1], "toTable": r[2],
                       "toColumn": r[3], "crossFilteringBehavior": "oneDirection"} for identifier, r in relationship_ids()]
        model["model"]["relationships"] = relations
        save(bim, model)
    else:
        definition = semantic / "definition"
        for name, rows in tables.items():
            lines = [f"table {name}"]
            if name == "ResearchTrials":
                for key, val in MEASURES.items():
                    lines += [f"\n\tmeasure {key} = {val}"]
            elif name == "ResearchStatus":
                lines += [f"\n\tmeasure ResearchStatusDisplay = {STATUS_MEASURE}"]
            for col, kind in TYPES[name].items():
                lines += [f"\n\tcolumn {col}", f"\t\tdataType: {kind}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {col}"]
                if col == "SourceURL":
                    lines += ["\t\tdataCategory: WebUrl"]
            lines += [f"\n\tpartition {name} = m", "\t\tmode: import", "\t\tsource ="]
            lines += ["\t\t\t\t" + line for part in m_expression(name, rows) for line in part.splitlines()]
            path = definition / f"tables/{name}.tmdl"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        path = definition / "model.tmdl"
        text = path.read_text(encoding="utf-8")
        for name in tables:
            if f"ref table {name}\n" not in text:
                text += f"\nref table {name}\n"
        path.write_text(text, encoding="utf-8")
        path = definition / "relationships.tmdl"
        text = path.read_text(encoding="utf-8")
        for identifier, r in relationship_ids():
            if f"relationship {identifier}" not in text:
                text += f"\nrelationship {identifier}\n\tfromColumn: {r[0]}.{r[1]}\n\ttoColumn: {r[2]}.{r[3]}\n"
        path.write_text(text, encoding="utf-8")


def lit(value):
    return {"expr": {"Literal": {"Value": value}}}


def field(table, column, measure=False):
    return {"Measure" if measure else "Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def install_page(report, public):
    page = report / "definition/pages/CandidateDetail"
    config = load(page / "page.json")
    x, width, left, left_width = (308, 948, 24, 260) if public else (370, 860, 44, 265)
    evidence_name, reason_name = ("Evidence", "Reasons") if public else ("EvidenceDetail", "ReasonDetail")
    for name, rect in [("SelectedCourseCard", [left, 83, left_width, 105]),
                       (reason_name, [left, 316, left_width, 164]),
                       (evidence_name, [x, 516, width, 158])]:
        path = page / f"visuals/{name}/visual.json"
        visual = load(path)
        visual["position"].update(dict(zip(["x", "y", "width", "height"], rect)))
        if name == reason_name:
            values = visual["visual"]["query"]["queryState"]["Values"]
            values["projections"] = [p for p in values["projections"]
                                     if p.get("field", {}).get("Column", {}).get("Property") != "Review"]
            visual["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"] = lit("'點橫條連動摘要'")
        save(path, visual)

    def table(name, columns, rect, title):
        projections = [{"field": field(t, c, m), "queryRef": t + "." + c, "displayName": label}
                       for t, c, label, m in columns]
        visual = {"$schema": SCHEMA + "report/definition/visualContainer/2.1.0/schema.json", "name": name,
            "position": dict(zip(["x", "y", "width", "height"], rect), z=2, tabOrder=10),
            "visual": {"visualType": "tableEx", "query": {"queryState": {"Values": {"projections": projections}}},
                "objects": {"columnHeaders": [{"properties": {"fontSize": lit("9D")}}],
                            "totals": [{"properties": {"show": lit("false")}}],
                            "values": [{"properties": {"fontSize": lit("9D"), "wordWrap": lit("true"), "urlIcon": lit("true")}}]},
                "visualContainerObjects": {"title": [{"properties": {"show": lit("true"), "text": lit("'" + title + "'"),
                    "fontSize": lit("11D"), "fontColor": {"solid": {"color": lit("'#243746'")}}}}],
                    "background": [{"properties": {"color": {"solid": {"color": lit("'#FFFFFF'")}}, "transparency": lit("0D")}}]}}}
        save(page / f"visuals/{name}/visual.json", visual)
        return visual

    table("ResearchProfiles", [("Candidates", "Teacher", "教師", False),
        ("ResearchFit", "FitText", "文字契合", False), ("ResearchFit", "ResearchDisplay", "研究專長摘錄", False),
        ("ResearchFit", "MatchedTopics", "領域交集", False), ("ResearchFit", "IdentityStatus", "對應狀態", False),
        ("ResearchFit", "SourceURL", "來源", False), ("ResearchFit", "CollectedAt", "擷取時間", False),
        ("ResearchFit", "Note", "解讀限制", False)], [x, 344, width, 150], "研究專長與來源｜文字契合不等於授課能力或意願")
    table("ResearchTrialRanks", [("ResearchTrials", "Teacher", "教師", False), ("ResearchTrials", "ARank", "A名次", False),
        ("ResearchTrials", "TrialRankText", "B名次", True), ("ResearchTrials", "TrialScoreText", "B分數", True)],
        [left, 500, left_width, 174], "A/B 試驗｜原排名不變")
    from powerbi_course_display import make_course_card
    status = make_course_card({"x": x, "y": 294, "width": width, "height": 42})
    status["name"] = "ResearchTrialStatus"
    status["visual"]["query"]["queryState"]["Data"]["projections"] = [{
        "field": field("ResearchStatus", "ResearchStatusDisplay", True),
        "queryRef": "ResearchStatus.ResearchStatusDisplay"}]
    for key in ("title", "subTitle"):
        status["visual"]["visualContainerObjects"][key][0]["properties"]["show"] = lit("false")
    status["visual"]["objects"]["value"] = [{"properties": {"fontSize": lit("10D"),
        "horizontalAlignment": lit("'left'")}, "selector": {"id": "default"}}]
    status["visual"]["objects"]["layout"][0]["properties"]["paddingUniform"] = lit("2D")
    save(page / "visuals/ResearchTrialStatus/visual.json", status)
    selector = table("ResearchWeightSelector", [("ResearchWeights", "WeightLabel", "試驗權重", False)],
                     [left, 196, left_width, 90], "研究試驗權重（非正式）")
    selector["visual"]["visualType"] = "slicer"
    selector["visual"]["objects"] = {
        "items": [{"properties": {"fontSize": lit("9D")}}],
        "header": [{"properties": {"show": lit("false")}}],
        "selection": [{"properties": {"singleSelect": lit("true"), "selectAllCheckboxEnabled": lit("false")}}],
        "general": [{"properties": {"filter": {"filter": {"Version": 2,
            "From": [{"Name": "w", "Entity": "ResearchWeights", "Type": 0}], "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "w"}}, "Property": "WeightLabel"}}],
                "Values": [[{"Literal": {"Value": "'10%'"}}]]}}}]}}}}]}
    save(page / "visuals/ResearchWeightSelector/visual.json", selector)
    interactions = config.setdefault("visualInteractions", [])
    new_names = {"ResearchProfiles", "ResearchTrialRanks", "ResearchTrialStatus", "ResearchWeightSelector"}
    interactions[:] = [r for r in interactions if r["source"] not in new_names and r["target"] not in new_names]
    interactions.extend([{"source": "TeacherScores", "target": target, "type": "DataFilter"}
                         for target in ("ResearchProfiles", "ResearchTrialRanks")])
    interactions.extend([{"source": "TeacherScores", "target": target, "type": "NoFilter"}
                         for target in ("ResearchTrialStatus", "ResearchWeightSelector")])
    # Supplementary selectors must never reorder/filter the official recommendation.
    visuals = [p.parent.name for p in (page / "visuals").glob("*/visual.json")]
    for source in new_names:
        for target in visuals:
            if source == target:
                continue
            kind = "DataFilter" if source == "ResearchWeightSelector" and target == "ResearchTrialRanks" else "NoFilter"
            interactions.append({"source": source, "target": target, "type": kind})
    save(page / "page.json", config)


def install_public(destination, full_cases):
    candidates = load(destination / "data/Candidates.json")
    tables = public_tables(candidates, full_cases)
    install_model(destination / "EMI_Public.SemanticModel", tables)
    install_page(destination / "EMI_Public.Report", True)
    for name, rows in tables.items():
        save(destination / f"data/{name}.json", rows)
    return tables


def install_actual(destination=None):
    destination = destination or ROOT / "outputs/powerbi_hiring_style"
    tables = actual_tables()
    install_model(destination / "EMI.SemanticModel", tables)
    install_page(destination / "EMI.Report", False)
    for name, rows in tables.items():
        save(ROOT / f"outputs/powerbi_research/data/{name}.json", rows)
    return tables
