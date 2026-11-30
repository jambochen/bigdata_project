"""Build full candidate pools from invented offerings only; no database access."""
import json
from pathlib import Path

from build_public_demo import build_cases, fictional_offerings


def build(destination=None):
    destination = destination or Path(__file__).resolve().parents[1] / "public_demo/agent_cases"
    destination.mkdir(parents=True, exist_ok=True)
    rows = fictional_offerings()
    # Extend only the Agent example so top-three acceptability is nontrivial.
    # G is newly invented, not a disguised real instructor. PBIX stays unchanged.
    for index, (term, language) in enumerate([("1131", "國語"), ("1151", "英語")], 1):
        rows.append({**rows[0], "offering_id": f"PUBLIC-AGENT-G{index}",
                     "term_code": term, "instructor_name": "示例教師 G",
                     "teaching_language_raw": language, "formal_emi_status": "unknown"})
    cases = build_cases(rows, include_all=True)
    for case in cases:
        (destination / f"{case['course_code']}.json").write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cases


if __name__ == "__main__":
    for case in build():
        print(f"{case['course_code']}: {len(case['candidates'])} synthetic candidates (full pool)")
