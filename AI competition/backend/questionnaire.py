"""Transparent scoring of a fictional EMI teacher questionnaire; no model calls."""
import math
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
DIMENSIONS = {
    "acceptance": ("EMI 接受程度", ("Q1", "Q2", "Q3")),
    "willingness": ("承接意願", ("Q4", "Q5", "Q6")),
    "confidence": ("自評準備程度", ("Q7", "Q8", "Q9")),
}
QUESTIONS = [
    ("Q1", "我認同在合適的專業課程採用英語授課。", "acceptance"),
    ("Q2", "在教學目標不變的前提下，我願意考慮增加英語授課。", "acceptance"),
    ("Q3", "我願意參與系所對 EMI 課程規劃的討論。", "acceptance"),
    ("Q4", "未來一學年，我願意就自己熟悉的課程洽談 EMI 授課安排。", "willingness"),
    ("Q5", "若有適當支援，我願意承接一門 EMI 課程。", "willingness"),
    ("Q6", "若系所提出邀請，我有意願進一步討論 EMI 授課條件。", "willingness"),
    ("Q7", "我自認能以英語清楚說明自己熟悉的專業概念。", "confidence"),
    ("Q8", "我自認能以英語引導課堂討論及回應提問。", "confidence"),
    ("Q9", "我自認能準備合適的英語教材與評量說明。", "confidence"),
]
SUPPORTS = {"ta": "雙語／EMI 助教", "materials": "教材與語言編修", "training": "教學培訓與觀課",
            "workload": "備課時間或授課負荷協調", "student_support": "學生語言與學習支援"}


def score_response(response):
    """Each three-item dimension requires all three valid answers; never impute."""
    consent = response.get("consent") is True
    answers = response.get("answers", {}) if consent else {}
    invalid = {k for k, v in answers.items() if k not in {q[0] for q in QUESTIONS}
               or isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) or v not in (1, 2, 3, 4, 5)}
    if invalid:
        raise ValueError("問卷答案須為已定義題目的整數 1–5，缺答應省略，不得補零。")
    values = {}
    for key, (label, items) in DIMENSIONS.items():
        observed = [answers[q] for q in items if q in answers]
        values[key] = {"label": label, "answered": len(observed), "required": len(items),
                       "score": round((sum(observed) / len(items) - 1) * 25, 2) if len(observed) == len(items) else None}
    supports = response.get("supports", []) if consent else []
    if len(set(supports)) != len(supports) or any(s not in SUPPORTS for s in supports):
        raise ValueError("支援項目必須使用定義代碼且不得重複。")
    note = response.get("comment", "") if consent else ""
    # These are explicit mentions only, not sentiment, willingness or competency labels.
    tags = [SUPPORTS[s] for s, terms in {
        "ta": ("助教",), "materials": ("教材", "編修"), "training": ("培訓", "觀課"),
        "workload": ("備課", "負荷", "時間"), "student_support": ("學生",)}.items()
        if any(t in note for t in terms)]
    return {"teacher_id": response["teacher_id"], "response_id": response.get("response_id"),
            "synthetic": response.get("synthetic") is True, "consent": consent,
            "contact_permission": response.get("contact_permission") if consent else None,
            "dimensions": values, "answered": len(answers), "total_items": 9,
            "supports": [SUPPORTS[s] for s in supports], "support_count": len(supports) if consent else None,
            "comment": note, "mentioned_topics": tags,
            "comment_review_required": bool(note),
            "status": "未同意分析" if not consent else "完整填答" if len(answers) == 9 else "部分填答",
            "limitations": ["自編展示問卷，尚未驗證信效度。", "分數是自陳量尺，非英語能力或教學成效。",
                            "勾選支援需求不扣分；文字提及不等於正負面態度。", "三構面可作整合評分的問卷分項；不修改原歷史證據分數。"]}


def load_scores(source="synthetic"):
    # Never attach invented answers to actual school teachers.
    if source != "synthetic":
        return {}
    path = ROOT / "public_demo/questionnaire/responses.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    ids = [r["teacher_id"] for r in rows]
    if len(set(ids)) != len(ids) or any(not r.get("synthetic") or not r["teacher_id"].startswith("PUBLIC-T") for r in rows):
        raise ValueError("公開問卷須為不重複的完全虛構教師資料。")
    return {r["teacher_id"]: score_response(r) for r in rows}
