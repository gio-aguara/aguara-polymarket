import sys
import os
import polars as pl
from walk_forward import walk_forward_split
from lightgbm_model import LightGBMBaseline
from xgboost_model import XGBoostBaseline
from sklearn_gbt_model import SklearnGBTBaseline

def main():
    print("Loading 15m data...")
    df_15m = pl.read_parquet("backtest_standalone/backtest_standalone/data/features_15m.parquet")
    
    print("Loading 5m data...")
    df_5m = pl.read_parquet("backtest_standalone/backtest_standalone/data/features_5m.parquet")
    
    # 15m markets uses 2025-12 to 2026-02 for train, 2026-03 for test
    train_months_15m = ['2025-12', '2026-01', '2026-02']
    test_month_15m = '2026-03'
    
    # 5m markets uses 2026-02 for train, 2026-03 for test
    train_months_5m = ['2026-02']
    test_month_5m = '2026-03'
    
    # Target variable and features
    target_col = 'up_won' # Boolean, cast to int
    
    exclude_cols = ['slug', 'coin', 'start_ts', 'up_won', 'is_profitable', 'date', 'month', 'year_week', 'vol_group', 'fav_is_up', 'fav_won']
    
    results = {}
    
    for label, df, train_months, test_month in [
        ("15m", df_15m, train_months_15m, test_month_15m),
        ("5m", df_5m, train_months_5m, test_month_5m)
    ]:
        print(f"\n--- Processing {label} markets ---")
        splits = list(walk_forward_split(df, train_months, test_month))
        train_df, test_df = splits[0]
        
        y_train = train_df[target_col].cast(pl.Int32)
        X_train = train_df.drop(exclude_cols)
        
        y_test = test_df[target_col].cast(pl.Int32)
        X_test = test_df.drop(exclude_cols)
        
        print(f"Train shape: {X_train.shape}, Test shape: {X_test.shape}")
        
        models = {
            "LightGBM": LightGBMBaseline(),
            "XGBoost": XGBoostBaseline(),
            "SklearnGBT": SklearnGBTBaseline()
        }
        
        results[label] = {}
        
        for name, model in models.items():
            print(f"Training {name}...")
            model.fit(X_train, y_train)
            metrics = model.evaluate(X_test, y_test)
            print(f"{name} Results: {metrics}")
            results[label][name] = metrics

    print("\n\n--- SUMMARY FOR REPORT ---")
    for label, res in results.items():
        print(f"### {label} Markets")
        for name, metrics in res.items():
            print(f"- **{name}**: Accuracy: {metrics['accuracy']:.4f}, ROC AUC: {metrics['roc_auc']:.4f}")

if __name__ == "__main__":
    # Change working dir to src/models to import easily
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    # But files are loaded relative to workspace root, so fix paths:
    os.chdir("../..") 
    sys.path.append("src/models")
    main()
