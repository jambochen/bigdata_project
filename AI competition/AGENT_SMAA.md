# 單門課 Agent 與 SMAA 操作說明

更新：2026-11-30。範圍僅含教師候選、授課證據與排名敏感度，不做跨課、跨學期指派或雙邊配對。

## 1. 已接上的流程

使用者輸入課程 → 後端鎖定資料來源及課號 → 驗證完整候選池 → Agent 呼叫唯讀工具 → Python 計分與 SMAA → 後端組合候選、證據與待確認事項。

- `rank_candidates`：回傳既有五構面基準排序的前三位，不由模型給分。
- `analyze_smaa`：分析完整候選池，回傳第一名／前三名可接受度、平均名次、各名次比例、Pareto 支配關係。
- `get_teacher_evidence`：只接受目前課程的候選 ID，每次最多五筆紀錄。
- LLM 僅能選擇工具順序與查詢候選；其自由文字不直接成為結論。最終分數、引用與限制由後端使用已驗證資料組合。這是受限制的工具型 Agent，不是自由探索整個校務資料庫。
- 每次最多六次工具呼叫，每段模型執行最多四輪；若模型提早停止，最多補問兩次仍缺少的工具，整體模型流程上限 120 秒。失敗回復規則流程，`mode=rules` 和警告如實呈現；不改用付費 API。
- 規則流程不是 LLM Agent。只有 `mode=foundry_local` 且必要工具均已執行，才表示本次完成模型工具呼叫。

課名、大綱或使用者文字均不具有工具授權能力。模型沒有 SQL、shell、任意網址、檔案讀取或修改權重的工具。當期教師資格與意願仍未知；不是正式指派服務，也未完成校方登入或公開網路部署。

## 2. 不用付模型 API 費用的啟動方式

請在本目錄開 PowerShell。先以規則模式確認網頁、證據及 SMAA 都正常：

```powershell
uv sync --locked
$env:EXPLANATION_MODE = 'local'
$env:AGENT_MODE = 'rules'
uv run --locked uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

另一個 PowerShell：

```powershell
cd frontend
npm ci
npm run dev
```

開啟 Vite 顯示的網址，操作「單門課 Agent 與排名穩定性」。這一區固定使用公開合成資料；不會因上方舊版查詢切換資料而改用真實資料。Power BI 仍是另一個報表入口，本次未宣稱 Agent 已嵌入 PBIX。

### 啟用 Microsoft 本機模型

停掉後端，再執行：

```powershell
uv sync --locked --extra agent
$env:EXPLANATION_MODE = 'local'
$env:AGENT_MODE = 'foundry_local'
$env:FOUNDRY_LOCAL_MODEL = 'phi-4-mini'
uv run --locked --extra agent uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

採 Microsoft Agent Framework + Foundry Local 的 Python adapter。初次需下載模型與必要元件，使用本機磁碟、記憶體及 CPU/GPU；無 Azure 訂閱或按 token 的模型 API 費用。本次硬體自動選到 `Phi-4-mini-instruct-generic-cpu:5`，目錄標示約 4,915 MB，已實際完成工具呼叫。下載／載入可能比一般請求久，建議正式展示前先暖機並確認回應中的 `mode`，不要將退回規則模式當成模型驗收成功。

模型支援的工具呼叫能力與硬體效能必須實測；可換成當機 Foundry Local 目錄中支援 function calling 的模型。雲端 Azure SQL、Power BI Service 或其他雲端服務若另行啟用，費用各自計算。

一次 API 驗收（僅合成資料）：

```powershell
uv run --locked --extra agent python src/smoke_agent.py
```

## 3. SMAA 的計算與假設

五構面原上限依序為 30、30、15、15、10 分。先各自除以上限，得到 0–1 的固定指標值，再以每次抽樣的新權重加總、乘 100；避免對已加權分數再次重複加權。全部是「越高代表歷史證據越多」的效益型指標，未衡量教學成效。

基準排序保留 0.30、0.30、0.15、0.15、0.10。SMAA 不直接取代基準推薦，而是檢查它在其他偏好下是否穩定。

| 情境 | Dirichlet 參數 | 用途 |
| --- | --- | --- |
| baseline | 基準權重 × concentration；預設 50 | 探索原權重附近的取捨 |
| uniform | 五個參數皆為 1 | 在權重單純形做廣泛探索；不是每個權重獨立均勻 |
| emi_priority | (0.20, 0.45, 0.15, 0.10, 0.10) × concentration | 展示較重視正式 EMI 的情境 |

預設抽樣 5,000 次、種子 42；API 可用 1,000–20,000 次。同分時平分其占用名次的機率質量，避免候選 ID 影響排名可接受度；畫面基準同分才按 ID 排列。前三名比例提供 Monte Carlo 標準誤，只反映抽樣誤差，不是推薦有效性的信賴區間。

限制：權重分布為明示的展示假設，尚未取得專家偏好；沒有同時模擬分項測量誤差，也未解決同課／英語／正式 EMI 等證據重疊。未知分數、缺少構面或不完整候選池會拒絕分析，不自動補零。原始欄位未知造成既有計分沒有加分，仍只表示未見證據，不能解釋成沒有能力。

**第一名／前三名比例不是適任機率。**候選不超過三人時，所有候選的前三名比例必為 100%，因此仍應看第一名比例、名次分布及證據不足警告。

## 4. 資料邊界與重建

公開 Agent 資料由 `src/build_agent_demo.py` 重新生成，沿用既有正式評分函式，並新增完全虛構的教師 G 及兩筆 DEMO101 紀錄，使其有四位候選，可展示前三名的變動。原公開 PBIX 的六位教師／25 筆紀錄維持原版本；兩者的合成情境不同，不能直接比較數字。

```powershell
uv run --locked python src/build_agent_demo.py
```

產物 `public_demo/agent_cases/` 可以公開。真實來源、`outputs/agent/`、模型快取、帳密與測試日誌不進 Git。

本機真實資料需要完整候選池；舊的前三名快照不適用。使用已授權的開課 CSV：

```powershell
uv run --locked python src/build_demo_case.py '<開課 CSV 路徑>' --course-code CE2005 --full-pool
```

另存 `outputs/agent/CE2005.json`，不覆寫原 `outputs/demo/`。預設候選代碼顯示，不加 `--show-names`。需明確設定 `$env:AGENT_ALLOW_ACTUAL='true'` 才能透過本機 API 指定 `data_source=actual`；不對外開放此入口。此 Agent 路徑只支援 rules／Foundry Local，不會呼叫舊 Azure／Codex 說明服務。

## 5. API 與測試

```powershell
$body = @{ course_code='DEMO101'; message='這門課若改為 EMI，推薦先洽詢誰？'; smaa=@{preset='baseline';samples=5000;seed=42} } | ConvertTo-Json -Depth 4
Invoke-RestMethod 'http://127.0.0.1:8000/api/agent/chat' -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

- `GET /api/agent/status`：目前設定，不代表模型已驗收。
- `POST /api/agent/chat`：單課問答，包含模式、工具紀錄、前三名、證據、完整 SMAA 及限制。
- `POST /api/courses/DEMO101/smaa`：JSON body 為 `samples`、`seed`、`preset`、`concentration`；預設合成來源。

```powershell
uv run --locked python -m unittest backend.test_agent_smaa backend.test_evidence_contract -v
uv run --locked python -m unittest discover -s src -p 'test_public_demo.py' -v
uv run --locked python -m unittest discover -s src -p 'test_agent_demo.py' -v
```

測試涵蓋同分公平性、完整候選池、分項正規化、Pareto 支配、重現性、模型假造文字不進結論、跨候選引用、跨課存取、注入文字不可改分、超量抽樣、模型失敗回復與真實資料預設關閉。模擬模型測試不等於真實 LLM 已完成驗收；真實執行結果另見 STATUS.md。

## 參考資料

- Lahdelma & Salminen (2001), [SMAA-2](https://doi.org/10.1287/opre.49.3.444.11220)。採固定指標、權重不確定的特例。
- Microsoft：[Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/)、[Foundry Local adapter 與工具限制](https://learn.microsoft.com/en-us/agent-framework/integrations/by-component/model-providers/foundry-local)、[本機推論與費用](https://learn.microsoft.com/en-us/azure/foundry-local/what-is-foundry-local)。
