"""SMAA-2 rank acceptability for fixed, benefit-oriented historical scores.

Weights, not teaching outcomes, are random. Equal scores share occupied ranks
fractionally; candidate IDs cannot improve a tied candidate's acceptability.
"""
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

CRITERIA = {"同課經驗": 30.0, "正式 EMI": 30.0, "英語授課": 15.0,
            "相關課程": 15.0, "新近性": 10.0}
CENTERS = {
    "baseline": [0.30, 0.30, 0.15, 0.15, 0.10],
    "emi_priority": [0.20, 0.45, 0.15, 0.10, 0.10],
}
Preset = Literal["baseline", "uniform", "emi_priority"]


class SMAAOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    samples: int = Field(default=5000, ge=1000, le=20000, strict=True)
    seed: int = Field(default=42, ge=0, le=2**32 - 1, strict=True)
    preset: Preset = "baseline"
    concentration: float = Field(default=50.0, ge=1, le=1000)


def analyze(case, options: SMAAOptions, *, research_scores=None, research_weight=0.0) -> dict:
    if not np.isfinite(research_weight) or not 0 <= research_weight <= 0.25:
        raise ValueError("研究專長試驗權重須介於 0 與 0.25。")
    if not case.candidate_pool_complete:
        raise ValueError("此快照未確認為完整候選池，請以 --full-pool 重建；不能只重排原前三名。")
    candidates = sorted(case.candidates, key=lambda c: c.id)
    n = len(candidates)
    if not 1 <= n <= 200 or len({c.id for c in candidates}) != n:
        raise ValueError("候選池必須含 1–200 位、且候選代碼不可重複。")
    maxima = np.array(list(CRITERIA.values()))
    for candidate in candidates:
        if set(candidate.scores) != set(CRITERIA) or not candidate.evidence:
            raise ValueError("缺少五構面分數或授課證據；未知分數不可自動補零。")
    points = np.array([[c.scores[k] for k in CRITERIA] for c in candidates], dtype=float)
    if not np.isfinite(points).all() or (points < 0).any() or (points > maxima + 1e-8).any():
        raise ValueError("分項分數須為有限值，且落在各構面合法範圍。")
    values = points / maxima  # Remove original maxima before applying new weights.
    rng = np.random.default_rng(options.seed)
    alpha = (np.ones(5) if options.preset == "uniform" else
             np.array(CENTERS[options.preset]) * options.concentration)
    weights = rng.dirichlet(alpha, options.samples)
    simulations = weights @ values.T
    baseline = values @ np.array(CENTERS["baseline"]) * 100
    # Paired draws: original five weights retain their proportions; research is
    # assigned an explicitly fixed experimental weight. No extra random draws.
    if research_weight:
        if research_scores is None or set(research_scores) != {c.id for c in candidates}:
            raise ValueError("研究專長缺漏時不得補零或刪除候選；本次停用 B 版排名。")
        research = np.array([research_scores[c.id] for c in candidates], dtype=float)
        if not np.isfinite(research).all() or ((research < 0) | (research > 1)).any():
            raise ValueError("研究契合度須為已知的 0–1 值。")
        simulations = (1 - research_weight) * simulations + research_weight * research
        baseline = (1 - research_weight) * baseline + 100 * research_weight * research
        values = np.column_stack([values, research])
    # Pairwise accumulation uses O(samples*n) memory instead of O(samples*n*n).
    greater = np.zeros((options.samples, n), dtype=np.int32)
    equals = np.zeros_like(greater)
    for j in range(n):
        delta = simulations[:, j:j+1] - simulations
        greater += delta > 1e-10
        equals += np.abs(delta) <= 1e-10
    rows = []
    baseline_order = sorted(range(n), key=lambda i: (-baseline[i], candidates[i].id))
    baseline_ranks = {i: rank for rank, i in enumerate(baseline_order, 1)}
    for i, candidate in enumerate(candidates):
        mass = np.array([np.mean(((greater[:, i] <= rank) &
                                 (rank < greater[:, i] + equals[:, i])) / equals[:, i])
                         for rank in range(n)])
        # Fractional occupancy also gives a Monte Carlo standard error for top-k.
        occupancy = np.clip(min(3, n) - greater[:, i], 0, equals[:, i]) / equals[:, i]
        dominant = [candidates[j].id for j in range(n) if
                    np.all(values[j] >= values[i] - 1e-10) and
                    np.any(values[j] > values[i] + 1e-10)]
        rows.append({
            "candidate_id": candidate.id, "name": candidate.name,
            "baseline_rank": baseline_ranks[i], "baseline_score": round(float(baseline[i]), 2),
            "first_rank_acceptability": float(mass[0]),
            "top3_acceptability": float(occupancy.mean()),
            "top3_monte_carlo_se": float(occupancy.std(ddof=1) / np.sqrt(options.samples)),
            "expected_rank": float(mass @ np.arange(1, n + 1)),
            "rank_acceptability": mass.tolist(), "pareto_dominated_by": dominant,
        })
    rows.sort(key=lambda row: row["baseline_rank"])
    return {
        "course_code": case.course_code, "version": case.version,
        "method": "SMAA-2; fixed historical criteria, sampled weights",
        "candidate_pool_complete": True, "candidate_count": n,
        "research_weight": research_weight,
        "options": options.model_dump(), "criteria_maxima": {**CRITERIA, **({"研究契合度": 1.0} if research_weight else {})},
        "weight_distribution": {"name": "Dirichlet", "alpha": alpha.tolist(),
                                "mean": (alpha / alpha.sum() * (1 - research_weight)).tolist()
                                         + ([research_weight] if research_weight else []),
                                "research_weight_fixed": research_weight},
        "tie_policy": "Equal scores share all occupied ranks fractionally; display ties use candidate ID.",
        "candidates": rows,
        "limitations": [
            "權重分布是展示假設，尚未由專家校準；比例不是教師適任或教學成效機率。",
            "僅改變權重；未模擬分數測量誤差，也未消除構面重複計分的影響。",
            "候選少於或等於三位時，前三名比例必為 100%，不代表證據充分。",
            "行政資格、任職狀態、意願、負荷與時段仍待人工核對。",
        ],
    }
