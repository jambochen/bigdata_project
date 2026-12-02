# 三來源整合洽詢評分

2026-12-02 已完成 Python 共用計分、API、網頁與兩版 Power BI 定義。上方橫條與第一頁候選表使用整合分數；原五構面與研究 A/B 保留作比較。

## 分數、權重與名次

`S = 0.60H + 0.20R + 0.20Q`

- H：原五構面歷史授課證據，0–100。
- R：研究專長與課程內容的 TF-IDF 餘弦相似度乘100，非能力機率。
- Q：接受程度、承接意願與自評準備三構面等權平均。每構面三題完整，才依既有1–5量尺轉為0–100。
- 分項、加權貢獻各保留兩位小數，再加總三項貢獻。分項貢獻可直接重算總分。

**60/20/20 是展示設定，沒有實證或文獻支持其最優性。** 原五構面內部也仍使用既有未校準規則。API 可提供其他三項正權重，合計必須為1；不自動修正錯誤權重，不默默重分配缺失構面的權重。

三項資料完整、同意分析、身分來源可用、具有完整候選池且允許聯繫者才列洽詢名次。明確不同意聯繫或尚未確認者，即使可計數值也不列洽詢。缺資料者不補零、不刪除，明列缺口。同分並列；不硬湊三名。此規則只限制本系統主動洽詢名單，不宣稱不同意聯繫等於不適任。

研究頁身分未核對者須先人工核對。聯繫許可也不是願意承接特定課程；正式聘任資格、排課、負荷及課程特定意願仍須確認。

## 已完成示例

| DEMO101 候選 | H | R | Q | 三項貢獻 | 整合分數 | 洽詢名次 |
| --- | ---: | ---: | ---: | --- | ---: | --- |
| 示例 A | 84.07 | 34.91 | 80.56 | 50.44＋6.98＋16.11 | 73.53 | 1 |
| 示例 C | 47.34 | 6.55 | 72.22 | 28.40＋1.31＋14.44 | 44.15 | 2 |
| 示例 G | 保留 | 保留 | 缺答 | 不補零 | 未完成 | 未列 |
| 示例 B | 保留 | 保留 | 未同意分析 | 不補零 | 未完成 | 未列 |

公開所有資料、研究專長與問卷均自行虛構。真人49筆候選課程明細目前沒有獲授權且可對應的真實問卷，整合分數全未知；不會把公開答案套入真人。原授課歷史仍可查證。

## 如何估計權重

已新增[逐學期 RMSE 校準程式](src/calibrate_integrated_weights.py)，以專家對「課程—教師—學期」的0–100優先洽詢評分作目標。每期使用先前且當時已取得的專家標記，估計三項非負、合計為1的權重；不設截距，分數維持0–100，再測試下一期。評估單位為一筆課程教師評分；整體RMSE按所有測試平方誤差合併計算。

這是**以平均平方誤差估計權重，再用外層滾動測試RMSE評估**；RMSE本身不會產生資料標記。特徵與標記取得時間均檢查，不能用當前問卷、當前研究頁回填過去。若日後加入超參數選擇，需在每個訓練期間內再作內層時間驗證，外層測試不能參與選擇。

目前尚無真實專家標記，只有[純合成流程驗證結果](evaluation/integrated_weight_calibration_demo/README.md)與[待填模板](public_demo/calibration/expert_rating_template.json)。合成估計權重不會部署；目前Power BI依然使用明列未校準的60/20/20。合成結果不是研究有效性的證據，也不冒稱已有專家參與。

## 重跑

```powershell
uv sync --locked
uv run --locked python src/build_calibration_demo.py
uv run --locked python src/calibrate_integrated_weights.py '<真實專家標記JSON路徑>'
uv run --locked python src/powerbi_scenarios.py
uv run --locked python -m unittest backend.test_integrated_scoring
```

`POST /api/assistant/integrated` 使用同一計分函式；公開Power BI是離線快照，須以Desktop重新整理、另存PBIX。研究A/B試驗權重選單只影響舊A/B區塊，不改主整合評分的20%研究權重。

## 限制與參考

原139案例的教師人選回測沒有三來源歷史資料，因此不能宣稱已驗證本整合模型。問卷未驗證信效度，研究專長可能與相關授課重複計分。專家評分也須固定評閱準則、保留多位評閱者的一致性並避免先展示系統總分。

- [scikit-learn：TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)：依時間保留未來測試資料；本程式按完整學期切分，不按資料列隨機切分。
- [scikit-learn：RMSE](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.root_mean_squared_error.html)：連續目標的平方根均方誤差。
- [SciPy：SLSQP](https://docs.scipy.org/doc/scipy/reference/optimize.minimize-slsqp.html)：用於非負與總和等式限制下的最小平方最佳化。
