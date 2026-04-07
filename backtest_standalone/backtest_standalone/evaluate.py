"""Shared evaluation for all strategies."""

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, brier_score_loss


def compute_ece(y_true, y_prob, n_bins=10):
    bins = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (y_prob >= bins[i]) & (y_prob < bins[i + 1])
        if mask.sum() == 0:
            continue
        ece += mask.sum() / len(y_true) * abs(y_true[mask].mean() - y_prob[mask].mean())
    return ece


def evaluate(df, pred_col="pred_prob", target_col="is_profitable", label="Model"):
    """Full evaluation: AUC, quintiles, per-coin, weekly, baseline comparison."""
    y_true = df[target_col].values
    y_prob = df[pred_col].values

    auc = roc_auc_score(y_true, y_prob)
    brier = brier_score_loss(y_true, y_prob)
    ece = compute_ece(y_true, y_prob)

    print(f"\n{'='*70}")
    print(f"  {label}")
    print(f"{'='*70}")
    print(f"  AUC={auc:.4f}  Brier={brier:.4f}  ECE={ece:.4f}  N={len(df):,}  base={y_true.mean():.3f}")

    # Quintiles
    tmp = df.copy()
    tmp["q"] = pd.qcut(tmp[pred_col], 5, labels=["Q1(low)", "Q2", "Q3", "Q4", "Q5(high)"])

    quintile_metrics = {}

    print(f"\n  {'Quintile':>10s}  {'N':>5s}  {'WR':>5s}  {'ROI':>7s}  {'PnL':>9s}")
    for q in ["Q1(low)", "Q2", "Q3", "Q4", "Q5(high)"]:
        qdf = tmp[tmp["q"] == q]
        if len(qdf) == 0:
            continue
        wr = qdf["fav_won"].mean() if "fav_won" in qdf else qdf[target_col].mean()
        pnl = qdf["pnl"].sum() if "pnl" in qdf else 0
        roi = pnl / (len(qdf) * 100) * 100
        quintile_metrics[q] = {
            "bets": int(len(qdf)),
            "win_rate": float(wr),
            "roi": float(roi),
            "pnl": float(pnl),
        }
        print(f"  {q:>10s}  {len(qdf):5d}  {wr:4.0%}  {roi:+6.1f}%  ${pnl:+8.0f}")

    q5 = tmp[tmp["q"] == "Q5(high)"]
    q1 = tmp[tmp["q"] == "Q1(low)"]
    q5_roi = q5["pnl"].sum() / (len(q5) * 100) * 100 if len(q5) > 0 else 0
    q1_roi = q1["pnl"].sum() / (len(q1) * 100) * 100 if len(q1) > 0 else 0
    print(f"\n  Q5-Q1 spread: {q5_roi - q1_roi:+.1f}pp")

    # Per-coin
    per_coin = {}
    if "coin" in df.columns:
        print(f"\n  Per-coin AUC:")
        for coin in sorted(df["coin"].unique()):
            cdf = df[df["coin"] == coin]
            if cdf[target_col].nunique() < 2:
                continue
            coin_auc = roc_auc_score(cdf[target_col], cdf[pred_col])
            coin_q5 = cdf.nlargest(len(cdf) // 5, pred_col)
            q5_r = coin_q5["pnl"].sum() / (len(coin_q5) * 100) * 100 if "pnl" in cdf else 0
            per_coin[coin] = {
                "auc": float(coin_auc),
                "q5_roi": float(q5_r),
            }
            print(f"    {coin.upper()}: AUC={coin_auc:.3f}, Q5 ROI={q5_r:+.1f}%")

    # Weekly
    weekly_summary = None
    if "year_week" in df.columns:
        top40 = df.nlargest(int(len(df) * 0.4), pred_col)
        weekly = top40.groupby("year_week")["pnl"].sum()
        pos_wk = (weekly > 0).sum()
        weekly_summary = {
            "positive_weeks": int(pos_wk),
            "total_weeks": int(len(weekly)),
            "avg_pnl": float(weekly.mean()),
            "worst_pnl": float(weekly.min()),
        }
        print(f"\n  Weekly (top 40%): {pos_wk}/{len(weekly)} positive, "
              f"avg=${weekly.mean():+,.0f}, worst=${weekly.min():+,.0f}")

    # Baseline comparison
    base = df[(df["fav_prob"] >= 0.65) & (df["fav_prob"] <= 0.90)]
    base_pnl = base["pnl"].sum() if len(base) > 0 else 0
    base_roi = base_pnl / (len(base) * 100) * 100 if len(base) > 0 else 0
    top20 = df.nlargest(int(len(df) * 0.2), pred_col)
    t20_pnl = top20["pnl"].sum()
    t20_roi = t20_pnl / (len(top20) * 100) * 100
    print(f"\n  Baseline (65-90%): {len(base):,} bets, ROI={base_roi:+.1f}%, P&L=${base_pnl:+,.0f}")
    print(f"  Model top 20%:    {len(top20):,} bets, ROI={t20_roi:+.1f}%, P&L=${t20_pnl:+,.0f}")

    return {
        "auc": float(auc),
        "brier": float(brier),
        "ece": float(ece),
        "q1_roi": float(q1_roi),
        "q5_roi": float(q5_roi),
        "spread": float(q5_roi - q1_roi),
        "top20_bets": int(len(top20)),
        "top20_roi": float(t20_roi),
        "top20_pnl": float(t20_pnl),
        "baseline_bets": int(len(base)),
        "baseline_roi": float(base_roi),
        "baseline_pnl": float(base_pnl),
        "quintiles": quintile_metrics,
        "per_coin": per_coin,
        "weekly_top40": weekly_summary,
    }
