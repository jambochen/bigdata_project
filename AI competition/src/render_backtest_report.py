"""Render only aggregate backtest statistics; no names or course identities."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "evaluation/rolling_teacher_backtest"


def render():
    s=json.loads((FOLDER/'summary.json').read_text(encoding='utf-8'))
    folds=json.loads((FOLDER/'folds.json').read_text(encoding='utf-8'))
    plt.rcParams.update({'font.family':'Microsoft JhengHei','axes.unicode_minus':False,'svg.fonttype':'none','svg.hashsalt':'rolling-teacher-backtest','font.size':11})
    order=['five_component','logistic','most_recent_same','most_frequent_same']
    m=s['strata']['all']['metrics'];x=np.arange(len(order));width=.35
    fig,ax=plt.subplots(figsize=(9,4.7))
    bars1=ax.bar(x-width/2,[m[k]['hit1']*100 for k in order],width,label='第一名命中率',color='#008d95')
    bars3=ax.bar(x+width/2,[m[k]['hit3']*100 for k in order],width,label='前三名至少命中一人',color='#546e83')
    for bars in [bars1,bars3]:ax.bar_label(bars,fmt='%.1f%%',padding=3,fontsize=10)
    ax.set_xticks(x,[m[k]['label'] for k in order]);ax.set_ylim(0,104);ax.set_ylabel('百分比（%）')
    ax.set_title(f"滾動回測：1071–1151，{s['tasks']} 個課程學期任務")
    ax.legend(loc='lower right');ax.spines[['top','right']].set_visible(False)
    fig.text(.02,.01,'驗證實際授課人選的歷史重現能力；不代表教學品質、資格或意願。',fontsize=10)
    fig.tight_layout(rect=[0,.035,1,1]);fig.savefig(FOLDER/'comparison.svg',metadata={'Date':None}); (ROOT/'tmp/scenario_export').mkdir(parents=True,exist_ok=True); fig.savefig(ROOT/'tmp/scenario_export/backtest_comparison.png',dpi=140); plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4.7))
    for method,color in [('five_component','#008d95'),('logistic','#6a4c93'),('most_recent_same','#546e83')]:
        ax.plot([f['test_term'] for f in folds],[f['metrics'][method]['hit1']*100 for f in folds],marker='o',label=m[method]['label'],color=color)
    ax.set_ylim(0,105);ax.set_ylabel('第一名命中率（%）');ax.set_xlabel('測試學期（每期僅使用先前學期資料）')
    ax.tick_params(axis='x',rotation=45);ax.legend(loc='lower left');ax.spines[['top','right']].set_visible(False)
    ax.set_title('逐學期結果：單期樣本較少，波動不可當作趨勢證據')
    fig.tight_layout();fig.savefig(FOLDER/'timeline.svg',metadata={'Date':None}); fig.savefig(ROOT/'tmp/scenario_export/backtest_timeline.png',dpi=140); plt.close(fig)
    for svg in FOLDER.glob('*.svg'):
        svg.write_text('\n'.join(line.rstrip() for line in svg.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')
    pct=lambda value:f'{value*100:.2f}%'
    table='| 方法 | 第一名命中 | 前三名命中至少一人 | 平均 Recall@3 | MRR |\n| --- | ---: | ---: | ---: | ---: |\n'
    for k in order:
        r=m[k];table+=f"| {r['label']} | {pct(r['hit1'])} | {pct(r['hit3'])} | {pct(r['recall3'])} | {r['mrr']:.4f} |\n"
    ci=s['primary_rule_vs_recent'];lr=s['learned_vs_recent'];eng=s['strata']['english_offerings'];first=s['strata']['first_observed_english']
    text=f'''# 教師推薦逐學期滾動回測

資料來源為獲授權本機開課資料，公開僅保留跨課程彙總統計與圖。姓名、逐課結果、教師對照與原始資料不公開；公開合成 Demo 與本回測的實際資料結果分開。

## 研究問題與目前結論

只看當時已知的歷史紀錄，能否把下一學期實際授課教師排進候選前列？本次測的是**行政授課人選的歷史重現**，不是判定誰更會教或更適合 EMI。

五構面前三名命中 {pct(m['five_component']['hit3'])}，但第一名 {pct(m['five_component']['hit1'])}，低於最近同課基準 {pct(m['most_recent_same']['hit1'])}。邏輯迴歸第一名 {pct(m['logistic']['hit1'])}，目前沒有明確優於基準的證據。不得宣稱「已證明推薦較好」。

## 設計

- 開課範圍 1051–1151。1051–1062 四學期作暖身，1071–1151 共 17 個外層測試學期。
- 每期 training 只含該期之前的正常、明確單一教師紀錄。每期重新建立 TF-IDF、候選與時間尺度；測試教師不進入特徵或候選生成。
- 只預測過去已出現過的資工系學士班必修課。測試單位是「課號 × 學期」，共 {s['tasks']} 任務、{s['distinct_course_count']} 個課號；另有 {s['skipped']['unseen_course_terms']} 個新課程任務因無先前課程定義而未納入，不能解讀為涵蓋所有課程。
- 同課同學期若有多位教師，均為正標記。前三名命中代表至少一位真實教師在前三名；Recall@3 另衡量所有實際教師的覆蓋，避免混淆。
- 固定規則未訓練權重，只更新當時歷史。邏輯迴歸使用五個分項作特徵，標記為過去是否實際授課；每期只以更早的歷史查詢／候選標記訓練，StandardScaler 同樣只在訓練資料擬合。C=1 固定，未使用測試結果調參。
- 所有當期測試先完成預測，才把當期標記加入下一期。最近同課、最常同課為預先指定的簡單基準，只推薦有同課紀錄者，不硬湊三人；另報不使用正式 EMI 分項的敏感度結果。
- 英語子樣本的正標記只計**實際英語班教師**，不把同學期中文平行班教師當作命中。首次英語是資料窗內首次可見，不代表歷史上第一次轉換。
- 目前網頁研究專長與虛構問卷完全排除，以免未來資訊洩漏或把虛構標記當真實訓練資料。

```mermaid
flowchart LR
    A[1051–1062 歷史] --> B[建立候選與訓練排序模型]
    B --> C[預測 1071 實際授課人選]
    C --> D[計算命中率與基準差異]
    D --> E[納入 1071 後再訓練]
    E --> F[測試 1072，逐期至 1151]
```

## 整體結果

{table}

![各方法比較](comparison.svg)

候選生成平均涵蓋 {pct(s['pool_actual_recall'])} 的當期實際教師。候選不到四人的任務中，前三名容易變成整個候選池，因此另檢查候選至少四人的 {s['strata']['pool_at_least_four']['n']} 個任務：五構面前三名命中 {pct(s['strata']['pool_at_least_four']['metrics']['five_component']['hit3'])}。

五構面減最近同課基準的第一名命中差為 {ci['difference']*100:+.2f} 個百分點，按課號叢集的 95% bootstrap 區間 [{ci['interval'][0]*100:.2f}, {ci['interval'][1]*100:.2f}]。邏輯迴歸減同一基準為 {lr['difference']*100:+.2f} 個百分點，區間 [{lr['interval'][0]*100:.2f}, {lr['interval'][1]*100:.2f}]。兩者皆跨零。共 18 個課號叢集、2000 次重抽樣、seed=42；屬探索性不確定性估計，未同時校正學期間共同衝擊或多重比較。

## EMI 使用範圍的限制

英語授課子樣本僅 {eng['n']} 個課程學期。五構面第一名 {pct(eng['metrics']['five_component']['hit1'])}、前三名 {pct(eng['metrics']['five_component']['hit3'])}；最近同課基準分別 {pct(eng['metrics']['most_recent_same']['hit1'])}、{pct(eng['metrics']['most_recent_same']['hit3'])}。一般授課標記訓練的邏輯迴歸在此子樣本第一名 {pct(eng['metrics']['logistic']['hit1'])}，不能把整體高命中率延伸成 EMI 推薦有效。

首次可見英語授課僅 {first['n']} 個任務，五構面前三名命中 {pct(first['metrics']['five_component']['hit3'])}。樣本不足，僅列彙總描述，不據此做權重優劣的推論。排除正式 EMI 分項後，整體命中率未變，尚無證據證明該分項提供額外預測價值。

![逐期第一名命中](timeline.svg)

## 下一步

1. 保留最近同課教師作強基準；不因複雜模型分數較漂亮就取代它。
2. 擴充英語授課與課程轉換案例，取得真實教師意願、資格／排課資料及專家候選比較；目前沒教過的教師不應直接標成不適任。
3. 將研究貢獻先定位為「可追溯候選整理與缺口揭露」，另外用承辦人盲評、查證時間與漏列率驗證實務效益。問卷先做審題與試填，不能用七筆合成回答驗證信效度。
4. 目前資料是事後匯出，無法確認 EMI 註記當時是否已登錄或事後補填；需原始歷史快照才能進一步排除此風險。姓名也尚無人事 ID 核對。

## 重跑

```powershell
uv run --locked python src/rolling_teacher_backtest.py '<授權本機開課 CSV 路徑>'
uv run --locked --extra reports python src/render_backtest_report.py
```

summary.json 與 folds.json 僅彙總結果；逐課指標在被 Git 排除的 outputs/rolling_teacher_backtest/，不公開教師名稱、候選明細或原始檔。
'''
    (FOLDER/'README.md').write_text(text,encoding='utf-8')
    return table


if __name__=='__main__':print(render())
