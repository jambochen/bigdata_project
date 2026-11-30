# SQL Server → Power BI 本機展示

## 目前已建立

- SQL Server：`.\SQLEXPRESS`，Windows 驗證。
- 資料庫：`EMI_Demo`；SSMS 是管理此資料庫的工具。
- 資料表：`pbi.Courses`（19）、`pbi.Candidates`（49）、`pbi.Evidence`（1,622）。
- 主鍵與外鍵：課程 → 課程候選 → 候選證據。
- Power BI：`outputs/powerbi_hiring_style/EMI.pbip`，模型使用 `Sql.Database`，採 Import 模式。重新整理才取得 SQL Server 最新內容。舊版展示目錄已清理，中繼資料改放 `tmp/powerbi_build/`。

此步只匯入推薦展示所需資料，沒有遷移所有學生資料、刪除 MySQL 或變更現有網頁後端的 JSON 快照來源。資料全留本機。

## 開啟

1. SSMS 連線伺服器 `.\SQLEXPRESS`，選 Windows 驗證，展開 EMI_Demo → Tables → pbi。
2. 在 Power BI Desktop 開啟 `outputs/powerbi_hiring_style/EMI.pbip`，按重新整理。
3. 若提示資料來源驗證，選 Windows／目前使用者；伺服器 `.\SQLEXPRESS`，資料庫 `EMI_Demo`。
4. 本機 Express 可能使用自簽憑證；若出現憑證問題，不要直接改成公開網路無加密。需針對本機受信任伺服器配置驗證，或安裝受信任憑證。
5. 選 CE2005、切至第二頁，點選教師橫條，檢查說明與證據是否連動。

SSMS 範例查詢由匯入器產生在本機 `tmp/powerbi_build/base/SSMS_檢查.sql`。兩頁式本機報表曾於 2026-11-25 驗證重新整理、跨頁篩選與證據連動；本次清理保留該報表，不重新匯入或變更 SQL 資料。

## 更新資料

先重建真實快照，再依序執行：

    uv run --locked python src/build_powerbi_demo.py
    uv run --locked python src/load_powerbi_sqlserver.py
    uv run --locked python src/style_powerbi_demo.py
    uv run --locked python src/build_powerbi_two_pages.py
    uv run --locked python src/build_powerbi_hiring_style.py

最後開啟 `outputs/powerbi_hiring_style/EMI.pbip`，在 Power BI 按重新整理。第一步在暫存目錄建立 CSV 版模型，第二步才切成 SQL Server 模型，再產生新版兩頁版面；五步須依序執行。

`style_powerbi_demo.py` 與 `build_powerbi_two_pages.py` 保留為新版建置依賴，不再提供舊版展示入口。手調新版版面前請另存工作副本，避免重建覆寫。公開合成版則使用 `public_demo/`，不依賴本機 SQL Server。

匯入器只在 EMI_Demo 的 pbi schema 中，以交易重建三張專用展示表；不要在這三張表中存其他業務資料。Windows 驗證不需在程式內保存密碼。生成的 SQL、CSV 與中繼模型位於被 Git 忽略的 tmp/；本機報表仍在被 Git 忽略的 outputs/。

官方連線說明：https://learn.microsoft.com/en-us/power-query/connectors/sql-server
