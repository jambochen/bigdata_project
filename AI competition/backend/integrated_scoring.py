"""Three-source, explicitly experimental shortlisting; no imputation or LLM."""
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator
from backend.questionnaire import load_scores
from backend.research_fit import candidate_fingerprint

ROOT = Path(__file__).resolve().parents[1]
VERSION = "integrated-evidence-research-survey-v1"


class IntegrationWeights(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    history: float = Field(default=.6, gt=0, le=1)
    research: float = Field(default=.2, gt=0, le=1)
    questionnaire: float = Field(default=.2, gt=0, le=1)

    @model_validator(mode="after")
    def sum_to_one(self):
        if not math.isclose(self.history + self.research + self.questionnaire, 1, abs_tol=1e-9):
            raise ValueError("三構面權重合計必須為 1，不會自動重分配。")
        return self


def rounded(value):
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def valid_score(value, maximum=100):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and 0 <= value <= maximum)


def load_report(case, source):
    folder = ROOT / ("public_demo/research_fit/cases" if source == "synthetic" else "outputs/research_fit/cases")
    path = folder / (case.course_code + ".json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def integrated_recommendation(case, source="synthetic", *, report=None, surveys=None, weights=None):
    if source not in ("synthetic", "actual"):
        raise ValueError("未知資料來源。")
    weights = weights or IntegrationWeights()
    if not isinstance(weights, IntegrationWeights):
        weights = IntegrationWeights.model_validate(weights)
    report = report if report is not None else load_report(case, source)
    surveys = surveys if surveys is not None else load_scores(source)
    expected = {c.id for c in case.candidates}
    if len(expected) != len(case.candidates):
        raise ValueError("候選識別碼不得重複。")
    fit_rows = report.get("candidates", []) if report else []
    report_valid = bool(report and report.get("course_code") == case.course_code
        and report.get("version") == case.version
        and report.get("candidate_fingerprint") == candidate_fingerprint(case)
        and len(fit_rows) == len(expected)
        and {r.get("candidate_id") for r in fit_rows} == expected
        and report.get("source_kind") == ("synthetic" if source == "synthetic" else "official_public_page_with_private_linkage"))
    fit = {r["candidate_id"]: r for r in fit_rows} if report_valid else {}
    result = []
    for c in case.candidates:
        missing = []
        history = sum(c.scores.values()) if c.scores and all(valid_score(v) for v in c.scores.values()) else None
        if not valid_score(history):
            history = None; missing.append("授課證據分數無效")
        r = fit.get(c.id)
        research = rounded(r["similarity"] * 100) if r and valid_score(r.get("similarity"), 1) else None
        if research is None:
            missing.append("缺少相同候選版本的研究專長分數")
        elif r.get("identity_status") not in ("synthetic", "manually_reviewed_profile_link"):
            missing.append("研究頁與教師身分尚待人工核對")
        s = surveys.get(c.id)
        # Caller-provided dictionaries cannot bypass source isolation.
        source_valid = bool(s and s.get("teacher_id") == c.id
            and s.get("synthetic") is (source == "synthetic")
            and (source != "synthetic" or c.id.startswith("PUBLIC-T")))
        if not source_valid:
            s = None
        values = []
        if not s or s.get("consent") is not True:
            missing.append("無已同意分析且可對應的問卷")
        else:
            for key in ("acceptance", "willingness", "confidence"):
                d = s.get("dimensions", {}).get(key, {})
                if d.get("answered") != 3 or d.get("required") != 3 or not valid_score(d.get("score")):
                    missing.append("問卷構面缺答：" + key)
                else:
                    values.append(d["score"])
        questionnaire = rounded(sum(values) / 3) if len(values) == 3 else None
        if not case.candidate_pool_complete:
            missing.append("尚無完整候選池")
        contact = s.get("contact_permission") if s and s.get("consent") is True else None
        components = {"history": rounded(history) if history is not None else None,
                      "research": research, "questionnaire": questionnaire}
        contributions = {k: rounded(v * getattr(weights, k)) if v is not None else None
                         for k, v in components.items()}
        score = rounded(sum(contributions.values())) if not missing else None
        status = "missing_data" if missing else "do_not_contact" if contact is False else "contact_pending" if contact is not True else "ready"
        label = {"missing_data": "資料不足，尚未整合", "do_not_contact": "不同意聯繫，不列洽詢",
                 "contact_pending": "聯繫許可待確認，未列洽詢", "ready": "整合完成，可供洽詢比較"}[status]
        result.append({"candidate_id": c.id, "name": c.name, "components": components,
            "weighted_contributions": contributions, "integrated_score": score,
            "integrated_rank": None, "rankable_score": score if status == "ready" else None,
            "status": status, "status_label": label, "missing": missing,
            "contact_permission": contact, "survey_response_id": s.get("response_id") if s else None,
            "history_evidence_ids": [e.id for e in c.evidence],
            "research_profile_id": r.get("profile_id") if r else None,
            "research_source_url": r.get("source_url") if r else None,
            "qualification": "正式資格、當期負荷與時段仍待人工核對"})
    ready = sorted((r for r in result if r["status"] == "ready"), key=lambda r: (-r["integrated_score"], r["candidate_id"]))
    for row in ready:
        row["integrated_rank"] = 1 + sum(other["integrated_score"] > row["integrated_score"] for other in ready)
    result.sort(key=lambda r: (r["integrated_rank"] is None, r["integrated_rank"] or 0, r["candidate_id"]))
    return {"course_code": case.course_code, "case_version": case.version, "scoring_version": VERSION,
        "source": source, "weights": weights.model_dump(), "weights_validated": False,
        "questionnaire_rule": "三構面完整才等權平均；每構面三題，支援需求不扣分。",
        "candidate_count": len(result), "rankable_count": len(ready), "candidates": result,
        "shortlist": [r["candidate_id"] for r in ready if r["integrated_rank"] <= 3],
        "limitations": ["60/20/20 為展示預設，尚未經專家校準或以真實問卷驗證。",
            "整合分數是洽詢比較指標，非教學品質、正式資格或適任機率。",
            "現有滾動回測僅驗證歷史授課模型，不是此三來源整合評分的效果驗證。",
            "未同意分析或缺資料不補零；未取得聯繫許可不列洽詢名次。",
            "研究專長與歷史相關課程可能重複計分，仍需專家檢查。"]}
