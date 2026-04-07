import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

async def _safe_get(client: httpx.AsyncClient, url: str) -> Dict[str, Any]:
    """Helper to perform a GET request and return the JSON response."""
    response = await client.get(url)
    response.raise_for_status()
    return response.json()

async def fetch_binance(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USDT price from Binance."""
    exchange = "Binance"
    try:
        data = await _safe_get(client, "https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT")
        price = float(data["price"])
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_coinbase(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USD price from Coinbase."""
    exchange = "Coinbase"
    try:
        data = await _safe_get(client, "https://api.exchange.coinbase.com/products/BTC-USD/ticker")
        price = float(data["price"])
        
        # Coinbase returns ISO 8601 string, e.g., 2026-04-07T15:10:41.623618718Z
        ts_str = data["time"]
        # Robust parsing for any number of fractional digits
        dt = datetime.strptime(ts_str[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        timestamp_ms = int(dt.timestamp() * 1000)
        
        if "." in ts_str:
            frac = ts_str.split(".")[1].rstrip("Z")
            ms = int(frac[:3]) if frac[:3].isdigit() else 0
            timestamp_ms += ms
            
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": timestamp_ms, 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_kraken(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USD price from Kraken."""
    exchange = "Kraken"
    try:
        data = await _safe_get(client, "https://api.kraken.com/0/public/Ticker?pair=XBTUSD")
        pair_data = data["result"].get("XXBTZUSD") or data["result"].get("XBTUSD")
        price = float(pair_data["c"][0])
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_bitstamp(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USD price from Bitstamp."""
    exchange = "Bitstamp"
    try:
        data = await _safe_get(client, "https://www.bitstamp.net/api/v2/ticker/btcusd/")
        price = float(data["last"])
        timestamp_ms = int(float(data["timestamp"]) * 1000)
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": timestamp_ms, 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_okx(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USDT price from OKX."""
    exchange = "OKX"
    try:
        data = await _safe_get(client, "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT")
        ticker = data["data"][0]
        price = float(ticker["last"])
        timestamp_ms = int(ticker["ts"])
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": timestamp_ms, 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_bybit(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USDT price from Bybit."""
    exchange = "Bybit"
    try:
        data = await _safe_get(client, "https://api.bybit.com/v5/market/tickers?category=spot&symbol=BTCUSDT")
        ticker = data["result"]["list"][0]
        price = float(ticker["lastPrice"])
        timestamp_ms = int(data["time"])
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": timestamp_ms, 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_gemini(client: httpx.AsyncClient) -> Dict[str, Any]:
    """Fetch BTC-USD price from Gemini."""
    exchange = "Gemini"
    try:
        data = await _safe_get(client, "https://api.gemini.com/v1/pubticker/btcusd")
        price = float(data["last"])
        timestamp_ms = int(data["volume"]["timestamp"])
        return {
            "exchange": exchange, 
            "price": price, 
            "timestamp_ms": timestamp_ms, 
            "ok": True, 
            "error": None
        }
    except Exception as e:
        return {
            "exchange": exchange, 
            "price": 0.0, 
            "timestamp_ms": int(time.time() * 1000), 
            "ok": False, 
            "error": str(e)
        }

async def fetch_all_btc_prices() -> List[Dict[str, Any]]:
    """Fetch current BTC/USD spot prices from the 6 basket exchanges + Binance in parallel."""
    headers = {
        "User-Agent": "Aguara Trading Bot/1.0"
    }
    async with httpx.AsyncClient(headers=headers, timeout=5.0) as client:
        tasks = [
            fetch_coinbase(client),
            fetch_kraken(client),
            fetch_bitstamp(client),
            fetch_okx(client),
            fetch_bybit(client),
            fetch_gemini(client),
            fetch_binance(client)
        ]
        results = await asyncio.gather(*tasks)
        return list(results)

if __name__ == "__main__":
    async def main():
        prices = await fetch_all_btc_prices()
        for p in prices:
            print(p)
    
    asyncio.run(main())
