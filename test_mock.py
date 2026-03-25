"""
CodeNexus AI - Mock Test
Gercek API cagrisi yapmadan router'i test eder.
Mock provider'lar ile hiz testi, failover ve JSON kaydi dogrulanir.
"""

import asyncio
import json
import random
import time
import logging
import sys
import os
from pathlib import Path

# UTF-8 encoding for Windows console
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.stdout.reconfigure(encoding="utf-8")

# Proje kok dizinini path'e ekle
sys.path.insert(0, str(Path(__file__).parent))

from providers.base_provider import BaseProvider, AnalysisResult
from router import SmartRouter
import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("codenexus.test")


# -- Mock Provider'lar ----------------------------------------

class MockGroqProvider(BaseProvider):
    """Groq'u simule eden mock provider."""

    def __init__(self, ping_ms: float = 150, fail: bool = False):
        self._ping_ms = ping_ms
        self._fail = fail

    @property
    def name(self) -> str:
        return "groq"

    async def analyze_code(self, code: str, language: str = "python") -> AnalysisResult:
        if self._fail:
            return AnalysisResult(
                provider_name=self.name,
                model="llama-3.3-70b-versatile",
                content="",
                response_time_ms=0,
                success=False,
                error="Mock Groq hatasi: baglanti reddedildi",
            )
        await asyncio.sleep(self._ping_ms / 1000)
        return AnalysisResult(
            provider_name=self.name,
            model="llama-3.3-70b-versatile",
            content=f"[MOCK GROQ YANITI]\n\n"
                    f"**Hatalar:**\n"
                    f"1. Satir 2: Parantez eksik -- print('hello' -> print('hello')\n\n"
                    f"**Duzeltilmis Kod:**\n"
                    f"```{language}\ndef hello():\n    print('hello')\n    return 1\n```",
            response_time_ms=self._ping_ms + random.uniform(10, 50),
            success=True,
        )

    async def ping(self) -> float:
        if self._fail:
            return float("inf")
        await asyncio.sleep(self._ping_ms / 1000)
        return self._ping_ms + random.uniform(-10, 10)


class MockSambaNovaProvider(BaseProvider):
    """SambaNova'yi simule eden mock provider."""

    def __init__(self, ping_ms: float = 300, fail: bool = False):
        self._ping_ms = ping_ms
        self._fail = fail

    @property
    def name(self) -> str:
        return "sambanova"

    async def analyze_code(self, code: str, language: str = "python") -> AnalysisResult:
        if self._fail:
            return AnalysisResult(
                provider_name=self.name,
                model="Qwen3-235B",
                content="",
                response_time_ms=0,
                success=False,
                error="Mock SambaNova hatasi: zaman asimi",
            )
        await asyncio.sleep(self._ping_ms / 1000)
        return AnalysisResult(
            provider_name=self.name,
            model="Qwen3-235B",
            content=f"[MOCK SAMBANOVA YANITI]\n\n"
                    f"**Hatalar:**\n"
                    f"1. Satir 2: Parantez kapatilmamis -- print('hello' -> print('hello')\n\n"
                    f"**Duzeltilmis Kod:**\n"
                    f"```{language}\ndef hello():\n    print('hello')\n    return 1\n```",
            response_time_ms=self._ping_ms + random.uniform(10, 50),
            success=True,
        )

    async def ping(self) -> float:
        if self._fail:
            return float("inf")
        await asyncio.sleep(self._ping_ms / 1000)
        return self._ping_ms + random.uniform(-10, 10)


# -- Test Senaryolari ------------------------------------------

TEST_CODE = """def hello():
  print('hello'
  return 1
"""


async def test_1_fastest_provider_selection():
    """Test 1: Groq daha hizli -> Groq secilmeli."""
    print("\n" + "=" * 60)
    print("TEST 1: En Hizli Provider Secimi")
    print("  Groq: 150ms, SambaNova: 300ms -> Groq secilmeli")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_test1.json"

    groq = MockGroqProvider(ping_ms=150)
    samba = MockSambaNovaProvider(ping_ms=300)
    r = SmartRouter([groq, samba])

    await r._ping_all()
    status = r.get_status()
    print(f"\n  Router durumu: {json.dumps(status, indent=2, ensure_ascii=False)}")

    result = await r.analyze(TEST_CODE, "python")
    print(f"\n  Secilen provider: {result.provider_name}")
    print(f"  Yanit suresi: {result.response_time_ms:.0f}ms")
    print(f"  Basarili: {result.success}")

    assert result.provider_name == "groq", f"Beklenen 'groq', alinan '{result.provider_name}'"
    assert result.success is True
    print("\n  [OK] TEST 1 BASARILI")


async def test_2_failover():
    """Test 2: Groq cokmus -> SambaNova'ya failover yapilmali."""
    print("\n" + "=" * 60)
    print("TEST 2: Failover Mekanizmasi")
    print("  Groq: COKMUS, SambaNova: 200ms -> SambaNova'ya gecilmeli")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_test2.json"

    groq = MockGroqProvider(ping_ms=100, fail=True)
    samba = MockSambaNovaProvider(ping_ms=200)
    r = SmartRouter([groq, samba])

    await r._ping_all()
    status = r.get_status()
    print(f"\n  Router durumu: {json.dumps(status, indent=2, ensure_ascii=False)}")

    result = await r.analyze(TEST_CODE, "python")
    print(f"\n  Secilen provider: {result.provider_name}")
    print(f"  Basarili: {result.success}")

    assert result.provider_name == "sambanova", f"Beklenen 'sambanova', alinan '{result.provider_name}'"
    assert result.success is True
    print("\n  [OK] TEST 2 BASARILI")


async def test_3_all_providers_down():
    """Test 3: Ikisi de cokmus -> hata mesaji donmeli."""
    print("\n" + "=" * 60)
    print("TEST 3: Tum Provider'lar Cokmus")
    print("  Groq: COKMUS, SambaNova: COKMUS -> hata mesaji donmeli")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_test3.json"

    groq = MockGroqProvider(fail=True)
    samba = MockSambaNovaProvider(fail=True)
    r = SmartRouter([groq, samba])

    await r._ping_all()
    result = await r.analyze(TEST_CODE, "python")
    print(f"\n  Secilen provider: {result.provider_name}")
    print(f"  Basarili: {result.success}")
    print(f"  Hata: {result.error}")

    assert result.success is False
    assert result.provider_name == "none"
    print("\n  [OK] TEST 3 BASARILI")


async def test_4_speed_log_json():
    """Test 4: Hiz verilerinin JSON dosyasina kaydedildigini dogrula."""
    print("\n" + "=" * 60)
    print("TEST 4: JSON Hiz Kaydi")
    print("=" * 60)

    log_file = "speed_log_test4.json"
    config.SPEED_LOG_FILE = log_file

    Path(log_file).unlink(missing_ok=True)

    groq = MockGroqProvider(ping_ms=120)
    samba = MockSambaNovaProvider(ping_ms=250)
    r = SmartRouter([groq, samba])

    for i in range(3):
        await r._ping_all()

    with open(log_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"\n  Kayit sayisi: {len(data)}")
    print(f"  Son kayit: {json.dumps(data[-1], indent=2, ensure_ascii=False)}")

    assert len(data) == 3, f"Beklenen 3 kayit, alinan {len(data)}"
    assert "groq" in data[0]["latencies"]
    assert "sambanova" in data[0]["latencies"]
    assert data[0]["fastest"] == "groq"
    print("\n  [OK] TEST 4 BASARILI")


async def test_5_sambanova_faster():
    """Test 5: SambaNova daha hizli -> SambaNova secilmeli."""
    print("\n" + "=" * 60)
    print("TEST 5: SambaNova Daha Hizli")
    print("  Groq: 400ms, SambaNova: 100ms -> SambaNova secilmeli")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_test5.json"

    groq = MockGroqProvider(ping_ms=400)
    samba = MockSambaNovaProvider(ping_ms=100)
    r = SmartRouter([groq, samba])

    await r._ping_all()
    result = await r.analyze(TEST_CODE, "python")
    print(f"\n  Secilen provider: {result.provider_name}")
    print(f"  Yanit suresi: {result.response_time_ms:.0f}ms")

    assert result.provider_name == "sambanova", f"Beklenen 'sambanova', alinan '{result.provider_name}'"
    assert result.success is True
    print("\n  [OK] TEST 5 BASARILI")


# -- Ana Calistirici -------------------------------------------

async def main():
    print("\n" + "=" * 60)
    print("  CodeNexus AI -- Mock Test Suite")
    print("=" * 60)

    tests = [
        test_1_fastest_provider_selection,
        test_2_failover,
        test_3_all_providers_down,
        test_4_speed_log_json,
        test_5_sambanova_faster,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            await test()
            passed += 1
        except AssertionError as e:
            print(f"\n  [FAIL]: {e}")
            failed += 1
        except Exception as e:
            print(f"\n  [ERROR]: {e}")
            failed += 1

    print("\n" + "=" * 60)
    print(f"  SONUC: {passed} basarili, {failed} basarisiz / toplam {len(tests)} test")
    print("=" * 60)

    # Test dosyalarini temizle
    for i in range(1, 6):
        Path(f"speed_log_test{i}.json").unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(main())
