"""Hand-author a fictional survey and seven responses. Never reads school files."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.questionnaire import QUESTIONS, SUPPORTS, score_response


def build(destination=None):
    destination = destination or ROOT / "public_demo/questionnaire"
    destination.mkdir(parents=True, exist_ok=True)
    plans = {
        "A": ([5, 4, 5, 4, 5, 4, 4, 4, 3], ["ta", "materials"], True, "希望有助教協助討論，教材可提供編修支援。"),
        "C": ([4, 4, 4, 3, 4, 3, 5, 4, 4], ["workload"], True, "需先協調備課時間，再討論開課。"),
        "D": ([4, 3, 4, 2, 3, 2, 3, 3, 4], ["ta", "training", "workload"], False, "目前不希望收到授課洽詢，願意先參與培訓。"),
        "E": ([5, 5, 4, 5, 5, 4, 3, 3, 3], ["student_support", "materials"], True, "希望教材與學生語言支援能先到位。"),
        "F": ([3, 4, 3, 3, 3, 4, 4, 4, 5], [], None, "尚未決定是否接受聯繫。"),
        "G": ([4, 4, 5, 4, 3, None, 4, 3, 4], ["ta", "workload"], None, "若有助教並保留備課時間，可再討論。"),
    }
    rows = []
    for key in "ABCDEFG":
        row = {"teacher_id": "PUBLIC-T" + key, "response_id": "FICTIONAL-SURVEY-" + key,
               "synthetic": True, "survey_version": "fictional-emi-survey-v1", "reference_period": "未來一學年（展示情境）",
               "consent": key != "B", "answers": {}, "supports": [], "contact_permission": None, "comment": ""}
        if key in plans:
            answers, supports, contact, note = plans[key]
            row.update(answers={f"Q{i}": v for i, v in enumerate(answers, 1) if v is not None},
                       supports=supports, contact_permission=contact, comment=note)
        rows.append(row)
    (destination / "responses.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scored = [score_response(row) for row in rows]
    (destination / "scores.json").write_text(json.dumps(scored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    schema = {"version": "fictional-emi-survey-v1", "synthetic": True,
              "scale": {"1": "非常不同意", "2": "不同意", "3": "普通", "4": "同意", "5": "非常同意"},
              "questions": [{"id": q, "text": t, "dimension": d} for q, t, d in QUESTIONS], "support_choices": SUPPORTS}
    (destination / "instrument.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return scored


if __name__ == "__main__":
    print(f"Created {len(build())} completely fictional teacher survey records; no real data read.")
