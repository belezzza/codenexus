"""
CodeNexus AI - Engine Mock Test
Gercek API cagrisi yapmadan engine'i test eder.
Mock provider'lar ile JSON parse, satir duzeltme ve failover dogrulanir.
"""

import asyncio
import json
import sys
import os
from pathlib import Path

if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).parent))

import logging
from providers.base_provider import BaseProvider, AnalysisResult
from router import SmartRouter
from engine import CodeEngine, CodeFix
import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("codenexus.test_engine")


# -- Mock Provider (JSON yanit doner) ----------------------------

class MockFixProvider(BaseProvider):
    """Engine testi icin JSON yanit donen mock provider."""

    def __init__(self, name_str: str = "mock_groq", ping_ms: float = 100,
                 json_response: dict | None = None, fail: bool = False,
                 raw_response: str | None = None):
        self._name = name_str
        self._ping_ms = ping_ms
        self._fail = fail
        self._json_response = json_response
        self._raw_response = raw_response

    @property
    def name(self) -> str:
        return self._name

    async def analyze_code(self, code: str, language: str = "python") -> AnalysisResult:
        return await self.analyze_code_with_prompt(code, language, "")

    async def analyze_code_with_prompt(
        self, code: str, language: str, system_prompt: str
    ) -> AnalysisResult:
        if self._fail:
            return AnalysisResult(
                provider_name=self.name, model="mock-model",
                content="", response_time_ms=0,
                success=False, error="Mock hata",
            )

        if self._raw_response is not None:
            content = self._raw_response
        elif self._json_response is not None:
            content = json.dumps(self._json_response, ensure_ascii=False)
        else:
            content = "{}"

        await asyncio.sleep(self._ping_ms / 1000)
        return AnalysisResult(
            provider_name=self.name, model="mock-model",
            content=content, response_time_ms=self._ping_ms,
            success=True,
        )

    async def ping(self) -> float:
        if self._fail:
            return float("inf")
        await asyncio.sleep(self._ping_ms / 1000)
        return self._ping_ms


# -- Test Senaryolari --------------------------------------------

HATALI_KOD = """def topla(a, b):
    return a * b
def cikar(a, b):
    return a - b"""


async def test_1_basarili_tek_satir_fix():
    """Test 1: AI dogru JSON doner -> satir duzeltilir."""
    print("\n" + "=" * 60)
    print("TEST 1: Basarili Tek Satir Duzeltme")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_engine_t1.json"

    mock_json = {
        "hata_satir": 2,
        "orijinal_kod": "    return a * b",
        "duzeltilmis_kod": "    return a + b",
        "aciklama": "Toplama fonksiyonu carpma yapiyordu, toplama olarak duzeltildi"
    }

    provider = MockFixProvider(json_response=mock_json, ping_ms=50)
    router = SmartRouter([provider])
    await router._ping_all()
    engine = CodeEngine(router)

    result = await engine.fix_code(HATALI_KOD, "python")

    print(f"\n  Basarili: {result.success}")
    print(f"  Provider: {result.provider}")
    print(f"  Hata satir: {result.fix.hata_satir}")
    print(f"  Orijinal: '{result.fix.orijinal_kod}'")
    print(f"  Duzeltme: '{result.fix.duzeltilmis_kod}'")
    print(f"  Aciklama: {result.fix.aciklama}")
    print(f"\n  --- Orijinal Kod ---")
    print(f"  {repr(result.original_code)}")
    print(f"\n  --- Duzeltilmis Kod ---")
    print(f"  {repr(result.fixed_code)}")

    assert result.success is True
    assert result.fix.hata_satir == 2
    assert "a + b" in result.fixed_code
    assert "a * b" not in result.fixed_code
    # Diger satirlar degismemeli
    assert "def topla(a, b):" in result.fixed_code
    assert "def cikar(a, b):" in result.fixed_code
    assert "return a - b" in result.fixed_code
    print("\n  [OK] TEST 1 BASARILI")


async def test_2_markdown_json_parse():
    """Test 2: AI markdown code block icinde JSON doner -> parse edilebilmeli."""
    print("\n" + "=" * 60)
    print("TEST 2: Markdown Code Block JSON Parse")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_engine_t2.json"

    raw = '''```json
{
  "hata_satir": 2,
  "orijinal_kod": "    return a * b",
  "duzeltilmis_kod": "    return a + b",
  "aciklama": "Carpma yerine toplama olmali"
}
```'''

    provider = MockFixProvider(raw_response=raw, ping_ms=50)
    router = SmartRouter([provider])
    await router._ping_all()
    engine = CodeEngine(router)

    result = await engine.fix_code(HATALI_KOD, "python")

    print(f"\n  Basarili: {result.success}")
    print(f"  Hata satir: {result.fix.hata_satir if result.fix else 'YOK'}")

    assert result.success is True
    assert result.fix is not None
    assert result.fix.hata_satir == 2
    print("\n  [OK] TEST 2 BASARILI")


async def test_3_gecersiz_satir_numarasi():
    """Test 3: AI gecersiz satir numarasi doner -> hata donmeli."""
    print("\n" + "=" * 60)
    print("TEST 3: Gecersiz Satir Numarasi")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_engine_t3.json"

    mock_json = {
        "hata_satir": 99,
        "orijinal_kod": "x = 1",
        "duzeltilmis_kod": "x = 2",
        "aciklama": "Yanlis satir"
    }

    provider = MockFixProvider(json_response=mock_json, ping_ms=50)
    router = SmartRouter([provider])
    await router._ping_all()
    engine = CodeEngine(router)

    result = await engine.fix_code(HATALI_KOD, "python")

    print(f"\n  Basarili: {result.success}")
    print(f"  Hata: {result.error}")

    assert result.success is False
    assert "Gecersiz satir" in result.error
    print("\n  [OK] TEST 3 BASARILI")


async def test_4_provider_hatasi_failover():
    """Test 4: Ilk provider cokmus -> ikincisi calismali."""
    print("\n" + "=" * 60)
    print("TEST 4: Engine Failover")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_engine_t4.json"

    mock_json = {
        "hata_satir": 2,
        "orijinal_kod": "    return a * b",
        "duzeltilmis_kod": "    return a + b",
        "aciklama": "Failover ile duzeltildi"
    }

    provider1 = MockFixProvider(name_str="groq", fail=True)
    provider2 = MockFixProvider(name_str="sambanova", json_response=mock_json, ping_ms=80)
    router = SmartRouter([provider1, provider2])
    await router._ping_all()
    engine = CodeEngine(router)

    result = await engine.fix_code(HATALI_KOD, "python")

    print(f"\n  Basarili: {result.success}")
    print(f"  Provider: {result.provider}")

    assert result.success is True
    assert result.provider == "sambanova"
    print("\n  [OK] TEST 4 BASARILI")


async def test_5_bozuk_json():
    """Test 5: AI bozuk JSON doner -> parse hatasi donmeli."""
    print("\n" + "=" * 60)
    print("TEST 5: Bozuk JSON Yanit")
    print("=" * 60)

    config.SPEED_LOG_FILE = "speed_log_engine_t5.json"

    provider = MockFixProvider(raw_response="Bu bir JSON degil, random text", ping_ms=50)
    router = SmartRouter([provider])
    await router._ping_all()
    engine = CodeEngine(router)

    result = await engine.fix_code(HATALI_KOD, "python")

    print(f"\n  Basarili: {result.success}")
    print(f"  Hata: {result.error}")

    assert result.success is False
    assert "parse" in result.error.lower()
    print("\n  [OK] TEST 5 BASARILI")


# -- Ana Calistirici -------------------------------------------

async def main():
    print("\n" + "=" * 60)
    print("  CodeNexus AI -- Engine Mock Test Suite")
    print("=" * 60)

    tests = [
        test_1_basarili_tek_satir_fix,
        test_2_markdown_json_parse,
        test_3_gecersiz_satir_numarasi,
        test_4_provider_hatasi_failover,
        test_5_bozuk_json,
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
            print(f"\n  [ERROR]: {type(e).__name__}: {e}")
            failed += 1

    print("\n" + "=" * 60)
    print(f"  SONUC: {passed} basarili, {failed} basarisiz / toplam {len(tests)} test")
    print("=" * 60)

    # Temizlik
    for i in range(1, 6):
        Path(f"speed_log_engine_t{i}.json").unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(main())
