"""Two bounded, rule-based assistance scenarios. No free-text LLM interface."""
from backend.questionnaire import load_scores


def evidence_analysis(case, candidate_ids=None, include_smaa=False, options=None):
    selected = set(candidate_ids or [])
    pool = sorted(case.candidates, key=lambda c: (-sum(c.scores.values()), c.id))
    if selected - {c.id for c in pool}:
        raise ValueError("候選代碼不屬於選定課程。")
    analysis = None
    if include_smaa:
        from backend.smaa import analyze, SMAAOptions
        analysis = analyze(case, options or SMAAOptions())
    rows = []
    for rank, c in enumerate(pool, 1):
        if selected and c.id not in selected:
            continue
        other = next((x for x in pool if x.id != c.id and (len(selected) < 2 or x.id in selected)), None)
        differences = {k: round(c.scores[k] - other.scores[k], 2) for k in c.scores} if other else {}
        largest = max(differences, key=lambda k: abs(differences[k])) if differences else None
        same = [e for e in c.evidence if e.course_code == case.course_code]
        english = [e for e in c.evidence if e.language == "英語"]
        latest = max((e.term for e in english), default=None)
        relevant = sorted(c.evidence, key=lambda e: (e.course_code != case.course_code,
                          -int(e.term) if e.term.isdigit() else 0, e.id))[:5]
        other_evidence = sorted(other.evidence, key=lambda e: (e.course_code != case.course_code, e.id))[:5] if other else []
        comparison = (f"相較 {other.name}，總分差 {sum(c.scores.values())-sum(other.scores.values()):+.2f}；"
                      f"差距最大分項為「{largest}」{differences[largest]:+.2f}。") if other else "僅一位歷史證據候選，無可比較對象。"
        rows.append({"candidate_id": c.id, "name": c.name, "rank": rank,
            "score": round(sum(c.scores.values()), 2), "scores": c.scores,
            "compare_with": other.name if other else None, "component_differences": differences,
            "comparison": comparison, "same_course_count": len(same), "latest_english_term": latest,
            "summary": f"同課 {len(same)} 筆；最近英語授課學期：{latest or '未見紀錄'}。{comparison}",
            "evidence": [e.model_dump() for e in relevant], "evidence_ids": [e.id for e in relevant],
            "compared_candidate_id": other.id if other else None,
            "comparison_evidence_ids": [e.id for e in relevant + other_evidence],
            "missing": ["正式人事身分與當期聘任資格", "當期授課負荷、時段與教師確認意願"],
            "interpretation": "分項差距是計分結果；所列授課紀錄為查證摘錄，重算完整分數須使用完整候選快照。"})
    return {"scenario": "evidence", "mode": "rules", "course_code": case.course_code, "version": case.version,
            "candidates": rows, "smaa": analysis,
            "tools": ["compare_evidence", "list_missing_data"] + (["analyze_smaa"] if include_smaa else [])}


def questionnaire_analysis(case, source="synthetic"):
    scores = load_scores(source)
    rows = []
    for c in case.candidates:
        score = scores.get(c.id)
        rows.append({"candidate_id": c.id, "name": c.name, "survey": score,
                     "status": score["status"] if score else "尚無獲授權且可對應的問卷",
                     "history_score": round(sum(c.scores.values()), 2)})
    return {"scenario": "questionnaire", "mode": "rules", "course_code": case.course_code,
            "version": case.version, "source": source, "candidates": rows,
            "tools": ["validate_questionnaire", "score_three_dimensions", "list_support_requests"],
            "limitations": ["本次所有問卷題項與回答均為自行虛構，尚未發放或驗證。",
                            "缺答不補零；未同意分析不計分；未知聯繫許可不推定為同意。",
                            "保留原五構面歷史分數；三來源整合洽詢排序另行顯示，非適任分數。"]}
