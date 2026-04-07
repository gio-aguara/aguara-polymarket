# Aguara Data Profile Report

Generated: 2026-04-06T18:37:25.496518+00:00


## 1. Schema

### Trades schema (`btc-updown-15m-1764546300_Down.parquet`)

| Column | Dtype |
|--------|-------|
| `timestamp_us` | `Int64` |
| `local_timestamp_us` | `Int64` |
| `exchange` | `String` |
| `market_id` | `String` |
| `slug` | `String` |
| `asset_id` | `String` |
| `outcome` | `String` |
| `price` | `String` |
| `size` | `String` |
| `side` | `String` |
| `trade_id` | `String` |

Sample rows: 2

First 3 rows:

```
shape: (2, 11)
┌──────────────┬──────────────┬────────────┬──────────────┬───┬───────┬───────┬──────┬─────────────┐
│ timestamp_us ┆ local_timest ┆ exchange   ┆ market_id    ┆ … ┆ price ┆ size  ┆ side ┆ trade_id    │
│ ---          ┆ amp_us       ┆ ---        ┆ ---          ┆   ┆ ---   ┆ ---   ┆ ---  ┆ ---         │
│ i64          ┆ ---          ┆ str        ┆ str          ┆   ┆ str   ┆ str   ┆ str  ┆ str         │
│              ┆ i64          ┆            ┆              ┆   ┆       ┆       ┆      ┆             │
╞══════════════╪══════════════╪════════════╪══════════════╪═══╪═══════╪═══════╪══════╪═════════════╡
│ 176454720273 ┆ 176454720274 ┆ polymarket ┆ 0x89e5a584cd ┆ … ┆ 0.99  ┆ 31.9  ┆ sell ┆ 0x21a4d8a6d │
│ 7000         ┆ 9182         ┆            ┆ d76a4badbe28 ┆   ┆       ┆       ┆      ┆ 94343a34c43 │
│              ┆              ┆            ┆ 31112c…      ┆   ┆       ┆       ┆      ┆ 96de87cf…   │
│ 176454720372 ┆ 176454720377 ┆ polymarket ┆ 0x89e5a584cd ┆ … ┆ 0.99  ┆ 26.55 ┆ sell ┆ 0x1f7cd7e08 │
│ 7000         ┆ 9763         ┆            ┆ d76a4badbe28 ┆   ┆       ┆       ┆      ┆ 25cb33b241d │
│              ┆              ┆            ┆ 31112c…      ┆   ┆       ┆       ┆      ┆ 22e03681…   │
└──────────────┴──────────────┴────────────┴──────────────┴───┴───────┴───────┴──────┴─────────────┘
```

### Quotes schema (`btc-updown-15m-1764546300_Down.parquet`)

| Column | Dtype |
|--------|-------|
| `timestamp_us` | `Int64` |
| `local_timestamp_us` | `Int64` |
| `exchange` | `String` |
| `market_id` | `String` |
| `slug` | `String` |
| `asset_id` | `String` |
| `outcome` | `String` |
| `bid_price` | `String` |
| `bid_size` | `String` |
| `ask_price` | `String` |
| `ask_size` | `String` |

Sample rows: 254

First 3 rows:

```
shape: (3, 11)
┌────────────┬───────────┬───────────┬───────────┬───┬───────────┬──────────┬───────────┬──────────┐
│ timestamp_ ┆ local_tim ┆ exchange  ┆ market_id ┆ … ┆ bid_price ┆ bid_size ┆ ask_price ┆ ask_size │
│ us         ┆ estamp_us ┆ ---       ┆ ---       ┆   ┆ ---       ┆ ---      ┆ ---       ┆ ---      │
│ ---        ┆ ---       ┆ str       ┆ str       ┆   ┆ str       ┆ str      ┆ str       ┆ str      │
│ i64        ┆ i64       ┆           ┆           ┆   ┆           ┆          ┆           ┆          │
╞════════════╪═══════════╪═══════════╪═══════════╪═══╪═══════════╪══════════╪═══════════╪══════════╡
│ 1764547200 ┆ 176454720 ┆ polymarke ┆ 0x89e5a58 ┆ … ┆ 0.99      ┆ 4654.62  ┆ null      ┆ null     │
│ 000000     ┆ 0009852   ┆ t         ┆ 4cdd76a4b ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ adbe28311 ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ 12c…      ┆   ┆           ┆          ┆           ┆          │
│ 1764547200 ┆ 176454720 ┆ polymarke ┆ 0x89e5a58 ┆ … ┆ 0.99      ┆ 4654.62  ┆ null      ┆ null     │
│ 000000     ┆ 0009879   ┆ t         ┆ 4cdd76a4b ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ adbe28311 ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ 12c…      ┆   ┆           ┆          ┆           ┆          │
│ 1764547200 ┆ 176454720 ┆ polymarke ┆ 0x89e5a58 ┆ … ┆ 0.99      ┆ 4654.62  ┆ null      ┆ null     │
│ 000000     ┆ 0014035   ┆ t         ┆ 4cdd76a4b ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ adbe28311 ┆   ┆           ┆          ┆           ┆          │
│            ┆           ┆           ┆ 12c…      ┆   ┆           ┆          ┆           ┆          │
└────────────┴───────────┴───────────┴───────────┴───┴───────────┴──────────┴───────────┴──────────┘
```


## 2. File counts

**Total raw parquet files: 428,370**

| Month | Type | Coin | Duration | Files |
|-------|------|------|----------|------:|
| 2025-12 | trades | btc | 15m | 5,722 |
| 2025-12 | trades | eth | 15m | 5,568 |
| 2025-12 | trades | sol | 15m | 5,514 |
| 2025-12 | trades | xrp | 15m | 5,516 |
| 2025-12 | quotes | btc | 15m | 5,860 |
| 2025-12 | quotes | eth | 15m | 5,760 |
| 2025-12 | quotes | sol | 15m | 5,690 |
| 2025-12 | quotes | xrp | 15m | 5,698 |
| 2026-01 | trades | btc | 15m | 4,850 |
| 2026-01 | trades | eth | 15m | 4,626 |
| 2026-01 | trades | sol | 15m | 4,588 |
| 2026-01 | trades | xrp | 15m | 4,620 |
| 2026-01 | quotes | btc | 15m | 5,684 |
| 2026-01 | quotes | eth | 15m | 5,494 |
| 2026-01 | quotes | sol | 15m | 5,394 |
| 2026-01 | quotes | xrp | 15m | 5,446 |
| 2026-02 | trades | btc | 15m | 5,450 |
| 2026-02 | trades | btc | 5m | 10,036 |
| 2026-02 | trades | eth | 15m | 5,398 |
| 2026-02 | trades | eth | 5m | 5,920 |
| 2026-02 | trades | sol | 15m | 5,390 |
| 2026-02 | trades | sol | 5m | 5,914 |
| 2026-02 | trades | xrp | 15m | 5,388 |
| 2026-02 | trades | xrp | 5m | 5,886 |
| 2026-02 | quotes | btc | 15m | 5,570 |
| 2026-02 | quotes | btc | 5m | 10,352 |
| 2026-02 | quotes | eth | 15m | 5,570 |
| 2026-02 | quotes | eth | 5m | 6,438 |
| 2026-02 | quotes | sol | 15m | 5,570 |
| 2026-02 | quotes | sol | 5m | 6,438 |
| 2026-02 | quotes | xrp | 15m | 5,570 |
| 2026-02 | quotes | xrp | 5m | 6,436 |
| 2026-03 | trades | bnb | 15m | 3,220 |
| 2026-03 | trades | bnb | 5m | 5,020 |
| 2026-03 | trades | btc | 15m | 6,032 |
| 2026-03 | trades | btc | 5m | 18,092 |
| 2026-03 | trades | doge | 15m | 3,310 |
| 2026-03 | trades | doge | 5m | 5,045 |
| 2026-03 | trades | eth | 15m | 6,014 |
| 2026-03 | trades | eth | 5m | 17,906 |
| 2026-03 | trades | hype | 15m | 3,210 |
| 2026-03 | trades | hype | 5m | 4,986 |
| 2026-03 | trades | sol | 15m | 5,988 |
| 2026-03 | trades | sol | 5m | 17,894 |
| 2026-03 | trades | xrp | 15m | 5,984 |
| 2026-03 | trades | xrp | 5m | 17,894 |
| 2026-03 | quotes | bnb | 15m | 1,840 |
| 2026-03 | quotes | bnb | 5m | 5,522 |
| 2026-03 | quotes | btc | 15m | 6,148 |
| 2026-03 | quotes | btc | 5m | 18,432 |
| 2026-03 | quotes | doge | 15m | 1,841 |
| 2026-03 | quotes | doge | 5m | 5,522 |
| 2026-03 | quotes | eth | 15m | 6,148 |
| 2026-03 | quotes | eth | 5m | 18,436 |
| 2026-03 | quotes | hype | 15m | 1,841 |
| 2026-03 | quotes | hype | 5m | 5,521 |
| 2026-03 | quotes | sol | 15m | 6,148 |
| 2026-03 | quotes | sol | 5m | 18,436 |
| 2026-03 | quotes | xrp | 15m | 6,150 |
| 2026-03 | quotes | xrp | 5m | 18,434 |


## 3. Row counts and time ranges (sampled)

Strategy: for each month, read ALL files for **btc-15m trades** (the
primary coin/duration), plus spot-check one other coin. Report total
rows, min/max timestamps, avg rows per file.

### 2025-12
  **btc-15m trades**: 5,722 files, 20,278,502 total rows, avg 3544.0 rows/file, 0 empty files
  Timestamp range: 1764547201605000 .. 1767225585749000

  **btc-15m quotes**: 5,860 files, 144,355,578 total rows, avg 24634.1 rows/file, 0 empty files
  Timestamp range: 1764547200000000 .. 1767225419727000

### 2026-01
  **btc-15m trades**: 4,850 files, 25,554,256 total rows, avg 5268.9 rows/file, 0 empty files
  Timestamp range: 1767225600078000 .. 1769817599919000

  **btc-15m quotes**: 5,684 files, 147,407,838 total rows, avg 25933.8 rows/file, 0 empty files
  Timestamp range: 1767225600000000 .. 1769817599974000

### 2026-02
  **btc-15m trades**: 5,450 files, 37,985,266 total rows, avg 6969.8 rows/file, 0 empty files
  Timestamp range: 1769904000455000 .. 1772323199997000

  **btc-15m quotes**: 5,570 files, 202,185,184 total rows, avg 36299.0 rows/file, 0 empty files
  Timestamp range: 1769904000000000 .. 1772323199999000

### 2026-03
  **btc-15m trades**: 6,032 files, 24,246,596 total rows, avg 4019.7 rows/file, 0 empty files
  Timestamp range: 1772323200117000 .. 1775001598317000

  **btc-15m quotes**: 6,148 files, 185,199,518 total rows, avg 30123.5 rows/file, 0 empty files
  Timestamp range: 1772323200000000 .. 1775001599969000


## 4. Markets metadata

Rows: 194,037

| Column | Dtype |
|--------|-------|
| `exchange` | `String` |
| `market_id` | `String` |
| `slug` | `String` |
| `event_id` | `String` |
| `event_slug` | `String` |
| `event_title` | `String` |
| `question` | `String` |
| `description` | `String` |
| `category` | `String` |
| `outcome_0` | `String` |
| `outcome_1` | `String` |
| `asset_id_0` | `String` |
| `asset_id_1` | `String` |
| `status` | `String` |
| `result_id` | `String` |
| `settled_at_us` | `Int64` |
| `prepared_at_us` | `Int64` |
| `start_date_us` | `Int64` |
| `end_date_us` | `Int64` |
| `created_at_us` | `Int64` |
| `resolution_source` | `String` |
| `rules_url` | `String` |
| `tags` | `List(String)` |
| `trades_from` | `String` |
| `trades_to` | `String` |
| `quotes_from` | `String` |
| `quotes_to` | `String` |
| `book_snapshot_5_from` | `String` |
| `book_snapshot_5_to` | `String` |
| `book_snapshot_25_from` | `String` |
| `book_snapshot_25_to` | `String` |
| `book_snapshot_full_from` | `String` |
| `book_snapshot_full_to` | `String` |
| `onchain_fills_from` | `String` |
| `onchain_fills_to` | `String` |

Unique `event_slug` values: 194,031

Sample rows (first 5):

```
shape: (5, 35)
┌───────────┬───────────┬───────────┬──────────┬───┬───────────┬───────────┬───────────┬───────────┐
│ exchange  ┆ market_id ┆ slug      ┆ event_id ┆ … ┆ book_snap ┆ book_snap ┆ onchain_f ┆ onchain_f │
│ ---       ┆ ---       ┆ ---       ┆ ---      ┆   ┆ shot_full ┆ shot_full ┆ ills_from ┆ ills_to   │
│ str       ┆ str       ┆ str       ┆ str      ┆   ┆ _from     ┆ _to       ┆ ---       ┆ ---       │
│           ┆           ┆           ┆          ┆   ┆ ---       ┆ ---       ┆ str       ┆ str       │
│           ┆           ┆           ┆          ┆   ┆ str       ┆ str       ┆           ┆           │
╞═══════════╪═══════════╪═══════════╪══════════╪═══╪═══════════╪═══════════╪═══════════╪═══════════╡
│ polymarke ┆ 0x2ca91a3 ┆ xrp-updow ┆ 133741   ┆ … ┆           ┆           ┆ 2025-12-3 ┆ 2026-01-0 │
│ t         ┆ e9c0a54ac ┆ n-15m-176 ┆          ┆   ┆           ┆           ┆ 1         ┆ 1         │
│           ┆ 619484fe2 ┆ 7215700   ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ 730…      ┆           ┆          ┆   ┆           ┆           ┆           ┆           │
│ polymarke ┆ 0x42c472f ┆ sol-updow ┆ 108365   ┆ … ┆           ┆           ┆           ┆           │
│ t         ┆ a074dfe48 ┆ n-5m-1766 ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ 90562d870 ┆ 077800    ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ a29…      ┆           ┆          ┆   ┆           ┆           ┆           ┆           │
│ polymarke ┆ 0x94bcfad ┆ sol-updow ┆ 192191   ┆ … ┆ 2026-01-2 ┆ 2026-01-3 ┆ 2026-01-2 ┆ 2026-01-3 │
│ t         ┆ cee24f62a ┆ n-4h-1769 ┆          ┆   ┆ 9         ┆ 1         ┆ 9         ┆ 1         │
│           ┆ 47eeac4b5 ┆ 749200    ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ 6fe…      ┆           ┆          ┆   ┆           ┆           ┆           ┆           │
│ polymarke ┆ 0x3f5dbf4 ┆ doge-updo ┆ 284504   ┆ … ┆ 2026-03-1 ┆ 2026-03-2 ┆ 2026-03-1 ┆ 2026-03-2 │
│ t         ┆ 8a5b27e8f ┆ wn-15m-17 ┆          ┆   ┆ 9         ┆ 1         ┆ 9         ┆ 1         │
│           ┆ 842fc80f5 ┆ 73964800  ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ f92…      ┆           ┆          ┆   ┆           ┆           ┆           ┆           │
│ polymarke ┆ 0x9ef646b ┆ xrp-updow ┆ 266804   ┆ … ┆ 2026-03-1 ┆ 2026-03-1 ┆ 2026-03-1 ┆ 2026-03-1 │
│ t         ┆ 4ce742f22 ┆ n-15m-177 ┆          ┆   ┆ 3         ┆ 5         ┆ 4         ┆ 5         │
│           ┆ 63c300001 ┆ 3527400   ┆          ┆   ┆           ┆           ┆           ┆           │
│           ┆ 9cb…      ┆           ┆          ┆   ┆           ┆           ┆           ┆           │
└───────────┴───────────┴───────────┴──────────┴───┴───────────┴───────────┴───────────┴───────────┘
```

**Null counts:**

| Column | Nulls |
|--------|------:|
| (none) | 0 |


## 5. Pre-built features

### features_5m.parquet

Shape: 48,897 rows x 68 columns

| Column | Dtype |
|--------|-------|
| `slug` | `String` |
| `coin` | `String` |
| `start_ts` | `Int64` |
| `up_won` | `Boolean` |
| `early_vol` | `Float64` |
| `log_early_vol` | `Float64` |
| `early_trades` | `Int64` |
| `buy_frac` | `Float64` |
| `vol_q0` | `Float64` |
| `trades_q0` | `Int64` |
| `vol_q1` | `Float64` |
| `trades_q1` | `Int64` |
| `vol_q2` | `Float64` |
| `trades_q2` | `Int64` |
| `vol_q3` | `Float64` |
| `trades_q3` | `Int64` |
| `vol_decel` | `Float64` |
| `trade_decel` | `Float64` |
| `avg_trade_size` | `Float64` |
| `max_trade_size` | `Float64` |
| `size_cv` | `Float64` |
| `max_trade_pct` | `Float64` |
| `size_entropy` | `Float64` |
| `mean_itt` | `Float64` |
| `max_itt` | `Float64` |
| `itt_cv` | `Float64` |
| `price_range` | `Float64` |
| `vwap_60` | `Float64` |
| `abs_imbalance` | `Float64` |
| `vwap_entry` | `Float64` |
| `total_vol` | `Float64` |
| `late_vol` | `Float64` |
| `mean_spread` | `Float64` |
| `spread_widening` | `Float64` |
| `spread_at_60` | `Float64` |
| `ask_depth_60` | `Float64` |
| `bid_depth_60` | `Float64` |
| `mean_ask_depth` | `Float64` |
| `quote_count` | `Float64` |
| `quote_rate_decel` | `Float64` |
| `ofi_60` | `Float64` |
| `decayed_ofi` | `Float64` |
| `micro_price` | `Float64` |
| `vwap_quote_60` | `Float64` |
| `macd_5_13` | `Float64` |
| `macd_signal` | `Float64` |
| `macd_hist` | `Float64` |
| `rsi_5` | `Float64` |
| `dist_to_vwap` | `Float64` |
| `fav_prob` | `Float64` |
| `fav_is_up` | `Boolean` |
| `fav_won` | `Boolean` |
| `pnl` | `Float64` |
| `is_profitable` | `Int64` |
| `date` | `Datetime(time_unit='ms', time_zone='UTC')` |
| `month` | `String` |
| `year_week` | `String` |
| `hour` | `Int32` |
| `dow` | `Int32` |
| `vol_group` | `String` |
| `prev_1_vol` | `Float64` |
| `prev_1_early_vol` | `Float64` |
| `prev_2_vol` | `Float64` |
| `prev_2_early_vol` | `Float64` |
| `avg5_vol` | `Float64` |
| `cross_coin_early` | `Float64` |
| `hour_sin` | `Float64` |
| `hour_cos` | `Float64` |

**Null counts (columns with nulls):**

| Column | Nulls | Pct |
|--------|------:|----:|
| `mean_spread` | 951 | 1.9% |
| `spread_widening` | 951 | 1.9% |
| `spread_at_60` | 951 | 1.9% |
| `ask_depth_60` | 951 | 1.9% |
| `bid_depth_60` | 951 | 1.9% |
| `mean_ask_depth` | 951 | 1.9% |
| `quote_count` | 951 | 1.9% |
| `quote_rate_decel` | 951 | 1.9% |
| `ofi_60` | 951 | 1.9% |
| `decayed_ofi` | 951 | 1.9% |
| `micro_price` | 951 | 1.9% |
| `vwap_quote_60` | 951 | 1.9% |
| `macd_5_13` | 951 | 1.9% |
| `macd_signal` | 951 | 1.9% |
| `macd_hist` | 951 | 1.9% |
| `rsi_5` | 951 | 1.9% |
| `prev_1_vol` | 4 | 0.0% |
| `prev_1_early_vol` | 4 | 0.0% |
| `prev_2_vol` | 8 | 0.0% |
| `prev_2_early_vol` | 8 | 0.0% |
| `avg5_vol` | 4 | 0.0% |

**Basic stats (first 20 numeric columns):**

```
shape: (9, 21)
┌─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┐
│ statist ┆ start_t ┆ early_v ┆ log_ear ┆ early_t ┆ buy_fra ┆ vol_q0  ┆ trades_ ┆ vol_q1  ┆ trades_ ┆ vol_q2 ┆ trades ┆ vol_q3 ┆ trades ┆ vol_de ┆ trade_ ┆ avg_tr ┆ max_tr ┆ size_c ┆ max_tr ┆ size_e │
│ ic      ┆ s       ┆ ol      ┆ ly_vol  ┆ rades   ┆ c       ┆ ---     ┆ q0      ┆ ---     ┆ q1      ┆ ---    ┆ _q2    ┆ ---    ┆ _q3    ┆ cel    ┆ decel  ┆ ade_si ┆ ade_si ┆ v      ┆ ade_pc ┆ ntropy │
│ ---     ┆ ---     ┆ ---     ┆ ---     ┆ ---     ┆ ---     ┆ f64     ┆ ---     ┆ f64     ┆ ---     ┆ f64    ┆ ---    ┆ f64    ┆ ---    ┆ ---    ┆ ---    ┆ ze     ┆ ze     ┆ ---    ┆ t      ┆ ---    │
│ str     ┆ f64     ┆ f64     ┆ f64     ┆ f64     ┆ f64     ┆         ┆ f64     ┆         ┆ f64     ┆        ┆ f64    ┆        ┆ f64    ┆ f64    ┆ f64    ┆ ---    ┆ ---    ┆ f64    ┆ ---    ┆ f64    │
│         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆ f64    ┆ f64    ┆        ┆ f64    ┆        │
╞═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╡
│ count   ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897.0 ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. ┆ 48897. │
│         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      │
│ null_co ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    │
│ unt     ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        │
│ mean    ┆ 1.7731e ┆ 7145.45 ┆ 7.83350 ┆ 346.287 ┆ 0.50173 ┆ 2078.24 ┆ 102.073 ┆ 1804.95 ┆ 87.1864 ┆ 1696.2 ┆ 82.481 ┆ 1565.9 ┆ 74.546 ┆ 0.8789 ┆ 0.7784 ┆ 15.578 ┆ 446.36 ┆ 1.7684 ┆ 0.0915 ┆ 1.8661 │
│         ┆ 9       ┆ 4943    ┆ 9       ┆ 932     ┆ 3       ┆ 5028    ┆ 174     ┆ 7843    ┆ 33      ┆ 87445  ┆ 972    ┆ 64627  ┆ 353    ┆ 85     ┆ 72     ┆ 064    ┆ 4226   ┆ 32     ┆ 31     ┆ 63     │
│ std     ┆ 1.0860e ┆ 10154.9 ┆ 1.48846 ┆ 413.129 ┆ 0.12558 ┆ 2947.51 ┆ 117.632 ┆ 2809.13 ┆ 110.867 ┆ 2689.1 ┆ 108.14 ┆ 2562.9 ┆ 101.17 ┆ 2.5710 ┆ 0.8592 ┆ 6.4867 ┆ 662.32 ┆ 0.9642 ┆ 0.0689 ┆ 0.1611 │
│         ┆ 6       ┆ 53702   ┆ 2       ┆ 018     ┆         ┆ 5776    ┆ 681     ┆ 6269    ┆ 644     ┆ 49039  ┆ 7735   ┆ 60887  ┆ 2877   ┆ 56     ┆ 85     ┆ 29     ┆ 8439   ┆ 6      ┆ 66     ┆ 06     │
│ min     ┆ 1.7709e ┆ 3.6     ┆ 1.52605 ┆ 2.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 1.8    ┆ 1.93   ┆ 0.0    ┆ 0.0079 ┆ 0.0    │
│         ┆ 9       ┆         ┆ 6       ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆ 93     ┆        │
│ 25%     ┆ 1.7722e ┆ 808.854 ┆ 6.69685 ┆ 74.0    ┆ 0.42473 ┆ 266.422 ┆ 24.0    ┆ 154.836 ┆ 16.0    ┆ 133.20 ┆ 14.0   ┆ 113.00 ┆ 12.0   ┆ 0.2814 ┆ 0.3625 ┆ 10.519 ┆ 64.952 ┆ 1.0668 ┆ 0.0499 ┆ 1.7672 │
│         ┆ 9       ┆ 394     ┆ 4       ┆         ┆ 4       ┆ 489     ┆         ┆ 653     ┆         ┆ 1948   ┆        ┆ 4781   ┆        ┆ 02     ┆        ┆ 41     ┆ 379    ┆ 28     ┆ 97     ┆ 43     │
│ 50%     ┆ 1.7732e ┆ 1802.82 ┆ 7.49766 ┆ 133.0   ┆ 0.50104 ┆ 627.991 ┆ 45.0    ┆ 403.037 ┆ 32.0    ┆ 362.86 ┆ 30.0   ┆ 318.94 ┆ 26.0   ┆ 0.5570 ┆ 0.6    ┆ 14.075 ┆ 151.0  ┆ 1.4596 ┆ 0.0727 ┆ 1.8727 │
│         ┆ 9       ┆ 0198    ┆ 2       ┆         ┆ 2       ┆ 605     ┆         ┆ 182     ┆         ┆ 0872   ┆        ┆ 1027   ┆        ┆ 31     ┆        ┆ 017    ┆        ┆ 33     ┆ 46     ┆ 03     │
│ 75%     ┆ 1.7741e ┆ 11569.4 ┆ 9.35621 ┆ 565.0   ┆ 0.57818 ┆ 2946.66 ┆ 151.0   ┆ 2489.24 ┆ 126.0   ┆ 2268.9 ┆ 116.0  ┆ 2009.1 ┆ 103.0  ┆ 1.0112 ┆ 0.9578 ┆ 19.744 ┆ 545.70 ┆ 2.2398 ┆ 0.1088 ┆ 1.9787 │
│         ┆ 9       ┆ 88682   ┆ 3       ┆         ┆ 7       ┆ 3156    ┆         ┆ 7947    ┆         ┆ 59768  ┆        ┆ 9543   ┆        ┆ 51     ┆ 95     ┆ 627    ┆ 9458   ┆ 83     ┆ 63     ┆ 67     │
│ max     ┆ 1.7750e ┆ 89380.3 ┆ 11.4006 ┆ 3531.0  ┆ 1.0     ┆ 30905.6 ┆ 811.0   ┆ 27651.9 ┆ 873.0   ┆ 35088. ┆ 896.0  ┆ 36615. ┆ 1299.0 ┆ 436.06 ┆ 73.0   ┆ 97.766 ┆ 12845. ┆ 10.040 ┆ 0.9640 ┆ 2.2872 │
│         ┆ 9       ┆ 61833   ┆ 67      ┆         ┆         ┆ 766     ┆         ┆ 23729   ┆         ┆ 287918 ┆        ┆ 738952 ┆        ┆ 0476   ┆        ┆ 698    ┆ 420325 ┆ 178    ┆ 16     ┆ 23     │
└─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┘
```


### features_15m.parquet

Shape: 42,511 rows x 59 columns

| Column | Dtype |
|--------|-------|
| `slug` | `String` |
| `coin` | `String` |
| `start_ts` | `Int64` |
| `up_won` | `Boolean` |
| `early_vol` | `Float64` |
| `log_early_vol` | `Float64` |
| `early_trades` | `Int64` |
| `buy_frac` | `Float64` |
| `vol_q0` | `Float64` |
| `trades_q0` | `Int64` |
| `vol_q1` | `Float64` |
| `trades_q1` | `Int64` |
| `vol_q2` | `Float64` |
| `trades_q2` | `Int64` |
| `vol_q3` | `Float64` |
| `trades_q3` | `Int64` |
| `vol_decel` | `Float64` |
| `trade_decel` | `Float64` |
| `avg_trade_size` | `Float64` |
| `max_trade_size` | `Float64` |
| `size_cv` | `Float64` |
| `max_trade_pct` | `Float64` |
| `size_entropy` | `Float64` |
| `mean_itt` | `Float64` |
| `max_itt` | `Float64` |
| `itt_cv` | `Float64` |
| `price_range` | `Float64` |
| `vwap_60` | `Float64` |
| `abs_imbalance` | `Float64` |
| `vwap_entry` | `Float64` |
| `total_vol` | `Float64` |
| `late_vol` | `Float64` |
| `fav_prob` | `Float64` |
| `fav_is_up` | `Boolean` |
| `fav_won` | `Boolean` |
| `pnl` | `Float64` |
| `is_profitable` | `Int64` |
| `mean_spread` | `Float64` |
| `spread_widening` | `Float64` |
| `spread_at_60` | `Float64` |
| `ask_depth_60` | `Float64` |
| `bid_depth_60` | `Float64` |
| `mean_ask_depth` | `Float64` |
| `quote_count` | `Float64` |
| `quote_rate_decel` | `Float64` |
| `date` | `Datetime(time_unit='ms', time_zone='UTC')` |
| `month` | `String` |
| `year_week` | `String` |
| `hour` | `Int32` |
| `dow` | `Int32` |
| `vol_group` | `String` |
| `prev_1_vol` | `Float64` |
| `prev_1_early_vol` | `Float64` |
| `prev_2_vol` | `Float64` |
| `prev_2_early_vol` | `Float64` |
| `avg5_vol` | `Float64` |
| `cross_coin_early` | `Float64` |
| `hour_sin` | `Float64` |
| `hour_cos` | `Float64` |

**Null counts (columns with nulls):**

| Column | Nulls | Pct |
|--------|------:|----:|
| `mean_spread` | 20,350 | 47.9% |
| `spread_widening` | 20,350 | 47.9% |
| `spread_at_60` | 20,350 | 47.9% |
| `ask_depth_60` | 20,350 | 47.9% |
| `bid_depth_60` | 20,350 | 47.9% |
| `mean_ask_depth` | 20,350 | 47.9% |
| `quote_count` | 20,350 | 47.9% |
| `quote_rate_decel` | 20,350 | 47.9% |
| `prev_1_vol` | 4 | 0.0% |
| `prev_1_early_vol` | 4 | 0.0% |
| `prev_2_vol` | 8 | 0.0% |
| `prev_2_early_vol` | 8 | 0.0% |
| `avg5_vol` | 4 | 0.0% |

**Basic stats (first 20 numeric columns):**

```
shape: (9, 21)
┌─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬─────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┬────────┐
│ statist ┆ start_t ┆ early_v ┆ log_ear ┆ early_t ┆ buy_fra ┆ vol_q0  ┆ trades_ ┆ vol_q1  ┆ trades_ ┆ vol_q2 ┆ trades ┆ vol_q3 ┆ trades ┆ vol_de ┆ trade_ ┆ avg_tr ┆ max_tr ┆ size_c ┆ max_tr ┆ size_e │
│ ic      ┆ s       ┆ ol      ┆ ly_vol  ┆ rades   ┆ c       ┆ ---     ┆ q0      ┆ ---     ┆ q1      ┆ ---    ┆ _q2    ┆ ---    ┆ _q3    ┆ cel    ┆ decel  ┆ ade_si ┆ ade_si ┆ v      ┆ ade_pc ┆ ntropy │
│ ---     ┆ ---     ┆ ---     ┆ ---     ┆ ---     ┆ ---     ┆ f64     ┆ ---     ┆ f64     ┆ ---     ┆ f64    ┆ ---    ┆ f64    ┆ ---    ┆ ---    ┆ ---    ┆ ze     ┆ ze     ┆ ---    ┆ t      ┆ ---    │
│ str     ┆ f64     ┆ f64     ┆ f64     ┆ f64     ┆ f64     ┆         ┆ f64     ┆         ┆ f64     ┆        ┆ f64    ┆        ┆ f64    ┆ f64    ┆ f64    ┆ ---    ┆ ---    ┆ f64    ┆ ---    ┆ f64    │
│         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆ f64    ┆ f64    ┆        ┆ f64    ┆        │
╞═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪═════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╪════════╡
│ count   ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511.0 ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. ┆ 42511. │
│         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      ┆ 0      │
│ null_co ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    │
│ unt     ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        ┆        │
│ mean    ┆ 1.7699e ┆ 4603.25 ┆ 7.54083 ┆ 180.521 ┆ 0.49571 ┆ 1834.81 ┆ 60.5910 ┆ 1051.28 ┆ 43.7159 ┆ 920.23 ┆ 40.643 ┆ 796.92 ┆ 35.571 ┆ 0.7461 ┆ 0.6365 ┆ 23.572 ┆ 472.08 ┆ 1.8730 ┆ 0.1509 ┆ 1.8402 │
│         ┆ 9       ┆ 7361    ┆ 8       ┆ 371     ┆ 4       ┆ 1496    ┆ 23      ┆ 0981    ┆ 09      ┆ 748    ┆ 198    ┆ 7403   ┆ 24     ┆ 35     ┆ 93     ┆ 502    ┆ 4258   ┆ 75     ┆        ┆ 28     │
│ std     ┆ 3.0704e ┆ 6739.76 ┆ 1.40082 ┆ 218.321 ┆ 0.19416 ┆ 2879.02 ┆ 69.9329 ┆ 1886.26 ┆ 58.0825 ┆ 1660.8 ┆ 56.069 ┆ 1538.6 ┆ 51.183 ┆ 3.2235 ┆ 0.7753 ┆ 15.734 ┆ 739.99 ┆ 1.0011 ┆ 0.1152 ┆ 0.2236 │
│         ┆ 6       ┆ 1866    ┆ 9       ┆ 284     ┆ 5       ┆ 5032    ┆         ┆ 9205    ┆ 29      ┆ 07449  ┆ 271    ┆ 10925  ┆ 742    ┆ 55     ┆ 36     ┆ 213    ┆ 6223   ┆ 2      ┆ 53     ┆ 61     │
│ min     ┆ 1.7645e ┆ 6.28833 ┆ 1.98627 ┆ 2.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0     ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 0.0    ┆ 2.9387 ┆ 3.5714 ┆ 0.0    ┆ 0.0081 ┆ 0.0    │
│         ┆ 9       ┆ 2       ┆ 5       ┆         ┆         ┆         ┆         ┆         ┆         ┆        ┆        ┆        ┆        ┆        ┆        ┆ 748    ┆ 27     ┆        ┆ 73     ┆        │
│ 25%     ┆ 1.7671e ┆ 642.789 ┆ 6.46737 ┆ 41.0    ┆ 0.36016 ┆ 246.846 ┆ 15.0    ┆ 101.531 ┆ 8.0     ┆ 79.436 ┆ 7.0    ┆ 59.246 ┆ 5.0    ┆ 0.1248 ┆ 0.25   ┆ 13.059 ┆ 95.836 ┆ 1.1926 ┆ 0.0758 ┆ 1.7474 │
│         ┆ 9       ┆ 356     ┆ 2       ┆         ┆ 6       ┆ 356     ┆         ┆ 072     ┆         ┆ 036    ┆        ┆ 884    ┆        ┆ 37     ┆        ┆ 759    ┆ 064    ┆ 28     ┆ 35     ┆ 81     │
│ 50%     ┆ 1.7702e ┆ 1673.60 ┆ 7.42333 ┆ 88.0    ┆ 0.49482 ┆ 710.939 ┆ 33.0    ┆ 314.867 ┆ 20.0    ┆ 253.85 ┆ 18.0   ┆ 201.27 ┆ 15.0   ┆ 0.3078 ┆ 0.4615 ┆ 19.420 ┆ 201.0  ┆ 1.6294 ┆ 0.1173 ┆ 1.8708 │
│         ┆ 9       ┆ 0961    ┆         ┆         ┆ 6       ┆ 8       ┆         ┆ 724     ┆         ┆ 5117   ┆        ┆ 3224   ┆        ┆ 52     ┆ 38     ┆ 037    ┆        ┆ 5      ┆ 65     ┆ 61     │
│ 75%     ┆ 1.7726e ┆ 5978.28 ┆ 8.69605 ┆ 232.0   ┆ 0.62992 ┆ 2268.92 ┆ 78.0    ┆ 1184.21 ┆ 54.0    ┆ 1007.5 ┆ 50.0   ┆ 829.23 ┆ 42.0   ┆ 0.6870 ┆ 0.8    ┆ 29.090 ┆ 554.48 ┆ 2.2908 ┆ 0.1869 ┆ 1.9779 │
│         ┆ 9       ┆ 3816    ┆ 6       ┆         ┆ 7       ┆ 0609    ┆         ┆ 6825    ┆         ┆ 20013  ┆        ┆ 2052   ┆        ┆ 31     ┆        ┆ 038    ┆ 8887   ┆ 08     ┆ 11     ┆ 41     │
│ max     ┆ 1.7750e ┆ 117871. ┆ 11.6773 ┆ 1999.0  ┆ 1.0     ┆ 71779.7 ┆ 674.0   ┆ 60407.8 ┆ 620.0   ┆ 39693. ┆ 647.0  ┆ 34779. ┆ 635.0  ┆ 206.80 ┆ 55.5   ┆ 256.31 ┆ 19665. ┆ 11.466 ┆ 0.9777 ┆ 2.2799 │
│         ┆ 9       ┆ 391505  ┆ 58      ┆         ┆         ┆ 18234   ┆         ┆ 15607   ┆         ┆ 336234 ┆        ┆ 370283 ┆        ┆ 4475   ┆        ┆ 2699   ┆ 97     ┆ 628    ┆ 43     ┆ 32     │
└─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴─────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┴────────┘
```



## 6. Data quality

Running quality checks on btc-15m trades across all months...

### 2025-12 (btc-15m trades, sampled 573 of 5722 files)

- Empty files: 0
- Files with any nulls: 0
- Files with duplicate rows: 0
- Files with negative prices: 0
- Files with negative sizes: 0

### 2026-01 (btc-15m trades, sampled 485 of 4850 files)

- Empty files: 0
- Files with any nulls: 0
- Files with duplicate rows: 0
- Files with negative prices: 0
- Files with negative sizes: 0

### 2026-02 (btc-15m trades, sampled 545 of 5450 files)

- Empty files: 0
- Files with any nulls: 0
- Files with duplicate rows: 0
- Files with negative prices: 0
- Files with negative sizes: 0

### 2026-03 (btc-15m trades, sampled 604 of 6032 files)

- Empty files: 0
- Files with any nulls: 0
- Files with duplicate rows: 0
- Files with negative prices: 0
- Files with negative sizes: 0

### Quote data quality (btc-15m, 2026-01 sample)

Checked 285 of 5684 files
- Empty: 0, Nulls: 236, Duplicates: 0

### Timestamp gap analysis (btc-15m trades, 2026-01)

Unique market timestamps: 2425
Expected gap for 15m markets: 900s

| Gap (seconds) | Count | Interpretation |
|--------------|------:|----------------|
| 900 | 2,327 | normal (15 min) |
| 1800 | 31 | gap (0.5 hours) |
| 2700 | 15 | gap (0.8 hours) |
| 3600 | 7 | gap (1.0 hours) |
| 4500 | 7 | gap (1.2 hours) |
| 5400 | 7 | gap (1.5 hours) |
| 6300 | 4 | gap (1.8 hours) |
| 7200 | 3 | gap (2.0 hours) |
| 8100 | 3 | gap (2.2 hours) |
| 9000 | 4 | gap (2.5 hours) |
| 9900 | 1 | gap (2.8 hours) |
| 10800 | 2 | gap (3.0 hours) |
| 11700 | 2 | gap (3.2 hours) |
| 13500 | 1 | gap (3.8 hours) |
| 15300 | 1 | gap (4.2 hours) |
| 17100 | 1 | gap (4.8 hours) |
| 18900 | 1 | gap (5.2 hours) |
| 19800 | 2 | gap (5.5 hours) |
| 21600 | 1 | gap (6.0 hours) |
| 23400 | 2 | gap (6.5 hours) |
| 27000 | 1 | gap (7.5 hours) |
| 29700 | 1 | gap (8.2 hours) |


## 7. Summary

- **Months covered**: 2025-12, 2026-01, 2026-02, 2026-03
- **Total raw files**: 428,370
- **Coins**: evolving set (btc/eth/sol/xrp in Dec-Jan; +5m markets Feb; +bnb/doge/hype in Mar)
- **Durations**: 15m (all months), 5m (from Feb onward)
- **Pre-built features**: features_5m.parquet and features_15m.parquet available

