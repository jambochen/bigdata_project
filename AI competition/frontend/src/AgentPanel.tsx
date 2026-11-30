import { useEffect, useState } from "react";
import ResearchFitPanel from "./ResearchFitPanel";

type Row = { candidate_id: string; name: string; baseline_score: number; baseline_rank: number;
  first_rank_acceptability: number; top3_acceptability: number; expected_rank: number;
  evidence: { id: string; term: string; course: string; language: string; emi: string }[] };
type AgentResult = { mode: string; answer: string; candidates: Row[]; warnings: string[]; limitations: string[];
  smaa: { candidate_count: number; candidates: Row[] };
  tool_trace: { tool: string }[] };

export default function AgentPanel() {
  const [code, setCode] = useState("DEMO101");
  const [message, setMessage] = useState("這門課若改為 EMI，推薦先洽詢哪三位？排序是否穩定？");
  const [preset, setPreset] = useState("baseline");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { setResult(null); setError(""); }, [code, preset, message]);
  async function submit() {
    setBusy(true); setError(""); setResult(null);
    try {
      const response = await fetch("/api/agent/chat", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ course_code: code, message, data_source: "synthetic", smaa: { preset, samples: 5000, seed: 42 } }) });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "請確認輸入與後端設定");
      setResult(data);
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  return <section className="agent-panel" aria-labelledby="agent-title">
    <h2 id="agent-title">單門課 Agent 與排名穩定性</h2>
    <p>以下為完全虛構的公開案例。保留原五構面排名，另外檢查權重改變時的名次；不代表教師適任機率。</p>
    <form onSubmit={e => { e.preventDefault(); void submit(); }}>
      <label>課程 <select disabled={busy} value={code} onChange={e => setCode(e.target.value)}>
        {["DEMO101", "DEMO201", "DEMO301", "DEMO401"].map(c => <option key={c}>{c}</option>)}
      </select></label>
      <label>偏好情境 <select disabled={busy} value={preset} onChange={e => setPreset(e.target.value)}>
        <option value="baseline">原權重附近</option><option value="uniform">廣泛權重探索</option>
        <option value="emi_priority">較重視正式 EMI</option>
      </select></label>
      <label className="agent-question">問題 <textarea disabled={busy} required maxLength={1500} value={message}
        onChange={e => setMessage(e.target.value)} /></label>
      <button disabled={busy || !message.trim()}>{busy ? "查詢與分析中…" : "查候選並分析穩定性"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div aria-live="polite">
      <p><strong>{result.mode === "foundry_local" ? "本機 LLM 已完成工具呼叫" : "本機規則流程（本次未使用 LLM）"}</strong></p>
      {result.warnings.map(w => <p key={w}>{w}</p>)}
      <p>完整候選池：{result.smaa.candidate_count} 人；5000 次權重抽樣，固定亂數種子 42。</p>
      <table><thead><tr><th>教師</th><th>原分數</th><th>第一名比例</th><th>前三名比例</th><th>平均名次</th></tr></thead>
        <tbody>{result.smaa.candidates.map(c => <tr key={c.candidate_id}>
          <th>{c.name}</th><td>{c.baseline_score.toFixed(2)}</td>
          <td>{(c.first_rank_acceptability * 100).toFixed(1)}%</td>
          <td><meter min={0} max={1} value={c.top3_acceptability} /> {(c.top3_acceptability * 100).toFixed(1)}%</td>
          <td>{c.expected_rank.toFixed(2)}</td>
        </tr>)}</tbody></table>
      {result.candidates.map(c => <details key={c.candidate_id}><summary>{c.name}：推薦證據</summary>
        {c.evidence.map(e => <p key={e.id}>{e.id} · {e.term} · {e.course} · {e.language} · 正式 EMI：{e.emi}</p>)}
        <p>資格、意願與當期排課仍待確認。</p>
      </details>)}
      <details><summary>工具執行紀錄與限制</summary>
        <ol>{result.tool_trace.map((t, i) => <li key={i}>{t.tool}</li>)}</ol>
        <ul>{result.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
      </details>
      <ResearchFitPanel key={code} courseCode={code} source="synthetic" />
    </div>}
  </section>;
}
