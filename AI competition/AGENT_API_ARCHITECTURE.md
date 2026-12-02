# 雙情境助理、API 與資料邊界

2026-11-30 最新：已取消模型問答與 Power BI 詢問 AI 連結。此文件取代先前 Foundry Local／Azure／Prompt 寫回規劃；那些流程已不在目前產品範圍。

```mermaid
flowchart TD
    A[選單一課程] --> B[情境一：比較授課證據]
    A --> C[情境二：問卷量化]
    B --> D[固定計分、差距、證據與缺口]
    B --> E[使用者另選才計算 SMAA]
    C --> F[驗證同意、題號與缺答]
    F --> G[三構面換尺、支援需求與原文]
    D --> H[Power BI 離線快照或本機網頁呈現]
    E --> H
    G --> H
```

網頁透過 FastAPI 執行情境；Power BI 讀取同邏輯預先計算的快照，沒有模型、Prompt、認證金鑰或資料庫寫回。歷史總分保留；新增三來源整合評分供主畫面洽詢排序，與原歷史分數分列。

公開來源：synthetic-shared-v2 完整候選池與自行虛構問卷。真人來源：授權本機快照及 SQL 展示表，問卷預設全未知。API 的 source、課號及候選代碼均驗證；不接受 provider、Prompt、SQL 或任意檔案路徑。

模型提供者已移除；舊 chat API 明確回覆 410。Azure 並未部署，本次沒有任何付費模型呼叫。

## 三來源整合排序（2026-12-02）

`POST /api/assistant/integrated` 接受課號、來源及合計為 1 的正權重（預設 history=.6、research=.2、questionnaire=.2）。回傳三構面分數、加權貢獻、整合分數、洽詢名次及缺口。問卷缺答、未同意或研究身分未核對不補零；聯繫許可未確認不列洽詢。Power BI 使用相同 Python 函式的離線輸出，無模型呼叫。
