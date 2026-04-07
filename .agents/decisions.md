# Architectural Decisions

All agents must respect decisions logged here. Propose changes via `.agents/comms.md`.
Format: `### ADR-NNN: Title` with date, context, decision, and rationale.

---

### ADR-001: Use Polars over Pandas
**Date:** 2026-04-06
**Context:** 72GB of parquet data; need fast reads and low memory usage.
**Decision:** All dataframe operations use Polars. No pandas imports.
**Rationale:** Polars is 5-10x faster for parquet I/O and uses Apache Arrow natively.

### ADR-002: Walk-Forward Backtesting Only
**Date:** 2026-04-06
**Context:** Time-series data with temporal dependencies.
**Decision:** No random train/test splits. All evaluation uses walk-forward (expanding or sliding window). No lookahead bias.
**Rationale:** Random splits leak future information. Walk-forward simulates real trading conditions.
