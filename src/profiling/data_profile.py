"""
Data profiling script for Aguara project raw Polymarket data.
Produces a comprehensive Markdown report covering schema, counts,
time ranges, metadata, pre-built features, and data quality.
"""

import os
import re
import sys
import time
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone

import polars as pl

# Fix Windows console encoding
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── paths ────────────────────────────────────────────────────────────────────
DATA_DIR = Path(r"C:\Users\giuli\Desktop\aguara\backtest_standalone\backtest_standalone\data")
RAW_DIR = DATA_DIR / "raw"
REPORT_PATH = Path(r"C:\Users\giuli\Desktop\aguara\reports\data_profile.md")

MONTHS = sorted(os.listdir(RAW_DIR))  # e.g. ['2025-12', '2026-01', ...]
DATA_TYPES = ["trades", "quotes"]

# regex to parse filename: coin-updown-duration-timestamp_Side.parquet
FILE_RE = re.compile(r"^(\w+)-updown-(\d+m)-(\d+)_(Up|Down)\.parquet$")

lines: list[str] = []  # accumulate report lines


def emit(*args: str) -> None:
    line = " ".join(args)
    lines.append(line)
    print(line)


def section(title: str) -> None:
    emit("")
    emit(f"## {title}")
    emit("")


# ═════════════════════════════════════════════════════════════════════════════
# 1. SCHEMA — read one sample trade and quote file
# ═════════════════════════════════════════════════════════════════════════════
section("1. Schema")

for dtype in DATA_TYPES:
    sample_dir = RAW_DIR / MONTHS[0] / dtype
    sample_file = next(sample_dir.iterdir())
    df = pl.read_parquet(sample_file)
    emit(f"### {dtype.capitalize()} schema (`{sample_file.name}`)")
    emit("")
    emit("| Column | Dtype |")
    emit("|--------|-------|")
    for col, dt in zip(df.columns, df.dtypes):
        emit(f"| `{col}` | `{dt}` |")
    emit("")
    emit(f"Sample rows: {len(df)}")
    emit("")
    # Show first 3 rows as context
    emit("First 3 rows:")
    emit("")
    emit("```")
    emit(str(df.head(3)))
    emit("```")
    emit("")

# ═════════════════════════════════════════════════════════════════════════════
# 2. FILE COUNTS — per month × coin × duration × data_type
# ═════════════════════════════════════════════════════════════════════════════
section("2. File counts")

total_files = 0
count_table: list[dict] = []  # for a summary table

for month in MONTHS:
    for dtype in DATA_TYPES:
        d = RAW_DIR / month / dtype
        if not d.exists():
            continue
        filenames = os.listdir(d)
        # parse filenames into (coin, duration) buckets
        buckets: dict[tuple[str, str], int] = defaultdict(int)
        unparsed = 0
        for fn in filenames:
            m = FILE_RE.match(fn)
            if m:
                coin, dur = m.group(1), m.group(2)
                buckets[(coin, dur)] += 1
            else:
                unparsed += 1
        for (coin, dur), cnt in sorted(buckets.items()):
            count_table.append({
                "month": month, "type": dtype, "coin": coin,
                "duration": dur, "files": cnt
            })
            total_files += cnt
        if unparsed:
            emit(f"  WARNING: {unparsed} unparseable filenames in {month}/{dtype}")

# Print as a compact table
emit(f"**Total raw parquet files: {total_files:,}**")
emit("")
emit("| Month | Type | Coin | Duration | Files |")
emit("|-------|------|------|----------|------:|")
for r in count_table:
    emit(f"| {r['month']} | {r['type']} | {r['coin']} | {r['duration']} | {r['files']:,} |")
emit("")

# ═════════════════════════════════════════════════════════════════════════════
# 3. ROW COUNTS & TIME RANGES — sample-based
# ═════════════════════════════════════════════════════════════════════════════
section("3. Row counts and time ranges (sampled)")

emit("Strategy: for each month, read ALL files for **btc-15m trades** (the")
emit("primary coin/duration), plus spot-check one other coin. Report total")
emit("rows, min/max timestamps, avg rows per file.")
emit("")

for month in MONTHS:
    emit(f"### {month}")
    trades_dir = RAW_DIR / month / "trades"
    quotes_dir = RAW_DIR / month / "quotes"

    for dtype, d in [("trades", trades_dir), ("quotes", quotes_dir)]:
        # btc-15m files
        btc_15m = [f for f in os.listdir(d) if f.startswith("btc-updown-15m-")]
        if not btc_15m:
            emit(f"  No btc-15m {dtype} files.")
            continue

        total_rows = 0
        empty_count = 0
        all_ts_min = None
        all_ts_max = None

        for fn in btc_15m:
            fp = d / fn
            try:
                df = pl.read_parquet(fp)
            except Exception as e:
                emit(f"  ERROR reading {fn}: {e}")
                continue
            nrows = len(df)
            total_rows += nrows
            if nrows == 0:
                empty_count += 1
                continue

            # look for timestamp column
            ts_col = None
            for candidate in ["timestamp", "time", "ts", "match_time", "created_at"]:
                if candidate in df.columns:
                    ts_col = candidate
                    break
            if ts_col is None:
                # try first column
                ts_col = df.columns[0]

            col_dtype = df[ts_col].dtype
            if col_dtype in (pl.Datetime, pl.Date):
                ts_min = df[ts_col].min()
                ts_max = df[ts_col].max()
            elif col_dtype in (pl.Int64, pl.UInt64, pl.Float64, pl.Int32, pl.UInt32):
                ts_min = df[ts_col].min()
                ts_max = df[ts_col].max()
            else:
                ts_min = ts_max = None

            if ts_min is not None:
                if all_ts_min is None or ts_min < all_ts_min:
                    all_ts_min = ts_min
                if all_ts_max is None or ts_max > all_ts_max:
                    all_ts_max = ts_max

        avg_rows = total_rows / max(len(btc_15m), 1)
        emit(f"  **btc-15m {dtype}**: {len(btc_15m):,} files, "
             f"{total_rows:,} total rows, "
             f"avg {avg_rows:.1f} rows/file, "
             f"{empty_count} empty files")
        if all_ts_min is not None:
            # try converting unix timestamps
            try:
                t_min = datetime.fromtimestamp(int(all_ts_min), tz=timezone.utc)
                t_max = datetime.fromtimestamp(int(all_ts_max), tz=timezone.utc)
                emit(f"  Timestamp range: {t_min.isoformat()} .. {t_max.isoformat()}")
            except Exception:
                emit(f"  Timestamp range: {all_ts_min} .. {all_ts_max}")
        emit("")

# ═════════════════════════════════════════════════════════════════════════════
# 4. MARKETS METADATA
# ═════════════════════════════════════════════════════════════════════════════
section("4. Markets metadata")

meta_path = DATA_DIR / "markets_metadata.parquet"
if meta_path.exists():
    meta = pl.read_parquet(meta_path)
    emit(f"Rows: {len(meta):,}")
    emit("")
    emit("| Column | Dtype |")
    emit("|--------|-------|")
    for col, dt in zip(meta.columns, meta.dtypes):
        emit(f"| `{col}` | `{dt}` |")
    emit("")

    # unique event slugs
    slug_col = None
    for c in ["event_slug", "slug", "question_id", "condition_id", "market_slug"]:
        if c in meta.columns:
            slug_col = c
            break
    if slug_col:
        n_unique = meta[slug_col].n_unique()
        emit(f"Unique `{slug_col}` values: {n_unique:,}")
        emit("")

    # result distribution
    for c in ["result", "outcome", "resolved", "winner"]:
        if c in meta.columns:
            emit(f"**`{c}` distribution:**")
            emit("")
            vc = meta.group_by(c).len().sort("len", descending=True)
            emit("```")
            emit(str(vc))
            emit("```")
            emit("")

    # show sample rows
    emit("Sample rows (first 5):")
    emit("")
    emit("```")
    emit(str(meta.head(5)))
    emit("```")
    emit("")

    # null counts
    emit("**Null counts:**")
    emit("")
    null_counts = {col: meta[col].null_count() for col in meta.columns}
    emit("| Column | Nulls |")
    emit("|--------|------:|")
    for col, nc in null_counts.items():
        if nc > 0:
            emit(f"| `{col}` | {nc:,} |")
    if all(v == 0 for v in null_counts.values()):
        emit("| (none) | 0 |")
    emit("")
else:
    emit("markets_metadata.parquet NOT FOUND")

# ═════════════════════════════════════════════════════════════════════════════
# 5. PRE-BUILT FEATURES
# ═════════════════════════════════════════════════════════════════════════════
section("5. Pre-built features")

for fname in ["features_5m.parquet", "features_15m.parquet"]:
    fpath = DATA_DIR / fname
    if not fpath.exists():
        emit(f"{fname}: NOT FOUND")
        continue

    emit(f"### {fname}")
    emit("")
    df = pl.read_parquet(fpath)
    emit(f"Shape: {df.shape[0]:,} rows x {df.shape[1]} columns")
    emit("")

    emit("| Column | Dtype |")
    emit("|--------|-------|")
    for col, dt in zip(df.columns, df.dtypes):
        emit(f"| `{col}` | `{dt}` |")
    emit("")

    # null counts
    emit("**Null counts (columns with nulls):**")
    emit("")
    emit("| Column | Nulls | Pct |")
    emit("|--------|------:|----:|")
    has_nulls = False
    for col in df.columns:
        nc = df[col].null_count()
        if nc > 0:
            has_nulls = True
            pct = 100.0 * nc / len(df)
            emit(f"| `{col}` | {nc:,} | {pct:.1f}% |")
    if not has_nulls:
        emit("| (none) | 0 | 0% |")
    emit("")

    # basic stats on numeric columns (first 20)
    numeric_cols = [c for c in df.columns if df[c].dtype in (
        pl.Float64, pl.Float32, pl.Int64, pl.Int32, pl.UInt64, pl.UInt32
    )]
    if numeric_cols:
        sample_cols = numeric_cols[:20]
        emit(f"**Basic stats (first {len(sample_cols)} numeric columns):**")
        emit("")
        stats = df.select(sample_cols).describe()
        emit("```")
        with pl.Config(tbl_cols=len(sample_cols) + 1, tbl_rows=20, tbl_width_chars=200):
            emit(str(stats))
        emit("```")
        emit("")

    emit("")

# ═════════════════════════════════════════════════════════════════════════════
# 6. DATA QUALITY CHECKS
# ═════════════════════════════════════════════════════════════════════════════
section("6. Data quality")

emit("Running quality checks on btc-15m trades across all months...")
emit("")

quality_issues: list[str] = []

for month in MONTHS:
    trades_dir = RAW_DIR / month / "trades"
    btc_files = sorted([f for f in os.listdir(trades_dir) if f.startswith("btc-updown-15m-")])

    if not btc_files:
        continue

    # Sample: check every 10th file for detailed quality
    sample_files = btc_files[::10]

    empty_files = 0
    files_with_nulls = 0
    files_with_dupes = 0
    files_with_neg_price = 0
    files_with_neg_size = 0
    total_checked = 0

    for fn in sample_files:
        fp = trades_dir / fn
        try:
            df = pl.read_parquet(fp)
        except Exception as e:
            quality_issues.append(f"READ ERROR: {month}/{fn}: {e}")
            continue

        total_checked += 1

        if len(df) == 0:
            empty_files += 1
            continue

        # Null check
        total_nulls = sum(df[c].null_count() for c in df.columns)
        if total_nulls > 0:
            files_with_nulls += 1

        # Duplicate check
        n_dupes = len(df) - df.unique().shape[0]
        if n_dupes > 0:
            files_with_dupes += 1

        # Negative price/size
        for c in df.columns:
            cl = c.lower()
            if df[c].dtype in (pl.Float64, pl.Float32, pl.Int64, pl.Int32):
                if "price" in cl:
                    neg = df.filter(pl.col(c) < 0).shape[0]
                    if neg > 0:
                        files_with_neg_price += 1
                if "size" in cl or "amount" in cl or "quantity" in cl:
                    neg = df.filter(pl.col(c) < 0).shape[0]
                    if neg > 0:
                        files_with_neg_size += 1

    emit(f"### {month} (btc-15m trades, sampled {total_checked} of {len(btc_files)} files)")
    emit("")
    emit(f"- Empty files: {empty_files}")
    emit(f"- Files with any nulls: {files_with_nulls}")
    emit(f"- Files with duplicate rows: {files_with_dupes}")
    emit(f"- Files with negative prices: {files_with_neg_price}")
    emit(f"- Files with negative sizes: {files_with_neg_size}")
    emit("")

# Also check quotes sample
emit("### Quote data quality (btc-15m, 2026-01 sample)")
emit("")
quotes_dir = RAW_DIR / "2026-01" / "quotes"
q_files = sorted([f for f in os.listdir(quotes_dir) if f.startswith("btc-updown-15m-")])
q_sample = q_files[::20]
q_nulls = 0
q_empty = 0
q_dupes = 0
for fn in q_sample:
    fp = quotes_dir / fn
    try:
        df = pl.read_parquet(fp)
    except Exception:
        continue
    if len(df) == 0:
        q_empty += 1
        continue
    if sum(df[c].null_count() for c in df.columns) > 0:
        q_nulls += 1
    if len(df) - df.unique().shape[0] > 0:
        q_dupes += 1

emit(f"Checked {len(q_sample)} of {len(q_files)} files")
emit(f"- Empty: {q_empty}, Nulls: {q_nulls}, Duplicates: {q_dupes}")
emit("")

# Timestamp gap analysis on btc-15m trades for one month
emit("### Timestamp gap analysis (btc-15m trades, 2026-01)")
emit("")
trades_dir = RAW_DIR / "2026-01" / "trades"
btc_files = sorted([f for f in os.listdir(trades_dir) if f.startswith("btc-updown-15m-")])
# Extract timestamps from filenames
file_ts = []
for fn in btc_files:
    m = FILE_RE.match(fn)
    if m:
        file_ts.append(int(m.group(3)))
file_ts = sorted(set(file_ts))  # unique timestamps

if len(file_ts) > 1:
    gaps = [file_ts[i+1] - file_ts[i] for i in range(len(file_ts) - 1)]
    gap_counts: dict[int, int] = defaultdict(int)
    for g in gaps:
        gap_counts[g] += 1

    emit(f"Unique market timestamps: {len(file_ts)}")
    emit(f"Expected gap for 15m markets: 900s")
    emit("")
    emit("| Gap (seconds) | Count | Interpretation |")
    emit("|--------------|------:|----------------|")
    for g in sorted(gap_counts.keys()):
        interp = ""
        if g == 900:
            interp = "normal (15 min)"
        elif g == 300:
            interp = "5 min gap"
        elif g < 900:
            interp = f"short ({g/60:.0f} min)"
        else:
            interp = f"gap ({g/3600:.1f} hours)"
        emit(f"| {g} | {gap_counts[g]:,} | {interp} |")
    emit("")

if quality_issues:
    emit("### Other issues")
    emit("")
    for issue in quality_issues:
        emit(f"- {issue}")
    emit("")

# ═════════════════════════════════════════════════════════════════════════════
# 7. SUMMARY
# ═════════════════════════════════════════════════════════════════════════════
section("7. Summary")

emit(f"- **Months covered**: {', '.join(MONTHS)}")
emit(f"- **Total raw files**: {total_files:,}")
emit(f"- **Coins**: evolving set (btc/eth/sol/xrp in Dec-Jan; +5m markets Feb; +bnb/doge/hype in Mar)")
emit(f"- **Durations**: 15m (all months), 5m (from Feb onward)")
emit(f"- **Pre-built features**: features_5m.parquet and features_15m.parquet available")
emit("")

# ═════════════════════════════════════════════════════════════════════════════
# Write report
# ═════════════════════════════════════════════════════════════════════════════
report_text = "# Aguara Data Profile Report\n\n" + \
    f"Generated: {datetime.now(timezone.utc).isoformat()}\n\n" + \
    "\n".join(lines) + "\n"

REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
REPORT_PATH.write_text(report_text, encoding="utf-8")
print(f"\n\nReport written to {REPORT_PATH}")
