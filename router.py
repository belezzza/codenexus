"""
CodeNexus AI - Akıllı Router
Her 60 saniyede bir her iki API'ye ping atıp hızını ölçer.
Yeni istek geldiğinde en hızlı provider'ı kullanır.
Bir provider çalışmazsa diğerine otomatik geçer (failover).
Hız verilerini JSON dosyasına kaydeder.
"""

import asyncio
import json
import time
import logging
from datetime import datetime, timezone
from pathlib import Path

from providers.base_provider import BaseProvider, AnalysisResult
import config

logger = logging.getLogger("codenexus.router")


class SmartRouter:
    """
    İki AI provider arasında hız bazlı otomatik seçim yapan router.
    
    Özellikler:
      - Periyodik ping (varsayılan 60 sn)
      - En hızlı provider'ı seçme
      - Failover (biri çalışmazsa diğerine geçiş)
      - Hız verilerini JSON'a kaydetme
    """

    def __init__(self, providers: list[BaseProvider]):
        self._providers: dict[str, BaseProvider] = {p.name: p for p in providers}
        self._latencies: dict[str, float] = {p.name: float("inf") for p in providers}
        self._ping_task: asyncio.Task | None = None
        self._speed_log_path = Path(config.SPEED_LOG_FILE)
        self._speed_history: list[dict] = []
        self._load_speed_history()

    # ── Yaşam Döngüsü ──────────────────────────────────────

    async def start(self):
        """Router'ı başlat: ilk ping'i yap ve periyodik döngüyü aç."""
        logger.info("Router başlatılıyor...")
        await self._ping_all()
        self._ping_task = asyncio.create_task(self._ping_loop())
        logger.info("Router aktif ✓")

    async def stop(self):
        """Router'ı durdur: periyodik ping döngüsünü kapat."""
        if self._ping_task:
            self._ping_task.cancel()
            try:
                await self._ping_task
            except asyncio.CancelledError:
                pass
        self._save_speed_history()
        logger.info("Router durduruldu.")

    # ── Ana İşlev: Kod Analizi ──────────────────────────────

    async def analyze(self, code: str, language: str = "python") -> AnalysisResult:
        """
        Kodu en hızlı provider'a gönderir.
        Başarısız olursa diğer provider'a failover yapar.
        """
        ordered = self._get_providers_by_speed()

        for provider in ordered:
            logger.info(f"Deneniyor: {provider.name} (son ping: {self._latencies[provider.name]:.0f}ms)")
            result = await provider.analyze_code(code, language)

            if result.success:
                logger.info(
                    f"✓ {provider.name} başarılı — {result.response_time_ms:.0f}ms"
                )
                return result
            else:
                logger.warning(
                    f"✗ {provider.name} başarısız: {result.error} — failover yapılıyor"
                )

        # Hepsi başarısız
        return self._all_failed_result()

    async def analyze_with_prompt(
        self, code: str, language: str = "python", system_prompt: str = ""
    ) -> AnalysisResult:
        """
        Özel sistem prompt'u ile kodu en hızlı provider'a gönderir.
        Failover mekanizması aynen çalışır.
        """
        ordered = self._get_providers_by_speed()

        for provider in ordered:
            logger.info(f"Deneniyor: {provider.name} (son ping: {self._latencies[provider.name]:.0f}ms)")
            result = await provider.analyze_code_with_prompt(code, language, system_prompt)

            if result.success:
                logger.info(
                    f"✓ {provider.name} başarılı — {result.response_time_ms:.0f}ms"
                )
                return result
            else:
                logger.warning(
                    f"✗ {provider.name} başarısız: {result.error} — failover yapılıyor"
                )

        return self._all_failed_result()

    @staticmethod
    def _all_failed_result() -> AnalysisResult:
        return AnalysisResult(
            provider_name="none",
            model="",
            content="Tüm AI provider'lar şu anda kullanılamıyor. Lütfen daha sonra tekrar deneyin.",
            response_time_ms=0,
            success=False,
            error="Tüm provider'lar başarısız oldu",
        )

    # ── Ping Mekanizması ────────────────────────────────────

    async def _ping_loop(self):
        """Her PING_INTERVAL_SECONDS saniyede bir tüm provider'lara ping atar."""
        while True:
            await asyncio.sleep(config.PING_INTERVAL_SECONDS)
            await self._ping_all()

    async def _ping_all(self):
        """Tüm provider'lara paralel ping atıp latency değerlerini günceller."""
        logger.info("Tüm provider'lara ping atılıyor...")

        tasks = {
            name: asyncio.create_task(provider.ping())
            for name, provider in self._providers.items()
        }

        for name, task in tasks.items():
            try:
                latency = await asyncio.wait_for(task, timeout=config.REQUEST_TIMEOUT_SECONDS)
                self._latencies[name] = latency
            except (asyncio.TimeoutError, Exception) as e:
                logger.error(f"{name} ping zaman aşımı: {e}")
                self._latencies[name] = float("inf")

        # Hız verilerini kaydet
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "latencies": {
                name: round(lat, 2) if lat != float("inf") else None
                for name, lat in self._latencies.items()
            },
            "fastest": self._get_fastest_name(),
        }
        self._speed_history.append(record)
        self._save_speed_history()

        logger.info(f"Ping sonuçları: {self._latencies} → En hızlı: {record['fastest']}")

    # ── Yardımcı Metodlar ───────────────────────────────────

    def _get_providers_by_speed(self) -> list[BaseProvider]:
        """Provider'ları hızlarına göre sıralar (en hızlı önce)."""
        sorted_names = sorted(self._latencies, key=lambda n: self._latencies[n])
        return [self._providers[n] for n in sorted_names]

    def _get_fastest_name(self) -> str | None:
        """En hızlı provider'ın adını döner."""
        fastest = min(self._latencies, key=lambda n: self._latencies[n])
        if self._latencies[fastest] == float("inf"):
            return None
        return fastest

    def get_status(self) -> dict:
        """Router'ın anlık durumunu döner."""
        return {
            "providers": {
                name: {
                    "latency_ms": round(lat, 2) if lat != float("inf") else None,
                    "available": lat != float("inf"),
                }
                for name, lat in self._latencies.items()
            },
            "fastest": self._get_fastest_name(),
            "ping_interval_seconds": config.PING_INTERVAL_SECONDS,
            "total_pings_recorded": len(self._speed_history),
        }

    # ── JSON Hız Kaydı ──────────────────────────────────────

    def _load_speed_history(self):
        """Önceki hız kayıtlarını JSON'dan yükler."""
        if self._speed_log_path.exists():
            try:
                with open(self._speed_log_path, "r", encoding="utf-8") as f:
                    self._speed_history = json.load(f)
                logger.info(f"{len(self._speed_history)} adet önceki hız kaydı yüklendi.")
            except (json.JSONDecodeError, IOError) as e:
                logger.warning(f"Hız kaydı okunamadı, sıfırdan başlanıyor: {e}")
                self._speed_history = []

    def _save_speed_history(self):
        """Hız kayıtlarını JSON dosyasına yazar."""
        try:
            with open(self._speed_log_path, "w", encoding="utf-8") as f:
                json.dump(self._speed_history, f, indent=2, ensure_ascii=False)
        except IOError as e:
            logger.error(f"Hız kaydı yazılamadı: {e}")
