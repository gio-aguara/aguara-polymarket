# Deploying Aguara

> 3 services (API + paper trader + observer) packaged as a single Docker image,
> orchestrated by Docker Compose. Restart-on-crash and persistent SQLite via a
> mounted volume.

## Server requirements

- **OS**: any Linux with Docker + Docker Compose v2 (Ubuntu 22.04 LTS works fine)
- **Resources**: 1 vCPU, 1 GB RAM, 5 GB disk is enough
- **Network**: outbound HTTPS to:
  - `api.binance.com`, `stream.binance.com`
  - `gamma-api.polymarket.com`, `clob.polymarket.com`, `data-api.polymarket.com`
  - `eth.llamarpc.com` (and fallback Ethereum RPCs)
  - `api.exchange.coinbase.com`, `api.kraken.com`, `www.bitstamp.net`,
    `www.okx.com`, `api.bybit.com`, `api.gemini.com`
- **Inbound**: TCP 8501 if you want to expose the dashboard externally
  (use a reverse proxy with TLS in production — don't expose 8501 raw)

## First-time setup

```bash
# 1. Clone
git clone https://github.com/gio-aguara/aguara-polymarket.git
cd aguara-polymarket

# 2. Create the runtime data directory (mounted into all containers)
mkdir -p data/models reports

# 3. The trained model files are in the repo (data/models/, ~2 MB total) so
#    they're already there after `git clone`. Nothing extra to do.
#
#    Optional: the rolling retrainer wants `features_5m_enriched_v4.parquet`
#    (~21 MB) at startup to bootstrap with historical data. Without it the
#    retrainer just stays disabled and the trader runs fine on the static
#    XGBoost loaded from data/models/. To enable retraining, scp the parquet:
#      scp backtest_standalone/.../data/features_5m_enriched_v4.parquet \
#          server:aguara-polymarket/backtest_standalone/.../data/

# 4. Build and start everything
docker compose build
docker compose up -d

# 5. Verify
docker compose ps
docker compose logs -f trader
```

The dashboard is now serving at `http://<server-ip>:8501`.

## Day-to-day operations

```bash
# Tail trader logs
docker compose logs -f trader

# Restart just one service (e.g. after editing config)
docker compose restart trader

# Pull latest code, rebuild, restart
git pull
docker compose build
docker compose up -d

# Stop everything
docker compose down

# Stop + delete the SQLite DB and restart fresh (WARNING: loses all bet history)
docker compose down
rm data/live_state.sqlite
docker compose up -d
```

## What's persistent

The `./data` and `./reports` directories on the host are mounted into all
containers. Anything written there survives container restarts and `down/up`
cycles. The SQLite database (`data/live_state.sqlite`) is the source of truth
for bet history, learner state, and audit log.

## What's NOT in the repo

For size reasons, these are gitignored — you'll need to provide them on the server:

| Path | What | How to get |
|---|---|---|
| `data/models/*.{json,pkl}` | Trained XGBoost + LR models + thresholds | scp from local OR run `export_models.py` after providing the historical features parquet |
| `backtest_standalone/.../data/raw/` | 72 GB of raw Polymarket parquet ticks | scp from local; only needed for retraining |
| `backtest_standalone/.../data/binance/` | Historical Binance 1m klines | regenerate with `python -m src.data.binance_downloader` |
| `backtest_standalone/.../data/chainlink/` | On-chain Chainlink BTC/USD round history | regenerate with `python -m src.data.chainlink_backfill` |
| `backtest_standalone/.../data/features_5m_enriched_v4.parquet` | Pre-built feature dataset | scp from local; required by the rolling retrainer at startup |

The minimum viable runtime needs only:
- The 4 model files in `data/models/`
- `features_5m_enriched_v4.parquet` if you want the rolling retrainer to bootstrap

Everything else can run without historical data.

## Reverse proxy with TLS (recommended)

If you're putting this on a public server, **don't** expose port 8501 directly.
Run nginx or Caddy in front:

```nginx
server {
    server_name aguara.example.com;
    listen 443 ssl http2;
    ssl_certificate     /etc/letsencrypt/live/aguara.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/aguara.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

And remove the `ports:` block from `docker-compose.yml`'s `api` service so 8501
only listens on the Docker bridge.

## Updating

```bash
# On the dev machine
git add -A
git commit -m "your message"
git push

# On the server
git pull
docker compose build
docker compose up -d
```

The compose `restart: unless-stopped` policy means containers restart on crash
and survive host reboots automatically.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `trader` keeps restarting | Missing model files in `data/models/` | scp them or run `export_models.py` |
| Dashboard shows "0 events" | Browser cached old JS | hard refresh (Ctrl+F5) or open in incognito |
| Rolling retrainer fails on startup | Missing `features_5m_enriched_v4.parquet` | scp it or run the feature pipeline |
| All decisions show `lr=0.5 xgb=0.5` | Live features all-zero (StandardScaler mismatch) | Check that the trained `lr_5m.pkl` matches `feature_cols_5m.json` |
| Polymarket discovery returns 0 markets | High-freq up/down markets paused or renamed | Check `https://polymarket.com/event/btc-updown-5m-<timestamp>` manually |

## Monitoring

The dashboard at `:8501` is intentionally rich, but for hands-off monitoring
consider:

- `docker compose logs -f` piped to `journalctl` or a syslog drain
- A cron job that hits `/api/health` and pings you on failure
- A daily summary script that queries `live_state.sqlite` for yesterday's P&L
