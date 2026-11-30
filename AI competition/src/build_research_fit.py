"""Build course -> teacher research evidence; no reverse-course recommendation."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.models import CourseCase
from backend.research_fit import DEPARTMENT, build_report, compare
from backend.smaa import SMAAOptions


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".tmp").write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".tmp").replace(path)


def fictional_research_inputs():
    texts = {
        "DEMO101": ("資料結構基礎", "Arrays, linked lists, binary trees, graphs and sorting algorithms. 資料結構與演算法分析。"),
        "DEMO201": ("系統架構概論", "Computer architecture, instruction sets, cache, virtual memory and operating systems. 計算機組織與作業系統。"),
        "DEMO301": ("網路通訊基礎", "Computer networks, TCP/IP protocols, routing and network security. 計算機網路與資訊安全。"),
        "DEMO401": ("量子運算入門", "Quantum computing, qubits and quantum algorithms. 量子運算與量子演算法。"),
    }
    specialties = {
        "A": ["Data structures", "Algorithms", "Programming languages"],
        "B": ["Software engineering", "Distributed systems", "Cloud computing"],
        "C": ["Computer architecture", "Operating systems", "Virtual machines"],
        "D": ["Computer networks", "Network security", "Embedded systems"],
        "E": ["Wireless networks", "Internet of Things", "Routing"],
        "F": ["Quantum computing", "Quantum algorithms"],
        "G": ["Data structures", "Algorithms"],
    }
    from backend.research_fit import topics
    snapshot = {"synthetic": True, "collected_at": None, "profiles": [
        {"profile_id": "FICTIONAL-" + key, "candidate_id": "PUBLIC-T" + key,
         "research_raw": tags, "research_topics": topics(" ".join(tags)),
         "department": DEPARTMENT, "source_url": None}
        for key, tags in specialties.items()]}
    return texts, snapshot


def build_demo(destination=None):
    destination = destination or ROOT / "public_demo/research_fit"
    texts, snapshot = fictional_research_inputs()
    for path in sorted((ROOT / "public_demo/agent_cases").glob("*.json")):
        case = CourseCase.model_validate_json(path.read_text(encoding="utf-8"))
        name, objectives = texts[case.course_code]
        course = {"course_code": case.course_code, "course_name": name, "objectives": objectives,
                  "department": DEPARTMENT, "source_reference": "Hand-authored fictional curriculum", "source_kind": "synthetic"}
        report = build_report(case, course, snapshot)
        save(destination / "cases" / path.name, report)
    print("Built four fictional course-to-teacher research-fit reports; official data not read.")


def build_actual(offerings, code, profile_path, review_path=None):
    from build_demo_case import build, TERMS
    with contextlib.redirect_stdout(io.StringIO()):
        case = CourseCase.model_validate(build(offerings, code, show_names=True, full_pool=True))
    fields = ["學年學期", "課程流水號", "課程代碼", "課程名稱", "課程目標", "開課系所名稱", "開課狀態", "授課教師人數"]
    raw = pd.read_csv(offerings, usecols=fields, dtype=str, keep_default_na=False)
    raw = raw.apply(lambda c: c.str.strip())
    rows = raw.loc[raw["課程代碼"].eq(code) & raw["開課系所名稱"].eq(DEPARTMENT) &
                   raw["開課狀態"].eq("正常") & raw["授課教師人數"].eq("1") &
                   raw["學年學期"].isin(TERMS)].sort_values(["學年學期", "課程流水號"])
    if rows.empty:
        raise ValueError("查無符合條件的課程內容。")
    # Most recent offering with an objective; name-only fallback is explicit.
    with_objective = rows.loc[rows["課程目標"].ne("")]
    row = (with_objective if not with_objective.empty else rows).iloc[-1]
    course = {"course_code": code, "course_name": row["課程名稱"], "objectives": row["課程目標"],
              "department": DEPARTMENT, "term": row["學年學期"], "offering_id": row["學年學期"] + "-" + row["課程流水號"],
              "source_reference": offerings.name, "source_field": "課程目標", "source_kind": "authorized_local_csv"}
    snapshot = json.loads(profile_path.read_text(encoding="utf-8"))
    reviews = json.loads(review_path.read_text(encoding="utf-8")) if review_path else None
    display_names = {c.id: f"候選教師 {i}" for i, c in enumerate(case.candidates, 1)}
    report = build_report(case, course, snapshot, reviews=reviews, display_names=display_names)
    # Persist only aliases in generated candidate and evaluation files.
    for candidate in case.candidates:
        candidate.name = display_names[candidate.id]
    save(ROOT / f"outputs/research_fit/cases/{code}.json", report)
    save(ROOT / f"outputs/research_fit/comparisons/{code}.json", compare(case, report, SMAAOptions()))
    # A separate study snapshot, not an overwrite of existing Agent rankings.
    save(ROOT / f"outputs/research_fit/candidate_cases/{code}.json", case.model_dump())
    print(json.dumps({"course_code": code, "candidate_count": len(case.candidates),
        "matched_profiles": sum(r["profile_id"] is not None for r in report["candidates"]),
        "known_fit": sum(r["similarity"] is not None for r in report["candidates"]),
        "manual_review_pending": sum(r["identity_status"] == "exact_name_department_pending_review" for r in report["candidates"]),
        "course_content_quality": report["course_content"]["text_quality"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--offerings", type=Path)
    parser.add_argument("--course-code", default="CE2005")
    parser.add_argument("--profiles", type=Path, default=ROOT / "outputs/research_profiles/profiles.json")
    parser.add_argument("--reviews", type=Path, help="Local authorized name -> profile_id + reviewed_at map; never committed")
    options = parser.parse_args()
    if options.demo:
        build_demo()
    elif options.offerings and options.course_code.isalnum():
        build_actual(options.offerings, options.course_code, options.profiles, options.reviews)
    else:
        parser.error("Use --demo, or --offerings <CSV> --course-code <code>.")
