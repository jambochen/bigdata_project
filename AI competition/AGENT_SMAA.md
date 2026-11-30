# 雙情境規則助理與 SMAA

2026-11-30 依使用者要求取消語言模型問答。Agent 在此指情境化輔助流程，不宣稱自主推理或兩個 LLM。

## 情境一：推薦證據比較

`POST /api/assistant/evidence`，body 範例：

```json
{"course_code":"DEMO101","data_source":"synthetic","candidate_ids":["PUBLIC-TA","PUBLIC-TB"],"include_smaa":false}
```

回傳分項差距、比較對象、最近英語授課學期、證據摘錄與缺口。不指定候選時顯示完整池；指定兩人時比較該兩人。分數來源維持原正式程式，未查問卷即不載入問卷，也不以意願修改授課總分。

只有 `include_smaa=true` 才計算 SMAA，可附 `smaa` 的 samples、seed、preset。五構面先除以原上限 30、30、15、15、10，再以明示 Dirichlet 權重抽樣；預設 5000 次、seed=42。比例表示設定情境下的名次頻率，不是適任機率。候選不到四位時前三名比例本來就是 100%；缺分項或候選池不完整則拒絕計算。

## 情境二：教師問卷量化

`GET /api/assistant/questionnaire/DEMO101?source=synthetic`。三構面各三題，以（平均 − 1）×25 換尺；缺答或未同意分析為 null。支援需求、聯繫許可及原文獨立呈現，不產生綜合適任分數。題目與範例見 [QUESTIONNAIRE.md](QUESTIONNAIRE.md)。

真實來源仍須明確設定 AGENT_ALLOW_ACTUAL=true，且有該課授權快照；真人沒有問卷時一律未知，不讀公開合成問卷填補。網頁只提供合成展示。

## 啟動與已取消功能

執行 `uv sync --locked`、`uv run --locked uvicorn backend.app:app --host 127.0.0.1 --port 8000`；另一個終端機進 frontend 執行 `npm ci`、`npm run dev`。

`GET /api/agent/status` 固定回覆 mode=rules、llm_enabled=false；舊 `/api/agent/chat` 回覆 410。已移除 Foundry Local、Azure、Codex 呼叫、模型套件與認證掛載，舊環境值無法重新啟用。Power BI 的 OpenAgent URL 視覺與量值亦移除。

Power BI 讀取獨立離線快照，不呼叫網頁 API；更新資料後須重新整理，公開 PBIX 須在 Desktop 另存。沒有雲端部署或即時寫回。

## 理論與限制

SMAA 參考 Lahdelma & Salminen (2001), https://doi.org/10.1287/opre.49.3.444.11220 。權重分布與問卷等權重是專案假設，未經專家校準。保留教師姓名及授課紀錄的本機結果不是可公開的匿名資料。
