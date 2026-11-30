# 競賽進度（2026-11-23）

## 單門課 Agent 與 SMAA（2026-11-30，最新）

- 新增 `/api/agent/chat`、`/api/agent/status` 與單課 SMAA API；React 新增公開合成案例問答、權重情境與名次表、可展開證據及工具紀錄。
- Microsoft Agent Framework + Foundry Local adapter 已接上並完成一次真實端到端驗收：`src/smoke_agent.py` 呼叫 ASGI API 回傳 `mode=foundry_local`、`warnings=[]`，三個工具 `rank_candidates`、`analyze_smaa`、`get_teacher_evidence` 均成功執行。實際模型為 `Phi-4-mini-instruct-generic-cpu:5`，不使用 Azure 或付費模型 API。
- 模型輸出不直接給分或建立引用；工具候選 ID 有列舉白名單、固定課程、六次呼叫上限與逾時保護。小模型提早結束時最多補問兩次缺少工具；失敗如實回復 rules。尚未進行大規模模型可靠性或使用者成效評估。
- SMAA 使用完整候選池、五構面正規化、明示 Dirichlet 權重假設、同分名次質量平分、固定種子、Pareto 支配與前三名 Monte Carlo 標準誤；未知分項或不完整快照會拒絕分析。
- 公開 Agent 的 DEMO101 新增虛構教師 G，四位候選：基準情境的前三名比例 A=100%、C≈98.5%、G≈59.3%、B≈42.1%。此為 5,000 次抽樣、seed=42、concentration=50 的合成示例，不是教師適任機率。原 PBIX 保持六位教師／25 筆紀錄的原情境。
- 已從本機授權 CSV 重建 CE2005 完整候選池（5 位）並成功執行 SMAA；快照只在 `outputs/agent/CE2005.json`，未提交教師資料，也未將真實資料交給 LLM。本次真實模型驗收僅使用合成案例。
- 18 項 backend 測試、4 項公開 Power BI 產物測試、1 項 Agent 合成產物測試通過；前端 `npm run build` 通過、uv lock 檢查通過。容器建置與 Power BI 內嵌 Agent 未驗收。
- 預設 rules、EXPLANATION_MODE=local；選用 `uv sync --locked --extra agent` 才啟用本機模型依賴。真實 Agent 入口預設關閉。詳見 [操作說明](AGENT_SMAA.md)。

## 展示版本整理（2026-11-26）

- 公開下載入口：`public_demo/EMI_Public.pbix`，完全虛構資料；已隨 80682c4 推上 GitHub。
- 本機真實資料入口：`outputs/powerbi_hiring_style/EMI.pbip`，繼續保留。
- 舊一頁式、早期兩頁式及重複背景圖目錄已移至資源回收筒：`outputs/powerbi/`、`outputs/powerbi_two_pages/`、`outputs/powerbi_reference_assets/`。
- 新版重建所需中繼檔改用 `tmp/powerbi_build/`；保留原始版型 PBIX 及建置程式。已在暫存輸出驗證新版重建、兩頁與降序設定；未執行 SQL 匯入器，既有報表與資料庫不變。

## 目前主要展示：Power BI（2026-11-25）

- 新入口 outputs/powerbi_hiring_style/EMI.pbip：兩頁 1280×720，使用指定人資範例背景與既有 SQL Import 模型。
- 第二頁新增教師證據總分降序橫條，連動摘要與授課證據。
- Desktop 已成功重新整理；確認 CE2005 跨頁同步、84.00／55.67／49.00 降序及點選教師篩選，已本機儲存。
- README 改以 Power BI 為主要入口；舊 React／FastAPI 操作折疊保留，程式未刪除。
- Power BI 目前呈現規則分數與本機事實摘要；Azure／LLM 尚未整合到報表，含教師明細的輸出不進 Git。

## 原有證據

本機歷史 teacher_required_all/teacher_coverage.csv 曾涵蓋資工學士班必修 19 課號，11 門可列至少三名候選。CE2005 為展示案例，候選歷史與證據分數已有輸出。這些是先前規則原型結果，並非 AI Agent 效能測試。

## 本次恢復

教師推薦從 Git a19dbc9 的雙專題程式恢復，改為本目錄獨立入口；共用分析歸研究目錄，教師專用輸出搬至本目錄。尚未加入 LLM、介面、人事核對或實際使用者驗證。

2026-11-23 已用目前本機資料庫重跑全部資工必修：仍為 19 個課號、11 個至少三位候選。最新輸出位於本機 outputs/rerun_20261123/；其中 11/19 是證據候選覆蓋率，非推薦準確率。研究端既有 3 個合成測試及使用者新增首次選入分析的 5 個測試均通過，主要研究模組載入成功。

## 未完成

使用者需求確認、候選適任標註、教師穩定識別碼、當期行政資格、AI 摘要與引用驗證、去識別 Demo、Microsoft 串接、競賽簡報與短影片。

優先順序：確認使用情境 → 單課可操作 Demo → 有引用的 AI 解釋 → 人工檢核與時間比較 → 3 分鐘簡報。

## 2026-11-25 Azure 展示更新

React/FastAPI 展示與 AI 摘要已實作；上述早期『尚未加入 LLM、介面』屬舊紀錄。合成案例預設 Azure、後端計分與引用驗證，並加入 DEMO-LOW。Azure 模擬傳輸測試完成，尚缺本機 Azure 部署與憑證，未完成真實雲端呼叫。設定見 AZURE_DEMO.md。
