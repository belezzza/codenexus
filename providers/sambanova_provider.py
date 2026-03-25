"""
CodeNexus AI - SambaNova Provider
SambaNova API üzerinden kod analizi yapan provider.
OpenAI-uyumlu API kullanır.
"""

import time
import logging

from openai import AsyncOpenAI
from .base_provider import BaseProvider, AnalysisResult
import config

logger = logging.getLogger("codenexus.sambanova")


class SambaNovaProvider(BaseProvider):
    """SambaNova AI provider (OpenAI-compatible API)."""

    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=config.SAMBANOVA_API_KEY,
            base_url=config.SAMBANOVA_BASE_URL,
        )
        self._model = config.SAMBANOVA_MODEL

    @property
    def name(self) -> str:
        return "sambanova"

    async def analyze_code(self, code: str, language: str = "python") -> AnalysisResult:
        """Kodu SambaNova API'sine gönderip analiz sonucunu döner."""
        start = time.perf_counter()
        try:
            user_message = f"Dil: {language}\n\nKod:\n```{language}\n{code}\n```"

            completion = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": config.SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.2,
                max_tokens=4096,
            )

            elapsed_ms = (time.perf_counter() - start) * 1000
            content = completion.choices[0].message.content

            logger.info(f"SambaNova yanıt süresi: {elapsed_ms:.0f}ms")
            return AnalysisResult(
                provider_name=self.name,
                model=self._model,
                content=content,
                response_time_ms=elapsed_ms,
                success=True,
            )

        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(f"SambaNova hatası: {e}")
            return AnalysisResult(
                provider_name=self.name,
                model=self._model,
                content="",
                response_time_ms=elapsed_ms,
                success=False,
                error=str(e),
            )

    async def analyze_code_with_prompt(
        self, code: str, language: str, system_prompt: str
    ) -> AnalysisResult:
        """Özel sistem prompt'u ile kod analizi yapar."""
        start = time.perf_counter()
        try:
            user_message = f"Dil: {language}\n\n{code}"
            completion = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.1,
                max_tokens=2048,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            content = completion.choices[0].message.content
            logger.info(f"SambaNova (custom prompt) yanıt süresi: {elapsed_ms:.0f}ms")
            return AnalysisResult(
                provider_name=self.name, model=self._model,
                content=content, response_time_ms=elapsed_ms, success=True,
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(f"SambaNova hatası: {e}")
            return AnalysisResult(
                provider_name=self.name, model=self._model,
                content="", response_time_ms=elapsed_ms, success=False, error=str(e),
            )

    async def ping(self) -> float:
        """SambaNova API'sine küçük bir test isteği gönderip yanıt süresini ölçer."""
        start = time.perf_counter()
        try:
            await self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": "Merhaba"}],
                temperature=0,
                max_tokens=5,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(f"SambaNova ping: {elapsed_ms:.0f}ms")
            return elapsed_ms
        except Exception as e:
            logger.error(f"SambaNova ping hatası: {e}")
            return float("inf")
