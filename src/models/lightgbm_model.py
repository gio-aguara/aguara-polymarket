import lightgbm as lgb
import polars as pl
from sklearn.metrics import accuracy_score, roc_auc_score

class LightGBMBaseline:
    def __init__(self, params=None):
        self.params = params if params else {
            'objective': 'binary',
            'metric': 'binary_logloss',
            'boosting_type': 'gbdt',
            'learning_rate': 0.05,
            'num_leaves': 31,
            'verbose': -1,
            'random_state': 42
        }
        self.model = None

    def fit(self, X_train: pl.DataFrame, y_train: pl.Series):
        X = X_train.to_pandas()
        y = y_train.to_pandas()
        train_data = lgb.Dataset(X, label=y)
        self.model = lgb.train(self.params, train_data, num_boost_round=100)
        return self

    def predict_proba(self, X_test: pl.DataFrame):
        X = X_test.to_pandas()
        return self.model.predict(X)

    def evaluate(self, X_test: pl.DataFrame, y_test: pl.Series):
        y_pred_prob = self.predict_proba(X_test)
        y_pred = (y_pred_prob > 0.5).astype(int)
        y_true = y_test.to_pandas()
        
        acc = accuracy_score(y_true, y_pred)
        auc = roc_auc_score(y_true, y_pred_prob)
        return {'accuracy': acc, 'roc_auc': auc}
