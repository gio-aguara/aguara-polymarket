import xgboost as xgb
import polars as pl
from sklearn.metrics import accuracy_score, roc_auc_score

class XGBoostBaseline:
    def __init__(self, params=None):
        self.params = params if params else {
            'objective': 'binary:logistic',
            'eval_metric': 'logloss',
            'learning_rate': 0.05,
            'max_depth': 6,
            'random_state': 42
        }
        self.model = None

    def fit(self, X_train: pl.DataFrame, y_train: pl.Series):
        X = X_train.to_pandas()
        y = y_train.to_pandas()
        self.model = xgb.XGBClassifier(**self.params, n_estimators=100)
        self.model.fit(X, y)
        return self

    def predict_proba(self, X_test: pl.DataFrame):
        X = X_test.to_pandas()
        return self.model.predict_proba(X)[:, 1]

    def evaluate(self, X_test: pl.DataFrame, y_test: pl.Series):
        y_pred_prob = self.predict_proba(X_test)
        y_pred = (y_pred_prob > 0.5).astype(int)
        y_true = y_test.to_pandas()
        
        acc = accuracy_score(y_true, y_pred)
        auc = roc_auc_score(y_true, y_pred_prob)
        return {'accuracy': acc, 'roc_auc': auc}
