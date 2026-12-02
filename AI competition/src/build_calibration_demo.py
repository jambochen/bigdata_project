"""Fictional raters, not actual experts: verify a rolling calibration pipeline."""
import json
from pathlib import Path
import numpy as np
from calibrate_integrated_weights import run, ROOT
from recommend_teachers import TERMS


def fictional_labels(seed=20261202):
    rng=np.random.default_rng(seed);rows=[]
    for i,term in enumerate(TERMS[4:-1],4):
        for course in ('DEMO101','DEMO201','DEMO301'):
            offset=float(rng.normal(0,2))
            for candidate in 'ACDE':
                scores=np.round(rng.uniform(20,95,3),2)
                # Explicit artificial data-generating equation, not a real expert.
                label=float(np.clip(scores@np.array([.45,.20,.35])+offset+rng.normal(0,5),0,100))
                rows.append({'term':term,'course_code':course,'candidate_id':'PUBLIC-T'+candidate,
                    **dict(zip(('history_score','research_score','questionnaire_score'),scores.tolist())),
                    **{k:TERMS[i-1] for k in ('history_asof_term','research_asof_term','survey_asof_term')},
                    'label_available_term':term,'expert_score':round(label,2),'expert_count':1,
                    'source_kind':'synthetic_generator'})
    return rows


def build():
    folder=ROOT/'public_demo/calibration';folder.mkdir(parents=True,exist_ok=True)
    p=folder/'fictional_ratings.json';p.write_text(json.dumps(fictional_labels(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    output=ROOT/'evaluation/integrated_weight_calibration_demo';s=run(p,output,synthetic=True)
    s['synthetic_generation']={'seed':20261202,'equation':'0.45 H + 0.20 R + 0.35 Q + course-term N(0,2) + individual N(0,5), clipped 0–100',
        'real_experts':0,'note':'故意建立可辨識的合成關係以測試估計流程；不得宣稱估出真實適任權重。'}
    (output/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    template={k:None for k in fictional_labels()[0]};template.update(source_kind='actual_expert')
    # Blank template cannot be mistaken for filled-in scores.
    (folder/'expert_rating_template.json').write_text(json.dumps([template],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='| 方法 | 外層測試 RMSE | MAE |\n| --- | ---: | ---: |\n'
    labels={'learned_simplex':'逐期估計非負權重','fixed_60_20_20':'固定60/20/20','equal_weights':'三項等權','history_only':'只用授課原分','training_mean':'訓練期評分平均'}
    for name in labels:
        m=s['metrics'][name];table+=f"| {labels[name]} | {m['rmse']:.3f} | {m['mae']:.3f} |\n"
    text=f'''# 三來源權重滾動 RMSE：純合成流程驗證

**這裡沒有真人專家評分，不能作為正式權重依據。** 三來源資料與評分全部由程式生成，亦不是公開 Power BI 的當前問卷紀錄。測的是能否從已知人工設定的關係估回權重，未把任何結果套到 Power BI。

共 192 筆合成課程教師案例、16 學期；前三學期暖身，{s['fold_count']} 個外層測試學期、{s['test_rows']} 筆測試案例。每期只用先前學期且當時已可取得標記的資料。以三構面非負且合計為1的加權平均，最小化訓練 MSE；外層逐期報 RMSE、MAE。

{table}

RMSE 單位為 0–100 評分的分數，越低表示更接近該模擬目標；不是命中率或適任率。整體 RMSE 先加總各期平方誤差再除以所有測試筆數，沒有直接平均各期 RMSE。

合成生成式為 `0.45H + 0.20R + 0.35Q + 課程學期雜訊 + 個別雜訊`；種子20261202。這是已知生成規則的數值測試，不是外部專家驗證。

![純合成RMSE比較](rmse_comparison.svg)

![逐期估計權重](rolling_weights.svg)

## 下一步與真實資料

取得專家對「課程—教師—學期」的0–100優先洽詢評分，以及三項特徵在該學期以前的歷史快照。專家先看原始證據，不顯示系統總分；多位專家先依預先指定規則彙整，並保存評閱一致性。現在的問卷是合成、研究網頁是目前快照，不能回填過去。

目前保留 Power BI 的未校準展示權重60/20/20；估計程式不會自動覆寫報表或後端。真實校準開始前，須固定評分定義、資料期間、評分者與測試方式，再保留未來新案例驗證。

## 重跑

```powershell
uv run --locked python src/build_calibration_demo.py
# 真實資料須放在授權本機；不加 --synthetic-demo
uv run --locked python src/calibrate_integrated_weights.py '<已填專家標記JSON路徑>'
```

空白模板：`public_demo/calibration/expert_rating_template.json`。每筆須有三項0–100特徵、各自快照學期、專家評分、彙整人數與標記可用學期。缺資料會拒絕估計，沒有自動補零。

圖表重建：`uv run --locked --extra reports python src/render_weight_calibration.py`。
'''
    (output/'README.md').write_text(text,encoding='utf-8')
    return s


if __name__=='__main__':
    s=build();print(json.dumps({'synthetic':True,'folds':s['fold_count'],'test_rows':s['test_rows'],'metrics':s['metrics']},ensure_ascii=False))
