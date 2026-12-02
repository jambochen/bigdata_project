"""Expanding-window RMSE for dated expert scores; demonstration never promoted."""
import argparse
import json
import math
from pathlib import Path
import re

import numpy as np
from scipy.optimize import minimize

ROOT=Path(__file__).resolve().parents[1]
FEATURES=("history_score","research_score","questionnaire_score")
DATES=("history_asof_term","research_asof_term","survey_asof_term")
BASELINES={"fixed_60_20_20":np.array([.6,.2,.2]),"equal_weights":np.ones(3)/3,
           "history_only":np.array([1.,0.,0.])}


def term_order(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{3}[12]",value):
        raise ValueError("學期須為三位民國年加學期，例如 1101。")
    return int(value[:3])*2+int(value[-1])-1


def validate(rows, *, synthetic=False):
    if not rows:raise ValueError("沒有專家標記，不能估計權重。")
    seen=set()
    for row in rows:
        key=tuple(row.get(k) for k in ("term","course_code","candidate_id"))
        if not all(isinstance(k,str) and k for k in key) or key in seen:
            raise ValueError("課程學期與候選鍵須唯一且完整；多位專家請先彙整成一筆平均評分。")
        seen.add(key);period=term_order(row['term'])
        if row.get('source_kind') != ('synthetic_generator' if synthetic else 'actual_expert'):
            raise ValueError("來源必須明確區分真實專家與合成示例，不得混用。")
        for k in FEATURES+('expert_score',):
            v=row.get(k)
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=100:
                raise ValueError(f"{k} 須為有效 0–100，缺資料不可補零。")
        for k in DATES:
            if term_order(row.get(k))>=period:
                raise ValueError("所有特徵須來自測試學期之前的快照，不得用現在問卷回填歷史。")
        if term_order(row.get('label_available_term'))<period:
            raise ValueError("標記可用學期不得早於評閱案例學期。")
        if isinstance(row.get('expert_count'),bool) or not isinstance(row.get('expert_count'),int) or row['expert_count']<1:
            raise ValueError("expert_count 須註明實際彙整的專家數。")
    return rows


def fit_weights(x,y):
    x=np.asarray(x,dtype=float)/100;y=np.asarray(y,dtype=float)/100
    objective=lambda w:np.mean((x@w-y)**2)
    jac=lambda w:2*x.T@(x@w-y)/len(y)
    fit=minimize(objective,np.ones(3)/3,jac=jac,bounds=[(0,1)]*3,
        constraints={'type':'eq','fun':lambda w:w.sum()-1,'jac':lambda w:np.ones(3)},
        method='SLSQP',options={'ftol':1e-13,'maxiter':1000})
    if not fit.success:raise ValueError('權重最佳化失敗：'+fit.message)
    w=np.maximum(fit.x,0);w=w/w.sum()
    return w,int(np.linalg.matrix_rank(x[:,:2]-x[:,[2]]))


def metrics(truth,prediction):
    error=np.asarray(prediction)-np.asarray(truth)
    return {'n':len(error),'rmse':float(np.sqrt(np.mean(error**2))),
            'mae':float(np.mean(np.abs(error))),'sse':float(np.sum(error**2)),
            'absolute_error_sum':float(np.sum(np.abs(error)))}


def evaluate(rows, *, warmup_terms=3,min_training_rows=6):
    periods=sorted({r['term'] for r in rows},key=term_order);folds=[];predictions=[]
    for period in periods[warmup_terms:]:
        train=[r for r in rows if term_order(r['term'])<term_order(period)
               and term_order(r['label_available_term'])<term_order(period)]
        test=[r for r in rows if r['term']==period]
        if len(train)<min_training_rows:continue
        x=np.array([[r[k] for k in FEATURES] for r in train]);y=np.array([r['expert_score'] for r in train])
        weights,rank=fit_weights(x,y)
        z=np.array([[r[k] for k in FEATURES] for r in test]);truth=np.array([r['expert_score'] for r in test])
        methods={name:z@w for name,w in BASELINES.items()}
        methods['learned_simplex']=z@weights;methods['training_mean']=np.repeat(y.mean(),len(test))
        fold={'test_term':period,'train_end':max((r['term'] for r in train),key=term_order),
            'latest_training_label_available':max((r['label_available_term'] for r in train),key=term_order),
            'training_rows':len(train),'test_rows':len(test),'weights':dict(zip(FEATURES,weights.tolist())),
            'identifiable_contrast_rank':rank,'metrics':{k:metrics(truth,v) for k,v in methods.items()}}
        folds.append(fold)
        for i,row in enumerate(test):predictions.append({'term':period,'course_code':row['course_code'],
            'candidate_id':row['candidate_id'],'expert_score':row['expert_score'],
            'predictions':{k:float(v[i]) for k,v in methods.items()}})
    if not folds:raise ValueError('沒有足夠的先前專家標記可作外層測試；保留未校準狀態。')
    aggregate={}
    for method in folds[0]['metrics']:
        n=sum(f['metrics'][method]['n'] for f in folds)
        aggregate[method]={'n':n,'rmse':math.sqrt(sum(f['metrics'][method]['sse'] for f in folds)/n),
            'mae':sum(f['metrics'][method]['absolute_error_sum'] for f in folds)/n}
    return {'fold_count':len(folds),'test_rows':len(predictions),'metrics':aggregate,'folds':folds,
            'next_step':'不自動取最後一期或表現最佳一期權重作正式權重；須保留後續新案例外部驗證。'},predictions


def run(input_path,destination,*,synthetic=False):
    rows=validate(json.loads(Path(input_path).read_text(encoding='utf-8')),synthetic=synthetic)
    summary,predictions=evaluate(rows)
    summary.update(source_kind='synthetic_generator' if synthetic else 'actual_expert',
        feature_names=FEATURES,model='nonnegative least squares with weights summing to one; no intercept',
        labels='0–100 expert shortlisting ratings, not observed assignment or teaching quality',
        weights_deployed=False,synthetic=synthetic,
        limitations=['合成示例只驗證程式流程，不代表真實專家判斷或 EMI 效果。' if synthetic else '結果取決於專家評分定義、樣本與一致性。',
            '逐期只使用當時已可用的標記；所有三種特徵須在案例學期以前已存在。',
            '權重受三構面共線性影響；contrast rank 小於 2 時無法唯一辨識。',
            '單一學期的訓練與測試樣本可能相關，尚未提供泛化優勢的顯著性結論。'])
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    (destination/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    private=ROOT/'outputs/weight_calibration'/('synthetic' if synthetic else 'actual');private.mkdir(parents=True,exist_ok=True)
    (private/'predictions.json').write_text(json.dumps(predictions,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('input',type=Path);parser.add_argument('--output',type=Path,default=ROOT/'outputs/weight_calibration')
    parser.add_argument('--synthetic-demo',action='store_true');args=parser.parse_args()
    s=run(args.input,args.output,synthetic=args.synthetic_demo)
    print(json.dumps({'fold_count':s['fold_count'],'test_rows':s['test_rows'],'metrics':s['metrics'],'synthetic':s['synthetic']},ensure_ascii=False))
