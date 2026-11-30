import unittest
import pandas as pd
from rolling_teacher_backtest import evaluate, metrics, paired_interval
from recommend_teachers import TERMS


def small_history():
    rows=[]
    for i,term in enumerate(TERMS[:7]):
        for code,name in [('CE1001','計算機概論'),('CE1002','計算機程式')]:
            rows.append({'offering_id':f'{term}-{code}','term_code':term,'course_code':code,'course_name':name,
                         'department_name':'資訊工程學系','course_attribute':'必修','degree_level':'學士班',
                         'teaching_language_raw':'英語' if i>3 else '國語', 'formal_emi_status':'unknown',
                         'instructor_name':'教師甲' if i%2 else '教師乙'})
    return pd.DataFrame(rows)


class RollingTests(unittest.TestCase):
    def test_metrics_keep_unseen_teacher_as_failure_and_multiple_positives(self):
        m=metrics(['A','B','C'],{'B','Z'})
        self.assertEqual(m,{'hit1':0,'hit3':1,'recall3':.5,'mrr':.5})
        self.assertEqual(metrics(['A'],{'new'})['hit3'],0)

    def test_future_changes_do_not_change_earlier_predictions(self):
        data=small_history();one,folds,_=evaluate(data,4)
        changed=data.copy();changed.loc[changed.term_code.eq(TERMS[6]),'instructor_name']='未來新教師'
        two,_,_=evaluate(changed,4)
        before=lambda rows:[q for q in rows if q['term'] < TERMS[6]]
        self.assertEqual(before(one),before(two))
        self.assertTrue(all(f['train_end'] < f['test_term'] for f in folds))
        self.assertEqual(next(q for q in two if q['term']==TERMS[6])['in_pool_actual'],0)

    def test_paired_bootstrap_identical_methods_has_zero_difference(self):
        q=[{'course':str(i%3),'methods':{'a':{'hit1':i%2},'b':{'hit1':i%2}}} for i in range(9)]
        interval=paired_interval(q,'a','b',iterations=100)
        self.assertEqual(interval['difference'],0)
        self.assertEqual(interval['interval'],[0,0])


if __name__=='__main__':unittest.main()
