import { useState } from "react";
import ResearchFitPanel from "./ResearchFitPanel";

type Survey = {answered: number; total_items: number; contact_permission: boolean | null;
  dimensions: Record<string,{label: string; score: number | null; answered: number; required: number}>;
  supports: string[]; support_count: number | null; comment: string; mentioned_topics: string[]};
type Row = {candidate_id: string; name: string; rank: number; score: number; summary: string;
  missing: string[]; status?: string; survey?: Survey;
  evidence: {id: string; term: string; course: string; language: string; emi: string}[]};
type Result = {scenario: string; version: string; tools: string[]; candidates: Row[]; limitations?: string[];
  smaa?: {candidates: {candidate_id: string; name: string; first_rank_acceptability: number; top3_acceptability: number}[]} | null};
type Integrated = {rankable_count: number; candidate_count: number; scoring_version: string; limitations: string[];
  candidates: {candidate_id:string; name:string; integrated_score:number|null; integrated_rank:number|null;
    components:Record<string,number|null>; weighted_contributions:Record<string,number|null>;
    status_label:string; missing:string[]}[]};

export default function AgentPanel() {
  const [code, setCode] = useState("DEMO101");
  const [scenario, setScenario] = useState("evidence");
  const [includeSmaa, setIncludeSmaa] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [integrated,setIntegrated]=useState<Integrated|null>(null);
  function reset() {setResult(null);setIntegrated(null);setError("");}
  async function submit() {
    setBusy(true);reset();
    try {
      const response = scenario === "evidence" ? await fetch("/api/assistant/evidence", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({course_code: code, data_source: "synthetic", include_smaa: includeSmaa, smaa: {samples: 5000, seed: 42}})})
        : await fetch(`/api/assistant/questionnaire/${code}?source=synthetic`);
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "請確認 API 已啟動。");
      setResult(data);
      if (scenario === "evidence") {
        const ir=await fetch("/api/assistant/integrated",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({course_code:code,data_source:"synthetic"})});
        const id=await ir.json();if(!ir.ok)throw new Error(typeof id.detail==="string"?id.detail:"整合評分失敗");
        setIntegrated(id);
      }
    } catch (e) {setError(String(e));}
    finally {setBusy(false);}
  }
  return <section className="agent-panel">
    <h2>兩個情境：推薦證據與問卷量化</h2>
    <p>完全虛構的展示案例，使用固定規則與統計工具；不呼叫語言模型，沒有自由文字 AI 問答。</p>
    <form onSubmit={e => {e.preventDefault();void submit();}}>
      <label>課程 <select disabled={busy} value={code} onChange={e => {setCode(e.target.value);reset();}}>
        {["DEMO101","DEMO201","DEMO301","DEMO401"].map(c => <option key={c}>{c}</option>)}
      </select></label>
      <label>情境 <select disabled={busy} value={scenario} onChange={e => {setScenario(e.target.value);reset();}}>
        <option value="evidence">一：推薦證據比較</option><option value="questionnaire">二：教師問卷量化</option>
      </select></label>
      {scenario === "evidence" && <label><input type="checkbox" checked={includeSmaa} disabled={busy}
        onChange={e => {setIncludeSmaa(e.target.checked);reset();}} />另計原五構面 SMAA（非整合模型）</label>}
      <button disabled={busy}>{busy ? "分析中…" : "執行情境分析"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div aria-live="polite"><p className="metadata">規則流程 · 資料版本 {result.version} · 工具：{result.tools.join(" → ")}</p>
      {result.scenario === "evidence" ? <>
        {integrated && <section><h3>三構面整合洽詢排序</h3>
          <p>授課60%＋研究20%＋問卷20%（未校準展示設定）；可排 {integrated.rankable_count}/{integrated.candidate_count} 位。缺答不補零，未取得聯繫許可不列洽詢。</p>
          <table><thead><tr><th>名次</th><th>教師</th><th>整合分數</th><th>授課貢獻</th><th>研究貢獻</th><th>問卷貢獻</th><th>狀態／缺口</th></tr></thead>
            <tbody>{integrated.candidates.map(c=><tr key={c.candidate_id}><td>{c.integrated_rank??"未列"}</td><th>{c.name}</th>
              <td>{c.integrated_score?.toFixed(2)??"未完成"}</td>
              {["history","research","questionnaire"].map(k=><td key={k}>{c.weighted_contributions[k]?.toFixed(2)??"未知"}</td>)}
              <td>{c.status_label}；{c.missing.join("、")}</td></tr>)}</tbody></table>
          <p>{integrated.limitations[2]}</p></section>}
        <h3>原五構面歷史證據（保留作比較）</h3>
        {result.candidates.map(c => <details key={c.candidate_id} open={c.rank === 1}><summary>{c.rank}. {c.name}：{c.score.toFixed(2)} 分</summary>
          <p>{c.summary}</p>
          {c.evidence.map(e => <p key={e.id}>{e.id} · {e.term} · {e.course} · {e.language} · 正式 EMI：{e.emi}</p>)}
          <p>資料缺口：{c.missing.join("、")}。</p>
        </details>)}
        {result.smaa ? <table><thead><tr><th>教師</th><th>第一名比例</th><th>前三名比例</th></tr></thead><tbody>
          {result.smaa.candidates.map(c => <tr key={c.candidate_id}><th>{c.name}</th><td>{(c.first_rank_acceptability*100).toFixed(1)}%</td><td>{(c.top3_acceptability*100).toFixed(1)}%</td></tr>)}
        </tbody></table> : <p>本次未計算 SMAA；需要檢查權重敏感度時再勾選。</p>}
        <ResearchFitPanel key={code} courseCode={code} source="synthetic" />
      </> : <>
        <p>三構面各三題完整作答才計分，缺答不補零；平均後可作整合評分的問卷分項，原五構面歷史分數保持不變。</p>
        {result.candidates.map(c => <details key={c.candidate_id} open><summary>{c.name} · {c.status}</summary>
          {c.survey ? <>
            <p>有效題數 {c.survey.answered}/{c.survey.total_items}；聯繫許可：{c.survey.contact_permission === true ? "可聯繫" : c.survey.contact_permission === false ? "不同意聯繫" : "未知／尚未決定"}</p>
            <ul>{Object.entries(c.survey.dimensions).map(([key,d]) => <li key={key}>{d.label}：{d.score === null ? "未知" : d.score.toFixed(2)}（{d.answered}/{d.required} 題）</li>)}</ul>
            <p>支援需求：{c.survey.support_count === null ? "未知" : c.survey.supports.join("、") || "未勾選"}（不扣分）</p>
            {c.survey.comment && <p>原文：「{c.survey.comment}」；提及主題：{c.survey.mentioned_topics.join("、") || "未辨識"}。需人工核對，不推論好壞。</p>}
          </> : <p>未知；不以虛構問卷推定真實教師的意願。</p>}
        </details>)}
        <ul>{result.limitations?.map(l => <li key={l}>{l}</li>)}</ul>
      </>}
    </div>}
  </section>;
}
