"""Keep the detail page filtered by page one, with a read-only course card."""
from copy import deepcopy
import json
from pathlib import Path

MEASURE_NAME = "SelectedCourseDisplay"
MEASURE_EXPRESSION = 'SELECTEDVALUE(Courses[CourseCode], "請返回第一頁選課")'
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json"


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def color(value):
    return {"solid": {"color": literal("'" + value + "'")}}


def add_course_measure(model):
    courses = next(t for t in model["model"]["tables"] if t["name"] == "Courses")
    measures = {m["name"]: m for m in courses.get("measures", [])}
    measures[MEASURE_NAME] = {"name": MEASURE_NAME, "expression": MEASURE_EXPRESSION}
    courses["measures"] = list(measures.values())


def make_course_card(position):
    position = deepcopy(position)
    position.update(z=5, tabOrder=0)
    return {
        "$schema": SCHEMA, "name": "SelectedCourseCard", "position": position,
        "visual": {
            "visualType": "cardVisual",
            "query": {"queryState": {"Data": {"projections": [{
                "field": {"Measure": {"Expression": {"SourceRef": {"Entity": "Courses"}},
                                      "Property": MEASURE_NAME}},
                "queryRef": "Courses." + MEASURE_NAME,
                "nativeQueryRef": MEASURE_NAME,
                "displayName": "第一頁選定課程",
            }]}}},
            "objects": {
                "value": [{"properties": {"fontSize": literal("28D"), "fontColor": color("#243746")}, "selector": {"id": "default"}}],
                "label": [{"properties": {"show": literal("false")}, "selector": {"id": "default"}}],
                "layout": [{"properties": {"paddingUniform": literal("8D")}, "selector": {"id": "default"}}],
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": literal("true"),
                    "text": literal("'目前課程｜第一頁選定'"), "fontSize": literal("12D"),
                    "fontColor": color("#243746"), "titleWrap": literal("true")}}],
                "subTitle": [{"properties": {"show": literal("true"),
                    "text": literal("'更換課程請返回第一頁'"), "fontSize": literal("10D"),
                    "fontColor": color("#52626D")}}],
                "background": [{"properties": {"color": color("#FFFFFF"), "transparency": literal("100D")}}],
            },
        },
    }


def set_read_only_course(report, slicer_name):
    """Preserve the actual synced slicer/filter; only remove its visible controls."""
    page = Path(report) / "definition/pages/CandidateDetail"
    slicer_path = page / f"visuals/{slicer_name}/visual.json"
    slicer = json.loads(slicer_path.read_text(encoding="utf-8-sig"))
    if slicer["visual"]["visualType"] != "slicer" or not slicer["visual"].get("syncGroup"):
        raise ValueError("Detail page must keep a synchronized course slicer")
    slicer["isHidden"] = True
    slicer_path.write_text(json.dumps(slicer, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    card_path = page / "visuals/SelectedCourseCard/visual.json"
    card_path.parent.mkdir(parents=True, exist_ok=True)
    card_path.write_text(json.dumps(make_course_card(slicer["position"]), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    config_path = page / "page.json"
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    interactions = [r for r in config.get("visualInteractions", [])
                    if not (r["source"] == "TeacherScores" and r["target"] == "SelectedCourseCard")]
    interactions.append({"source": "TeacherScores", "target": "SelectedCourseCard", "type": "NoFilter"})
    # A display card never changes the course, candidate selection or evidence.
    targets = [p.parent.name for p in (page / "visuals").glob("*/visual.json") if p.parent.name != "SelectedCourseCard"]
    interactions = [r for r in interactions if r["source"] != "SelectedCourseCard"]
    interactions.extend({"source": "SelectedCourseCard", "target": name, "type": "NoFilter"} for name in targets)
    config["visualInteractions"] = interactions
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
