import copy
import unittest
import numpy as np
from build_calibration_demo import fictional_labels
from calibrate_integrated_weights import validate,evaluate,fit_weights,metrics


class CalibrationTests(unittest.TestCase):
    def test_recovers_known_simplex_weights_without_noise(self):
        x=np.random.default_rng(3).uniform(0,100,(100,3));w=np.array([.2,.3,.5])
        actual,rank=fit_weights(x,x@w)
        np.testing.assert_allclose(actual,w,atol=1e-5);self.assertEqual(rank,2)

    def test_future_labels_cannot_change_earlier_predictions(self):
        rows=fictional_labels();one,_=evaluate(rows);future=rows[-1]['term']
        modified=copy.deepcopy(rows)
        for r in modified:
            if r['term']==future:r['expert_score']=0
        two,_=evaluate(modified)
        self.assertEqual(one['folds'][:-1],two['folds'][:-1])

    def test_delayed_labels_not_in_training(self):
        rows=fictional_labels()
        for r in rows[:12]:r['label_available_term']=rows[-1]['term']
        s,_=evaluate(rows)
        self.assertEqual(s['folds'][0]['training_rows'],24)
        self.assertTrue(all(f['latest_training_label_available']<f['test_term'] for f in s['folds']))

    def test_no_synthetic_or_future_feature_silently_accepted(self):
        rows=fictional_labels()
        with self.assertRaises(ValueError):validate(rows)
        self.assertEqual(len(validate(rows,synthetic=True)),192)
        rows[0]['survey_asof_term']=rows[0]['term']
        with self.assertRaises(ValueError):validate(rows,synthetic=True)

    def test_missing_or_duplicate_targets_rejected(self):
        rows=fictional_labels();rows[0]['expert_score']=None
        with self.assertRaises(ValueError):validate(rows,synthetic=True)
        rows=fictional_labels();rows.append(rows[0].copy())
        with self.assertRaises(ValueError):validate(rows,synthetic=True)

    def test_rmse_has_score_units_and_pooled_definition(self):
        self.assertEqual(metrics([50,50],[47,54])['rmse'],np.sqrt(12.5))
        s,_=evaluate(fictional_labels())
        for method,all_metrics in s['metrics'].items():
            pooled=np.sqrt(sum(f['metrics'][method]['sse'] for f in s['folds'])/sum(f['test_rows'] for f in s['folds']))
            self.assertAlmostEqual(pooled,all_metrics['rmse'])

    def test_collinearity_is_disclosed(self):
        _,rank=fit_weights(np.full((10,3),50.),np.repeat(55.,10))
        self.assertEqual(rank,0)


if __name__=='__main__':unittest.main()
