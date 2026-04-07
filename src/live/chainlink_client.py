"""Chainlink BTC/USD oracle reader.

Reads the Chainlink BTC/USD aggregator on Ethereum mainnet.
This is the EXACT price Polymarket BTC up/down markets resolve against.

Aggregator address: 0xF4030086522a5bEEa4988F8cA5B36dbC97BeE88c
- Decimals: 8 (price is in 8 fixed-point)
- Heartbeat: 1 hour (forced update if no deviation triggers)
- Deviation threshold: 0.5% (any node-aggregated price >0.5% off current
  triggers an early update)

Public RPC endpoints used (rotate on failure):
- https://eth.llamarpc.com
- https://ethereum-rpc.publicnode.com
- https://rpc.ankr.com/eth
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Iterable

from web3 import Web3
from web3.exceptions import ContractLogicError

logger = logging.getLogger(__name__)

BTC_USD_AGGREGATOR = Web3.to_checksum_address("0xF4030086522a5bEEa4988F8cA5B36dbC97BeE88c")

# Minimal ABI for Chainlink AggregatorV3Interface
AGGREGATOR_ABI = [
    {
        "inputs": [],
        "name": "decimals",
        "outputs": [{"internalType": "uint8", "name": "", "type": "uint8"}],
        "stateMutability": "view", "type": "function",
    },
    {
        "inputs": [],
        "name": "latestRoundData",
        "outputs": [
            {"internalType": "uint80", "name": "roundId", "type": "uint80"},
            {"internalType": "int256", "name": "answer", "type": "int256"},
            {"internalType": "uint256", "name": "startedAt", "type": "uint256"},
            {"internalType": "uint256", "name": "updatedAt", "type": "uint256"},
            {"internalType": "uint80", "name": "answeredInRound", "type": "uint80"},
        ],
        "stateMutability": "view", "type": "function",
    },
    {
        "inputs": [{"internalType": "uint80", "name": "_roundId", "type": "uint80"}],
        "name": "getRoundData",
        "outputs": [
            {"internalType": "uint80", "name": "roundId", "type": "uint80"},
            {"internalType": "int256", "name": "answer", "type": "int256"},
            {"internalType": "uint256", "name": "startedAt", "type": "uint256"},
            {"internalType": "uint256", "name": "updatedAt", "type": "uint256"},
            {"internalType": "uint80", "name": "answeredInRound", "type": "uint80"},
        ],
        "stateMutability": "view", "type": "function",
    },
]

DEFAULT_RPC_ENDPOINTS = [
    "https://eth.llamarpc.com",
    "https://ethereum-rpc.publicnode.com",
    "https://rpc.ankr.com/eth",
    "https://eth.drpc.org",
    "https://1rpc.io/eth",
]


@dataclass
class ChainlinkRound:
    round_id: int
    price: float  # USD per BTC
    started_at: int  # unix seconds
    updated_at: int  # unix seconds
    answered_in_round: int

    @property
    def age_s(self) -> int:
        return max(0, int(time.time()) - self.updated_at)


class ChainlinkClient:
    """Reads the Chainlink BTC/USD aggregator with RPC fallback."""

    def __init__(
        self,
        rpc_endpoints: Iterable[str] | None = None,
        request_timeout: float = 10.0,
    ) -> None:
        self.rpc_endpoints = list(rpc_endpoints) if rpc_endpoints else list(DEFAULT_RPC_ENDPOINTS)
        self.request_timeout = request_timeout
        self._w3: Web3 | None = None
        self._contract = None
        self._decimals: int | None = None
        self._connect()

    def _connect(self) -> None:
        """Try each RPC until one works."""
        for url in self.rpc_endpoints:
            try:
                w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": self.request_timeout}))
                if w3.is_connected():
                    self._w3 = w3
                    self._contract = w3.eth.contract(
                        address=BTC_USD_AGGREGATOR, abi=AGGREGATOR_ABI,
                    )
                    self._decimals = self._contract.functions.decimals().call()
                    logger.info(f"Connected to {url}, decimals={self._decimals}")
                    return
            except Exception as e:
                logger.warning(f"RPC {url} failed: {e}")
        raise RuntimeError(f"All RPC endpoints failed: {self.rpc_endpoints}")

    def latest_round(self) -> ChainlinkRound:
        """Read the latest round data. Returns ChainlinkRound."""
        try:
            data = self._contract.functions.latestRoundData().call()
        except (ContractLogicError, Exception) as e:
            logger.warning(f"latestRoundData failed: {e}; reconnecting")
            self._connect()
            data = self._contract.functions.latestRoundData().call()

        round_id, answer, started_at, updated_at, answered_in_round = data
        price = answer / (10 ** (self._decimals or 8))
        return ChainlinkRound(
            round_id=int(round_id),
            price=float(price),
            started_at=int(started_at),
            updated_at=int(updated_at),
            answered_in_round=int(answered_in_round),
        )

    def get_round(self, round_id: int) -> ChainlinkRound | None:
        """Read a historical round by ID. Returns None if not found."""
        try:
            data = self._contract.functions.getRoundData(round_id).call()
        except Exception as e:
            logger.debug(f"getRoundData({round_id}) failed: {e}")
            return None
        rid, answer, started_at, updated_at, answered_in_round = data
        if updated_at == 0:
            return None
        return ChainlinkRound(
            round_id=int(rid),
            price=float(answer) / (10 ** (self._decimals or 8)),
            started_at=int(started_at),
            updated_at=int(updated_at),
            answered_in_round=int(answered_in_round),
        )

    def deviation_bps(self, other_price: float) -> float:
        """Compute basis-point deviation from current Chainlink price.

        Positive = other_price is higher than Chainlink (Chainlink will need to revise up).
        """
        round_data = self.latest_round()
        if round_data.price == 0:
            return 0.0
        return ((other_price - round_data.price) / round_data.price) * 10_000


# Cached singleton for the live pipeline
_singleton: ChainlinkClient | None = None


def get_client() -> ChainlinkClient:
    global _singleton
    if _singleton is None:
        _singleton = ChainlinkClient()
    return _singleton


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    client = ChainlinkClient()
    round_data = client.latest_round()
    print(f"Round ID:    {round_data.round_id}")
    print(f"Price:       ${round_data.price:,.2f}")
    print(f"Updated at:  {round_data.updated_at} ({round_data.age_s}s ago)")
    print(f"Started at:  {round_data.started_at}")
