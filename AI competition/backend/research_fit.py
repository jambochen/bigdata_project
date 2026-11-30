"""Auditable lexical research/course fit; no inferred teaching qualification.

TF-IDF is a baseline, not an embedding model. A small versioned bilingual
vocabulary permits inspectable matching between English official tags and
Chinese course objectives. Unknown identity/content is never imputed to zero.
"""
import hashlib
import json
import re
import unicodedata
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.smaa import SMAAOptions, analyze

OFFICIAL_URL = "https://www.csie.ncu.edu.tw/p/412-1013-2076.php?Lang=en"
DEPARTMENT = "資訊工程學系"
METHOD_VERSION = "research-lexical-v1"
# Deliberately broad labels: not an authoritative curriculum ontology.
TOPICS = {
    "資料結構": ["資料結構", "数据结构", "data structures", "data structure", "linked list", "binary tree", "搜尋樹"],
    "演算法": ["演算法", "算法", "algorithms", "algorithm", "sorting", "排序", "複雜度", "complexity"],
    "程式語言": ["程式語言", "程式設計", "programming languages", "programming", "object-oriented"],
    "軟體工程": ["軟體工程", "software engineering", "software testing", "軟體測試"],
    "計算機架構": ["計算機組織", "計算機架構", "computer architecture", "computer organization", "instruction set", "指令集", "快取", "cache"],
    "作業系統": ["作業系統", "operating systems", "operating system", "virtual machines", "virtualization", "虛擬機", "virtual memory"],
    "分散與雲端": ["分散式", "分佈式", "distributed", "cloud computing", "雲端運算"],
    "網路通訊": ["計算機網路", "電腦網路", "網路通訊", "computer networks", "computer network", "networking", "tcp/ip", "routing", "路由", "通訊協定"],
    "無線通訊": ["無線", "wireless", "5g", "6g", "sensor networks", "物聯網", "internet of things", "iot"],
    "資訊安全": ["資訊安全", "網路安全", "information security", "network security", "system security", "cybersecurity", "cryptography", "密碼學"],
    "資料庫": ["資料庫", "database", "databases", "sql"],
    "資料探勘": ["資料探勘", "資料分析", "data mining", "data analysis", "data analytics", "big data", "大數據"],
    "機器學習": ["機器學習", "machine learning", "deep learning", "深度學習", "neural networks", "神經網路"],
    "人工智慧": ["人工智慧", "artificial intelligence", "intelligent agents", "ai agents"],
    "自然語言": ["自然語言", "natural language", "nlp", "language models", "llm"],
    "影像視覺": ["影像處理", "電腦視覺", "computer vision", "image processing", "video processing", "pattern recognition", "圖形識別"],
    "嵌入與硬體": ["嵌入式", "embedded", "ic design", "硬體設計", "integrated circuit", "積體電路"],
    "人機互動": ["人機互動", "human-computer interaction", "human computer interface", "hci"],
    "量子運算": ["量子", "quantum", "qubits", "qubit"],
    "線性代數": ["線性代數", "linear algebra", "矩陣", "matrices", "matrix theory", "eigenvalues", "特徵值", "vector spaces", "向量空間"],
    "最佳化": ["最佳化", "最適化", "optimization", "operations research", "作業研究"],
    "數值分析": ["數值分析", "數值方法", "numerical analysis", "numerical methods", "scientific computing"],
}


def clean(text):
    return " ".join(BeautifulSoup(str(text or ""), "html.parser").stripped_strings)


def normalize_name(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or ""))


def candidate_fingerprint(case):
    # Names may be aliases, but R1-like rank IDs alone are not stable identity.
    payload = {"course_code": case.course_code, "version": case.version,
        "candidates": [{"id": c.id, "scores": c.scores,
                        "evidence": sorted([e.model_dump() for e in c.evidence], key=lambda e: e["id"])}
                       for c in sorted(case.candidates, key=lambda c: c.id)]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def topics(text):
    text = unicodedata.normalize("NFKC", clean(text)).casefold()
    found = []
    for label, aliases in TOPICS.items():
        for alias in aliases:
            # English abbreviations must not match inside another word.
            pattern = re.escape(alias)
            if alias.isascii():
                pattern = r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])"
            if re.search(pattern, text):
                found.append(label)
                break
    return found


def features(text):
    return clean(text).casefold() + " " + " ".join(["領域" + t for t in topics(text)] * 3)


def parse_faculty(html, collected_at):
    soup = BeautifulSoup(html, "html.parser")
    records = []
    snapshot_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()
    for card in soup.select(".profile-card"):
        image, name = card.select_one(".card-image img[alt]"), card.select_one(".name")
        if not image or not name:
            continue
        zh, en = clean(image["alt"]), name.get_text(" ", strip=True)
        if not zh:
            continue
        raw_tags = [t.get_text(" ", strip=True) for t in card.select(".tags .tag") if t.get_text(strip=True)]
        group = card.find_previous("h2", class_="section-title")
        identifier = hashlib.sha256((OFFICIAL_URL + "|" + normalize_name(zh) + "|" + en).encode()).hexdigest()[:16]
        records.append({
            "profile_id": "NCU-CSIE-" + identifier, "name_zh": zh, "name_en": en,
            "department": DEPARTMENT, "research_raw": raw_tags,
            "research_topics": topics(" ".join(raw_tags)),
            "faculty_group_raw": group.get_text(" ", strip=True) if group else None,
            "personal_url": urljoin(OFFICIAL_URL, name.get("href", "")),
            "source_url": OFFICIAL_URL, "source_locator": f".profile-card img[alt='{zh}']",
            "collected_at": collected_at, "source_updated_at": None,
            "snapshot_sha256": snapshot_hash,
            "identity_note": "公開教師頁識別碼，非校方人事編號；網站分組不等於已確認當期任職。",
        })
    if not records or not any(r["research_raw"] for r in records):
        raise ValueError("官方頁面結構不符或無研究專長；不覆寫既有快照。")
    # Repeated entries remain visible so identity matching cannot silently pick one.
    return {"source_url": OFFICIAL_URL, "collected_at": collected_at,
            "snapshot_sha256": snapshot_hash, "profiles": records}


def find_profile(name, department, profiles, reviews=None):
    if reviews and name in reviews:
        review = reviews[name]
        matches = [p for p in profiles if p["profile_id"] == review.get("profile_id")]
        if len(matches) != 1 or matches[0]["department"] != department or not review.get("reviewed_at"):
            raise ValueError("人工核對檔的 profile_id、系所或 reviewed_at 不符。")
        return matches[0], "manually_reviewed_profile_link"
    matches = [p for p in profiles if normalize_name(p["name_zh"]) == normalize_name(name)
               and p["department"] == department]
    if len(matches) == 1:
        return matches[0], "exact_name_department_pending_review"
    return None, "ambiguous_profile" if matches else "no_profile_match"


def build_report(case, course, snapshot, *, reviews=None, display_names=None):
    profiles = snapshot["profiles"]
    raw_research = [" ".join(p["research_raw"]) for p in profiles]
    content = clean(course.get("objectives", ""))
    text = clean(course.get("course_name", "")) + " " + content
    if not clean(text):
        raise ValueError("缺少課名與課程目標，無法比對。")
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 4), sublinear_tf=True)
    matrix = vectorizer.fit_transform([features(t) for t in raw_research] + [features(text)])
    similarities = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    rows = []
    for candidate in case.candidates:
        if snapshot.get("synthetic"):
            matched = [p for p in profiles if p.get("candidate_id") == candidate.id]
            profile, status = (matched[0], "synthetic") if len(matched) == 1 else (None, "no_profile_match")
        else:
            profile, status = find_profile(candidate.name, course["department"], profiles, reviews)
        similarity = None
        missing = None
        if profile is None:
            missing = "查無唯一姓名＋系所對應，須人工核對。"
        elif not profile["research_raw"]:
            missing = "官方頁未列研究專長。"
        else:
            similarity = float(similarities[profiles.index(profile)])
        profile_topics = topics(" ".join(profile["research_raw"])) if profile else []
        matched_topics = sorted(set(topics(text)) & set(profile_topics))
        passages = [s.strip() for s in re.split(r"[。\n;；]+", content) if s.strip()
                    and set(topics(s)) & set(matched_topics)]
        rows.append({
            "candidate_id": candidate.id, "name": (display_names or {}).get(candidate.id, candidate.name),
            "identity_status": status, "profile_id": profile["profile_id"] if profile else None,
            "similarity": similarity, "similarity_label": "研究專長文字契合度（非能力機率）",
            "research_raw": profile["research_raw"] if profile else [],
            "research_topics": profile_topics,
            "matched_topics": matched_topics,
            "matching_course_passages": passages[:3],
            "match_note": ("未見可辨識領域交集；數值只反映字元文字重疊，不能推定不適任。"
                           if similarity is not None and not matched_topics else None),
            "source_url": profile.get("source_url") if profile else None,
            "source_locator": profile.get("source_locator") if profile else None,
            "collected_at": snapshot.get("collected_at"), "source_updated_at": None,
            "snapshot_sha256": snapshot.get("snapshot_sha256"),
            "missing_reason": missing,
        })
    return {"course_code": case.course_code, "version": case.version,
        "candidate_fingerprint": candidate_fingerprint(case),
        "method_version": METHOD_VERSION, "method": "char TF-IDF (2–4 grams), versioned bilingual topic expansion, cosine",
        "course_content": {**{k: v for k, v in course.items() if k != "objectives"},
                           "objectives": content, "text_quality": "objectives_available" if content else "course_name_only"},
        "candidate_pool_complete": case.candidate_pool_complete, "candidates": rows,
        "source_kind": "synthetic" if snapshot.get("synthetic") else "official_public_page_with_private_linkage",
        "limitations": [
            "研究專長契合不等於熟悉整門課、EMI 資格、英語授課能力或承接意願。",
            "姓名＋系所自動配對只是候選對應；人工核對也不代表已取得校方人事編號。",
            "詞彙表與 TF-IDF 是可檢查的初步方法，尚未驗證準確性，也尚未使用 embedding。",
            "當前網頁不代表過去學期專長；不得用本次快照宣稱歷史回測已排除未來資訊。",
        ]}


def compare(case, report, options: SMAAOptions):
    if (report["course_code"], report["version"]) != (case.course_code, case.version):
        raise ValueError("研究報告與候選快照版本不符，請重建。")
    if report.get("candidate_fingerprint") != candidate_fingerprint(case):
        raise ValueError("候選分數或授課證據已變動，請重建研究報告，避免舊代碼錯接。")
    expected = {c.id for c in case.candidates}
    rows = report["candidates"]
    if len(rows) != len(expected) or {r["candidate_id"] for r in rows} != expected:
        raise ValueError("研究報告未涵蓋同一完整候選池。")
    a = analyze(case, options)
    missing = [r["candidate_id"] for r in rows if r["similarity"] is None]
    unreviewed = [r["candidate_id"] for r in rows if r["identity_status"] not in ("synthetic", "manually_reviewed_profile_link")]
    scores = {r["candidate_id"]: r["similarity"] for r in rows}
    scenarios = []
    # Incomplete evidence never removes candidates or silently assigns zero.
    if not missing:
        scenarios = [{"research_weight": w, "result": analyze(case, options, research_scores=scores, research_weight=w)}
                     for w in (0.05, 0.10, 0.15)]
    return {"report": report, "a_history_only": a, "b_research_scenarios": scenarios,
        "missing_candidates": missing, "unreviewed_candidates": unreviewed,
        "status": "blocked_missing_research" if missing else "experimental_preview",
        "official_ranking_changed": False,
        "warnings": ["A 版保留正式五構面；B 版僅為實驗，不替代原排名。",
                     "5%、10%、15% 為敏感度試驗值，非文獻認定或已校準的正式權重。",
                     "B 版將原五項權重同比縮小後加入研究契合度；總權重維持 100%，使用與 A 相同的亂數樣本。",
                     "研究內容可能與相關課程證據重疊，必須由人工評閱 A/B 後再決定是否採用。"]}
