"""Expanding-window evaluation of observed teacher assignment, never teaching quality.

Only aggregate metrics may be exported to evaluation/. Per-course/name rows stay
in ignored outputs/. TF-IDF and recency are fitted using each historical prefix.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from build_demo_case import COLUMNS
from recommend_teachers import TERMS, TERM_ORDER, rank_teachers

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ["same_course_points", "formal_emi_points", "english_teaching_points", "related_course_points", "overall_recency_points"]
METHODS = {
    "five_component": "五構面固定規則", "logistic": "歷史標記邏輯迴歸",
    "most_recent_same": "最近同課教師", "most_frequent_same": "最常同課教師",
    "without_formal_emi": "五構面扣除正式 EMI 分項",
}


def read_offerings(path):
    data = pd.read_csv(path, usecols=list(COLUMNS), dtype=str, keep_default_na=False).rename(columns=COLUMNS)
    data = data.apply(lambda col: col.str.strip())
    data = data.loc[data.term_code.isin(TERMS) & data.serial.ne("")]
    data = data.loc[~data.duplicated(["term_code", "serial"], keep=False)]
    data = data.loc[data.status.eq("正常") & data["count"].eq("1") & data.instructor_name.ne("")].copy()
    data["formal_emi_status"] = data.emi.map({"是": "yes", "否": "no"}).fillna("unknown")
    data["offering_id"] = data.term_code + "-" + data.serial
    return data


def metrics(order, truth):
    found = [i + 1 for i, teacher in enumerate(order) if teacher in truth]
    return {"hit1": float(bool(order) and order[0] in truth),
            "hit3": float(any(i <= 3 for i in found)),
            "recall3": sum(i <= 3 for i in found) / len(truth),
            "mrr": 1 / min(found) if found else 0.0}


def ranked_methods(pool, model):
    fixed = sorted(pool, key=lambda r: (-r["score_0_to_100"], -r["same_course_offerings"], -r["past_english_offerings"], r["instructor_name"]))
    same = [r for r in pool if r["same_course_offerings"]]
    recent = sorted(same, key=lambda r: (-TERM_ORDER.get(r["latest_same_course_term"], -1), -r["same_course_offerings"], r["instructor_name"]))
    frequent = sorted(same, key=lambda r: (-r["same_course_offerings"], -TERM_ORDER.get(r["latest_same_course_term"], -1), r["instructor_name"]))
    ablate = sorted(pool, key=lambda r: (-(r["score_0_to_100"] - r["formal_emi_points"]), r["instructor_name"]))
    orders = {"five_component": fixed, "most_recent_same": recent,
              "most_frequent_same": frequent, "without_formal_emi": ablate}
    if model is not None and pool:
        probabilities = model.predict_proba(np.array([[r[k] for k in FEATURES] for r in pool]))[:, 1]
        orders["logistic"] = [pool[i] for i in sorted(range(len(pool)), key=lambda i: (-probabilities[i], pool[i]["instructor_name"]))]
    elif model is not None:
        orders["logistic"] = []
    return {key: [r["instructor_name"] for r in rows] for key, rows in orders.items()}


def evaluate(data, warmup=4):
    all_queries = []
    train_x, train_y, train_w = [], [], []
    audit = []
    skipped = {"unseen_course_terms": 0, "no_historical_candidate_tasks": 0}
    with TemporaryDirectory(prefix="local-teacher-backtest-") as temp:
        for index in range(1, len(TERMS)):
            term = TERMS[index]
            past = data.loc[data.term_code.isin(TERMS[:index])].copy()
            test = data.loc[data.term_code.eq(term) & data.department_name.eq("資訊工程學系") &
                            data.course_attribute.eq("必修") & data.degree_level.eq("學士班") & data.course_code.ne("")].copy()
            eligible = past.loc[past.department_name.eq("資訊工程學系") & past.course_attribute.eq("必修") &
                                past.degree_level.eq("學士班"), "course_code"].unique()
            known = test.loc[test.course_code.isin(eligible)]
            if index >= warmup:
                skipped["unseen_course_terms"] += int(test.loc[~test.course_code.isin(eligible), "course_code"].nunique())
            if past.empty or not len(eligible):
                continue
            args = argparse.Namespace(required_only=True, course_code=None, output_dir=Path(temp))
            with contextlib.redirect_stdout(io.StringIO()):
                candidates = rank_teachers(args, past, include_all=True, term_horizon=TERMS[index - 1])
            by_course = {}
            for row in candidates:
                by_course.setdefault(row["course_code"], []).append(row)
            model = None
            # No tuning on any evaluation fold; fit once per fold on earlier labelled queries.
            if train_y and len(set(train_y)) == 2:
                model = make_pipeline(StandardScaler(), LogisticRegression(C=1, class_weight="balanced", max_iter=1000, random_state=42))
                model.fit(np.array(train_x), np.array(train_y), logisticregression__sample_weight=np.array(train_w))
            fold_queries = []
            fold_examples = []
            for code, target in known.groupby("course_code", sort=True):
                pool = by_course.get(code, [])
                truth = set(target.instructor_name)
                historical_english = past.loc[past.course_code.eq(code) & past.department_name.eq("資訊工程學系") & past.teaching_language_raw.eq("英語")]
                english = bool(target.teaching_language_raw.eq("英語").any())
                q = {"course": code, "term": term, "pool_size": len(pool), "actual_count": len(truth),
                     "in_pool_actual": len(truth & {r["instructor_name"] for r in pool}) / len(truth),
                     "english": english, "first_english": english and historical_english.empty,
                     "learned_training_queries": len(all_queries), "methods": {}}
                orders = ranked_methods(pool, model)
                english_truth = set(target.loc[target.teaching_language_raw.eq("英語"), "instructor_name"])
                q["english_methods"] = {}
                for method, order in orders.items():
                    q["methods"][method] = metrics(order, truth)
                    if english_truth:
                        q["english_methods"][method] = metrics(order, english_truth)
                fold_queries.append(q)
                for r in pool:
                    fold_examples.append(([r[k] for k in FEATURES], int(r["instructor_name"] in truth), 1 / max(1, len(pool))))
            if index >= warmup:
                all_queries.extend(fold_queries)
                skipped["no_historical_candidate_tasks"] += sum(not q["pool_size"] for q in fold_queries)
                audit.append({"test_term": term, "train_end": TERMS[index-1], "training_semesters": index,
                              "train_rows": len(past), "training_candidate_pairs": len(train_y),
                              "test_course_terms": len(fold_queries), "learned_model_available": model is not None})
            # Only after scoring this fold are its outcomes added to the learning set.
            for x, y, weight in fold_examples:
                train_x.append(x);train_y.append(y);train_w.append(weight)
    return all_queries, audit, skipped


def aggregate(queries):
    out = {}
    for method, label in METHODS.items():
        subset = [q for q in queries if method in q["methods"]]
        out[method] = {"label": label, "n": len(subset), **{m: float(np.mean([q["methods"][method][m] for q in subset])) if subset else None
                      for m in ("hit1", "hit3", "recall3", "mrr")}}
    return out


def paired_interval(queries, first, second, metric="hit1", iterations=2000):
    common = [q for q in queries if first in q["methods"] and second in q["methods"]]
    courses = sorted({q["course"] for q in common})
    if not courses:
        return {"n": 0, "difference": None, "interval": None}
    differences = {code: [q["methods"][first][metric] - q["methods"][second][metric] for q in common if q["course"] == code] for code in courses}
    sums = np.array([sum(differences[c]) for c in courses]); counts = np.array([len(differences[c]) for c in courses])
    rng = np.random.default_rng(42)
    samples = rng.integers(0, len(courses), size=(iterations, len(courses)))
    values = sums[samples].sum(axis=1) / counts[samples].sum(axis=1)
    return {"n": len(common), "course_clusters": len(courses), "metric": metric,
            "difference": float(sums.sum()/counts.sum()), "interval": np.quantile(values,[.025,.975]).tolist(),
            "method": "paired course-cluster bootstrap; 2000 resamples, seed 42; exploratory"}


def write_results(queries, folds, skipped, source, destination, private_dir):
    destination.mkdir(parents=True, exist_ok=True);private_dir.mkdir(parents=True, exist_ok=True)
    private_dir.joinpath("query_metrics.json").write_text(json.dumps(queries,ensure_ascii=False,indent=2),encoding="utf-8")
    shared = [q for q in queries if "logistic" in q["methods"]]
    strata = {"all": queries, "common_learned_folds": shared,
              "english_offerings": [{**q, "methods": q["english_methods"]} for q in queries if q["english"]],
              "first_observed_english": [{**q, "methods": q["english_methods"]} for q in queries if q["first_english"]],
              "pool_at_least_four": [q for q in queries if q["pool_size"] >= 4]}
    summary = {"evaluation_target": "recover observed instructor assignment; not suitability, willingness or teaching quality",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "period": [TERMS[0], TERMS[-1]],
        "test_period": [folds[0]["test_term"], folds[-1]["test_term"]], "fold_count": len(folds),
        "tasks": len(queries), "distinct_course_count": len({q["course"] for q in queries}), "skipped": skipped,
        "pool_actual_recall": float(np.mean([q["in_pool_actual"] for q in queries])),
        "strata": {name: {"n": len(rows), "metrics": aggregate(rows)} for name, rows in strata.items()},
        "primary_rule_vs_recent": paired_interval(queries,"five_component","most_recent_same"),
        "learned_vs_recent": paired_interval(queries,"logistic","most_recent_same"),
        "limits": ["Teacher names are the available identity key, without verified personnel IDs.",
                   "Current export reconstructs historical features; historical data-entry/backfill times are unknown.",
                   "Observed assignment is an administrative outcome, not a complete label of who was qualified.",
                   "Questionnaire responses are fictional and never used for training or evaluation.",
                   "Current web research profiles are excluded to avoid future-information leakage.",
                   "Fixed thresholds/weights and logistic C=1 were not tuned on test outcomes."]}
    for name, value in [("summary.json",summary),("folds.json",[{**f,"metrics":aggregate([q for q in queries if q["term"]==f["test_term"]])} for f in folds])]:
        destination.joinpath(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument("offerings",type=Path)
    parser.add_argument("--warmup",type=int,default=4)
    parser.add_argument("--output",type=Path,default=ROOT/'evaluation/rolling_teacher_backtest')
    options=parser.parse_args()
    if not 1 <= options.warmup < len(TERMS):raise ValueError("Invalid warmup")
    data=read_offerings(options.offerings)
    queries,folds,skipped=evaluate(data,options.warmup)
    result=write_results(queries,folds,skipped,options.offerings,options.output,ROOT/'outputs/rolling_teacher_backtest')
    print(json.dumps({k:result[k] for k in ['fold_count','tasks','distinct_course_count','pool_actual_recall','primary_rule_vs_recent','learned_vs_recent']},ensure_ascii=False))
