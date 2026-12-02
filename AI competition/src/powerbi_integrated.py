"""Display integrated scores on both pages; keep incomplete candidates visible."""
import copy
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.integrated_scoring import integrated_recommendation, IntegrationWeights
from powerbi_scenarios import install_model, save
from powerbi_research import field, lit

NAME = "IntegratedRecommendation"
TYPES = {NAME: {**{c: "string" for c in ("CandidateKey", "CourseCode", "Teacher", "Status", "Missing", "Weights", "ScoreText", "RankText")},
    **{c: "double" for c in ("HistoryScore", "ResearchScore", "SurveyScore", "HistoryContribution", "ResearchContribution", "SurveyContribution", "IntegratedScore", "RankableScore")},
    "IntegratedRank": "int64"}}
MEASURE = 'IF(HASONEVALUE(Courses[CourseCode]), MAX(IntegratedRecommendation[RankableScore]), BLANK())'


def flatten(candidates, cases, public):
    reports = {c.course_code: integrated_recommendation(c, "synthetic" if public else "actual") for c in cases}
    rows = []
    for c in candidates:
        code, identifier = c["CourseCode"], c["CandidateKey"].split("|", 1)[1]
        bundle = reports.get(code)
        row = next((r for r in bundle["candidates"] if r["candidate_id"] == identifier), None) if bundle else None
        values = row["components"] if row else {"history": float(c["TotalScore"]), "research": None, "questionnaire": None}
        parts = row["weighted_contributions"] if row else {"history": round(values["history"]*.6,2), "research": None, "questionnaire": None}
        score = row["integrated_score"] if row else None
        rank = row["integrated_rank"] if row else None
        rows.append({"CandidateKey": c["CandidateKey"], "CourseCode": code, "Teacher": c["Teacher"],
            "HistoryScore": values["history"], "ResearchScore": values["research"], "SurveyScore": values["questionnaire"],
            "HistoryContribution": parts["history"], "ResearchContribution": parts["research"], "SurveyContribution": parts["questionnaire"],
            "IntegratedScore": score, "RankableScore": row["rankable_score"] if row else None, "IntegratedRank": rank,
            "ScoreText": f"{score:.2f}" if score is not None else "未完成",
            "RankText": f"{rank:02d}" if rank is not None else "未列洽詢",
            "Status": row["status_label"] if row else "缺少同版本候選與問卷，尚未整合",
            "Missing": "、".join(row["missing"]) if row and row["missing"] else row["qualification"] if row else "無獲授權問卷與完整候選池",
            "Weights": "授課60%／研究20%／問卷20%（展示設定，未校準）"})
    return rows, reports


def add_measure(semantic):
    bim = semantic / "model.bim"
    if bim.is_file():
        m=json.loads(bim.read_text(encoding="utf-8-sig"));t=next(t for t in m["model"]["tables"] if t["name"]=="Candidates")
        t["measures"]=[x for x in t.get("measures",[]) if x["name"]!="SelectedCourseIntegratedScore"]
        t["measures"].append({"name":"SelectedCourseIntegratedScore","expression":MEASURE,"formatString":"0.00"});save(bim,m)
    else:
        p=semantic/"definition/tables/Candidates.tmdl";s=p.read_text(encoding="utf-8-sig")
        s=re.sub(r"(?ms)^\tmeasure SelectedCourseIntegratedScore =.*?(?=^\t(?:measure|column|partition)\b|\Z)","",s)
        s=s.replace("table Candidates", "table Candidates\n\n\tmeasure SelectedCourseIntegratedScore = "+MEASURE+"\n\t\tformatString: 0.00",1)
        p.write_text(s,encoding="utf-8")


def set_title(v, text):
    v["visual"].setdefault("visualContainerObjects",{}).setdefault("title",[{"properties":{}}])[0]["properties"].update(
        show=lit("true"),text=lit("'"+text+"'"),fontColor={"solid":{"color":lit("'#243746'")}})


def table_visual(template, name, columns, title, rect=None):
    v=copy.deepcopy(template);v["name"]=name
    if rect: v["position"].update(dict(zip(("x","y","width","height"),rect)))
    v["visual"]["query"]={"queryState":{"Values":{"projections":[{"field":field(NAME,c),"queryRef":NAME+"."+c,"displayName":label} for c,label in columns]}},
        "sortDefinition":{"sort":[{"field":field(NAME,"RankText"),"direction":"Ascending"}]}}
    set_title(v,title);return v


def install(destination, public, *, candidates, cases):
    destination=Path(destination);prefix="EMI_Public" if public else "EMI"
    rows,reports=flatten(candidates,cases,public)
    install_model(destination/f"{prefix}.SemanticModel",{NAME:rows},TYPES)
    add_measure(destination/f"{prefix}.SemanticModel")
    save(destination/f"data/{NAME}.json",rows)
    save(destination/"integrated_scores.json",{"synthetic":public,"weights":IntegrationWeights().model_dump(),"courses":reports})
    report=destination/f"{prefix}.Report";page=report/"definition/pages/CandidateDetail"
    p=page/"visuals/TeacherScores/visual.json";v=json.loads(p.read_text(encoding="utf-8-sig"))
    measure=field("Candidates","SelectedCourseIntegratedScore",True)
    v["visual"]["query"]["queryState"]["Y"]["projections"]=[{"field":measure,"queryRef":"Candidates.SelectedCourseIntegratedScore","displayName":"整合洽詢分數"}]
    v["visual"]["query"]["sortDefinition"]={"sort":[{"field":measure,"direction":"Descending"}]}
    set_title(v,"整合洽詢分數（高→低）｜授課60%＋研究20%＋問卷20%；缺資料留白")
    save(p,v)
    template=json.loads((page/"visuals/SurveyScores/visual.json").read_text(encoding="utf-8-sig"))
    cols=[("RankText","洽詢名次"),("Teacher","教師"),("ScoreText","整合分數"),
          ("HistoryContribution","授課貢獻60%"),("ResearchContribution","研究貢獻20%"),("SurveyContribution","問卷貢獻20%"),
          ("Status","狀態"),("Missing","資料缺口／人工核對")]
    save(page/"visuals/IntegratedBreakdown/visual.json",table_visual(template,"IntegratedBreakdown",cols,"整合計分明細｜缺答不補零；未同意聯繫不列洽詢",[350,280,880,155]))
    p=page/"visuals/ScenarioEvidence/visual.json";v=json.loads(p.read_text(encoding="utf-8-sig"));v["position"].update(x=350,y=1090,width=880,height=150)
    set_title(v,"原五構面歷史分數比較（未包含研究與問卷）");save(p,v)
    for name,text in [("ScenarioNote","整合順位：授課60%＋研究20%＋問卷20%。權重為未校準的展示設定；缺資料不補零。"),
                      ("SurveyNote","虛構問卷：三構面平均後占20%；支援需求不扣分。既有回測尚未驗證本整合模型。" if public else "真人問卷尚未知，整合排名留白；不套用合成回答。")]:
        p=page/f"visuals/{name}/visual.json";v=json.loads(p.read_text(encoding="utf-8-sig"))
        v["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["value"]=text;save(p,v)
    p=page/"page.json";v=json.loads(p.read_text(encoding="utf-8-sig"));v["height"]=1280
    interactions=[i for i in v.get("visualInteractions",[]) if "IntegratedBreakdown" not in (i["source"],i["target"])]
    interactions.append({"source":"TeacherScores","target":"IntegratedBreakdown","type":"DataFilter"})
    for other in [x.parent.name for x in (page/"visuals").glob("*/visual.json")]:
        if other!="IntegratedBreakdown":interactions.append({"source":"IntegratedBreakdown","target":other,"type":"NoFilter"})
    interactions += [{"source":name,"target":"IntegratedBreakdown","type":"NoFilter"} for name in ("ResearchProfiles","ResearchTrialRanks","ResearchTrialStatus","ResearchWeightSelector")]
    v["visualInteractions"]=[dict(zip(("source","target","type"),key)) for key in sorted({(i["source"],i["target"],i["type"]) for i in interactions})];save(p,v)
    first=report/"definition/pages/CourseSelection/visuals";name="Ranking" if public else "RankDetail"
    p=first/f"{name}/visual.json";template=json.loads(p.read_text(encoding="utf-8-sig"))
    save(p,table_visual(template,name,[("RankText","洽詢名次"),("Teacher","教師"),("ScoreText","整合分數"),
        ("HistoryScore","授課原分"),("ResearchScore","研究契合"),("SurveyScore","問卷平均"),("Status","狀態"),("Missing","缺口／待核對")],
        "三構面整合排序｜授課60%＋研究20%＋問卷20%（未校準展示）"))
    return rows
