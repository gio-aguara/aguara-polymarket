"""Live trading components for Aguara.

Modules:
- binance_client: Binance WebSocket + REST for spot price data
- polymarket_client: Polymarket Gamma + CLOB API client
- market_session: Lifecycle manager for in-flight markets
- live_features: Real-time feature computation
- state_store: SQLite persistence for bets and learner state
- live_pipeline: Main orchestrator
"""
