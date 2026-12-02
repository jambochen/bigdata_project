"""Aggregate plots; simulation is explicitly identified in every title."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]


def render():
    folder=ROOT/'evaluation/integrated_weight_calibration_demo'
    s=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    if not s.get('synthetic'):raise ValueError('This renderer is for explicit simulation results only.')
    plt.rcParams.update({'font.family':'Microsoft JhengHei','axes.unicode_minus':False,'svg.fonttype':'none','svg.hashsalt':'integrated-weight-demo'})
    names=['learned_simplex','fixed_60_20_20','equal_weights','history_only','training_mean']
    labels=['逐期估計權重','固定60/20/20','三項等權','只用授課','訓練平均']
    fig,ax=plt.subplots(figsize=(9,4.5))
    bars=ax.bar(labels,[s['metrics'][k]['rmse'] for k in names],color=['#008d95']+['#718293']*4)
    ax.bar_label(bars,fmt='%.2f',padding=3);ax.set_ylim(0,19);ax.set_ylabel('測試RMSE（0–100評分的分數）')
    ax.set_title('純合成流程驗證：13學期、156筆測試，非真實專家評分')
    ax.spines[['top','right']].set_visible(False)
    fig.text(.02,.01,'已知合成生成式 0.45H＋0.20R＋0.35Q＋雜訊；估計值不部署至Power BI。',fontsize=10)
    fig.tight_layout(rect=(0,.035,1,1));fig.savefig(folder/'rmse_comparison.svg',metadata={'Date':None})
    tmp=ROOT/'tmp/integrated_export';tmp.mkdir(parents=True,exist_ok=True);fig.savefig(tmp/'rmse_comparison.png',dpi=125);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4.5))
    for key,label in zip(s['feature_names'],['授課證據','研究專長','問卷']):
        ax.plot([f['test_term'] for f in s['folds']],[f['weights'][key]*100 for f in s['folds']],marker='o',label=label)
    ax.set_ylim(0,100);ax.set_ylabel('訓練期間估計權重（%）');ax.set_xlabel('下一期測試學期')
    ax.set_title('純合成資料：每一期重新估權重，未套用到正式排名');ax.tick_params(axis='x',rotation=45);ax.legend()
    ax.spines[['top','right']].set_visible(False);fig.tight_layout();fig.savefig(folder/'rolling_weights.svg',metadata={'Date':None})
    fig.savefig(tmp/'rolling_weights.png',dpi=125);plt.close(fig)
    for p in folder.glob('*.svg'):p.write_text('\n'.join(l.rstrip() for l in p.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')


if __name__=='__main__':render()
