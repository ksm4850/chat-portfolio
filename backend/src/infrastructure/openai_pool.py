"""OpenAI 호출(임베딩·LLM)이 함께 쓰는 연결 풀과, 쉬는 동안 연결·코드를 데워 두는 keep-warm.

운영 측정(2026-12-09): 새 연결로 호출하면 연결을 재사용할 때보다 200~300ms 늦다.
또 오래 쉬면 API 프로세스 메모리가 swap 으로 밀려 첫 질문이 2~3초 늦어진다.
keep-warm 은 실제 질문과 같은 임베딩 경로를 주기적으로 돌려 둘 다 막는다(1토큰, 월 $0.001 수준).
"""

import asyncio
import contextlib

import httpx2
from openai import DefaultAsyncHttpxClient

from src.infrastructure.embedding import Embedder, EmbeddingError
from src.infrastructure.logging import get_logger

logger = get_logger(__name__)

# keep-warm 간격보다 길어야 한다.
KEEPALIVE_EXPIRY_SECONDS = 120.0


def create_openai_http_client() -> httpx2.AsyncClient:
    # OpenAI SDK 는 httpx 가 아니라 httpx2 를 쓴다. 기본 유휴 연결 유지 시간은 5초다.
    return DefaultAsyncHttpxClient(
        limits=httpx2.Limits(
            max_connections=100,
            max_keepalive_connections=20,
            keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
        )
    )


class OpenAIKeepWarm:
    def __init__(self, embedder: Embedder, enabled: bool, interval_seconds: float) -> None:
        self._embedder = embedder
        self._enabled = enabled
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if not self._enabled or self._interval_seconds <= 0 or self._task is not None:
            return
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def _run(self) -> None:
        while True:
            try:
                await self._embedder.embed(["ping"])
            except EmbeddingError as exc:
                logger.warning("OpenAI keep-warm 실패", extra={"error": str(exc)})
            await asyncio.sleep(self._interval_seconds)
