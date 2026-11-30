import { useEffect, useState } from "react";

type Fit = { candidate_id: string; name: string; identity_status: string; similarity: number | null;
  research_raw: string[]; matched_topics: string[]; source_url: string | null; collected_at: string | null;
  source_updated_at: string | null; missing_reason: string | null; matching_course_passages: string[]; match_note: string | null };
type Rank = { candidate_id: string; baseline_rank: number; baseline_score: number; top3_acceptability: number };
type Comparison = { report: { candidates: Fit[]; source_kind: string; limitations: string[]; method: string;
    course_content: { course_name: string; objectives: string; text_quality: string; term?: string; source_reference: string } };
  a_history_only: { candidates: Rank[] }; b_research_scenarios: { research_weight: number; result: { candidates: Rank[] } }[];
  missing_candidates: string[]; unreviewed_candidates: string[]; status: string; warnings: string[] };

export default function ResearchFitPanel({ courseCode, source }: { courseCode: string; source: "actual" | "synthetic" }) {
  const [data, setData] = useState<Comparison | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [weight, setWeight] = useState(0.10);
  useEffect(() => { setData(null); setError(""); }, [courseCode, source]);
  async function load() {
    setBusy(true); setError(""); setData(null);
    try {
      const response = await fetch(`/api/courses/${encodeURIComponent(courseCode)}/research-fit?source=${source}`,
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ samples: 5000, seed: 42 }) });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "研究契合度報告無法讀取");
      setData(body);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  const b = data?.b_research_scenarios.find(s => s.research_weight === weight)?.result.candidates;
  return <section className="research-fit" aria-label={`${courseCode} 研究專長補充證據`}>
    <h3>研究專長契合度與 A/B 試驗</h3>
    <p>供承辦人查核本課候選教師。原五構面推薦不變；研究相近不代表能教、願意教或具 EMI 資格。</p>
    <button disabled={busy} onClick={() => void load()}>{busy ? "比對中…" : `查看 ${courseCode} 研究專長與來源`}</button>
    {error && <p role="alert">{error}</p>}
    {data && <div aria-live="polite">
      <p>{data.report.source_kind === "synthetic" ? "完全虛構研究專長與課程目標，非官方教師資料。" : "官方公開專長＋本機課程目標；姓名與系所的對應仍須人工核對。"}</p>
      <details><summary>這次比對的課程內容</summary>
        <p>{data.report.course_content.course_name} · {data.report.course_content.term || "合成示例"}</p>
        <p>{data.report.course_content.objectives || "缺少課程目標，僅使用課名；解讀範圍較小。"}</p>
        <p>來源：{data.report.course_content.source_reference}；{data.report.method}</p>
      </details>
      {data.unreviewed_candidates.length > 0 && <p>有 {data.unreviewed_candidates.length} 位尚待核對教師身分；以下 B 版僅供檢查。</p>}
      {data.missing_candidates.length > 0 && <p>有 {data.missing_candidates.length} 位缺資料，保留未知，本次停用 B 版排名；不補零或刪人。</p>}
      <table><thead><tr><th>候選</th><th>文字契合度</th><th>相符領域</th><th>研究專長與來源</th></tr></thead>
        <tbody>{data.report.candidates.map(f => <tr key={f.candidate_id}>
          <th>{f.name}</th><td>{f.similarity === null ? "未知" : f.similarity.toFixed(3)}</td>
          <td>{f.matched_topics.join("、") || (f.similarity === null ? "待補資料" : "未見詞彙表交集")}</td>
          <td><details><summary>查看依據</summary><p>{f.research_raw.join("；") || f.missing_reason}</p>
            {f.matching_course_passages.map((p, i) => <p key={i}>對應課程目標：{p}</p>)}
            {f.match_note && <p>{f.match_note}</p>}
            <p>身分對應：{({ synthetic: "虛構示例", exact_name_department_pending_review: "姓名與系所相符，待人工核對", manually_reviewed_profile_link: "已人工核對網頁對應", no_profile_match: "未對應", ambiguous_profile: "對應有歧義" } as Record<string, string>)[f.identity_status]}</p>
            {f.source_url && <a href={f.source_url} target="_blank" rel="noopener noreferrer">官方研究專長來源</a>}
            <p>擷取：{f.collected_at || "不適用／待確認"}；頁面更新日期：{f.source_updated_at || "未提供"}</p>
          </details></td></tr>)}</tbody></table>
      {b && <><label>研究專長實驗權重 <select value={weight} onChange={e => setWeight(Number(e.target.value))}>
        {[0.05, 0.10, 0.15].map(w => <option key={w} value={w}>{w * 100}%（試驗設定）</option>)}</select></label>
        <table><thead><tr><th>候選</th><th>A 原排名／分數</th><th>B 試驗排名／分數</th><th>A → B 前三名比例</th></tr></thead>
          <tbody>{data.a_history_only.candidates.map(a => { const r = b.find(row => row.candidate_id === a.candidate_id)!;
            const f = data.report.candidates.find(row => row.candidate_id === a.candidate_id)!;
            return <tr key={a.candidate_id}><th>{f.name}</th><td>{a.baseline_rank}／{a.baseline_score.toFixed(2)}</td>
              <td>{r.baseline_rank}／{r.baseline_score.toFixed(2)}</td>
              <td>{(a.top3_acceptability * 100).toFixed(1)}% → {(r.top3_acceptability * 100).toFixed(1)}%</td></tr>;
          })}</tbody></table></>}
      <details><summary>試驗假設與解讀限制</summary><ul>{[...data.warnings, ...data.report.limitations].map((w, i) => <li key={i}>{w}</li>)}</ul></details>
    </div>}
  </section>;
}
