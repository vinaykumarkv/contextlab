import asyncio
import time
from collections import deque
from typing import Deque, Dict, List

# Simple thread‑safe in‑memory store for captured request logs

class RequestLog:
    def __init__(self, *, timestamp: float, model: str, token_breakdown: Dict[str, int], latency_ms: float, saved_tokens: int = 0):
        self.timestamp = timestamp
        self.model = model
        self.token_breakdown = token_breakdown
        self.latency_ms = latency_ms
        self.saved_tokens = saved_tokens

    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp,
            "model": self.model,
            "token_breakdown": self.token_breakdown,
            "latency_ms": self.latency_ms,
            "saved_tokens": self.saved_tokens,
        }

class InMemoryStore:
    def __init__(self, maxlen: int = 200):
        self._logs: Deque[RequestLog] = deque(maxlen=maxlen)
        self._lock = asyncio.Lock()

    async def add(self, log: RequestLog) -> None:
        async with self._lock:
            self._logs.append(log)

    async def get_latest(self, limit: int = 50) -> List[Dict]:
        async with self._lock:
            # newest first
            return [log.to_dict() for log in list(self._logs)[-limit:]][::-1]

    async def clear(self) -> None:
        async with self._lock:
            self._logs.clear()

# Global store instance used by the app
store = InMemoryStore()
