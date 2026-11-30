# 完全虛構的兩頁式 EMI 展示

下載 [EMI_Public.pbix](EMI_Public.pbix)，用 Power BI Desktop 開啟即可，不需資料庫、FastAPI 或金鑰。

第一頁選課、查看候選與五構面分數；第二頁點教師橫條，連動「情境一：推薦證據比較」及「情境二：問卷量化」。第二頁加高可向下捲動，保留授課證據、研究專長與 A/B 試驗。

兩邊共用 4 門課、7 位虛構教師、27 筆授課紀錄。問卷也是完全虛構，5 位完整、1 位未同意分析、1 位缺答；題目見上層 QUESTIONNAIRE.md。問卷缺答顯示未知，支援不扣分，不改原授課分數。

已取消詢問 AI、網頁跳轉與模型串接。Power BI 為離線 Import 快照，不會因網頁 API 回覆即時更新。修改 PBIP 後須在 Desktop 重新整理並另存 PBIX；驗收紀錄見 desktop_verification.json。

本版不是替真人改名，不保留真人數值或排序，不可當研究結論。真實報表與資料不在 Git。
