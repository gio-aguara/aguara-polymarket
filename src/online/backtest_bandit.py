import sys
import os
import polars as pl
import xgboost as xgb
import numpy as np
from bandit_selector import BanditSelector

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from backtest_standalone.backtest_standalone.config import FEATURE_COLS

def main():
    print("Loading 5m data for all coins...")
    df = pl.read_parquet("backtest_standalone/backtest_standalone/data/features_5m.parquet")
    
    # Expand to all coins is implicitly done by not filtering by coin
    
    # 5m markets uses 2026-02 for train, 2026-03 for test
    train_df = df.filter(pl.col("month") == "2026-02")
    test_df = df.filter(pl.col("month") == "2026-03").sort("start_ts")
    
    target_col = 'is_profitable'
    
    # Prepare training data
    # Fill nulls as XGBoost can handle them but Sklearn API needs them handled or we use native xgb
    X_train = train_df.select(FEATURE_COLS).to_pandas()
    y_train = train_df[target_col].to_pandas()
    
    print(f"Training XGBoost on {len(X_train)} samples...")
    model = xgb.XGBClassifier(
        objective='binary:logistic',
        eval_metric='logloss',
        learning_rate=0.05,
        max_depth=6,
        random_state=42,
        n_estimators=100
    )
    model.fit(X_train, y_train)
    
    # Prepare testing data
    X_test = test_df.select(FEATURE_COLS).to_pandas()
    y_test = test_df[target_col].to_pandas()
    
    print("Predicting test set...")
    # Get probability of is_profitable == 1
    probs = model.predict_proba(X_test)[:, 1]
    
    # Evaluate bandit vs fixed threshold
    print("\n--- Simulating Bandit vs Fixed Threshold ---")
    
    # Fixed threshold simulation
    fixed_threshold = 0.5
    fixed_bets = 0
    fixed_hits = 0
    
    for i in range(len(probs)):
        if probs[i] > fixed_threshold:
            fixed_bets += 1
            if y_test.iloc[i] == 1:
                fixed_hits += 1
                
    fixed_win_rate = fixed_hits / fixed_bets if fixed_bets > 0 else 0
    print(f"Fixed Threshold (> {fixed_threshold}): Bets={fixed_bets}, Hits={fixed_hits}, Win Rate={fixed_win_rate:.4f}")
    
    # Bandit simulation
    bandit = BanditSelector(n_tiers=10, min_prob=0.3, max_prob=0.8, threshold=0.5)
    bandit_bets = 0
    bandit_hits = 0
    
    for i in range(len(probs)):
        prob = probs[i]
        
        # Decide whether to bet using Thompson Sampling
        if bandit.should_bet(prob):
            bandit_bets += 1
            reward = int(y_test.iloc[i])
            if reward == 1:
                bandit_hits += 1
            
            # Update bandit with outcome
            bandit.update(prob, reward)
            
    bandit_win_rate = bandit_hits / bandit_bets if bandit_bets > 0 else 0
    print(f"Bandit Selector: Bets={bandit_bets}, Hits={bandit_hits}, Win Rate={bandit_win_rate:.4f}")
    
    print("\n--- Bandit Tiers Stats ---")
    stats = bandit.get_stats()
    for stat in stats:
        print(f"Tier {stat['range']}: Trials={stat['trials']}, Win Rate={stat['win_rate']:.4f} (Alpha={stat['alpha']:.1f}, Beta={stat['beta']:.1f})")

if __name__ == "__main__":
    main()
