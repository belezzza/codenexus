"""
CodeNexus AI - Kod Analiz ve Duzeltme Motoru
AI'dan yapilandirilmis JSON yanit alir, parse eder,
sadece hata satirini degistirerek yeni kodu olusturur.
"""

import json
import re
import logging
from dataclasses import dataclass

from providers.base_provider import AnalysisResult
from router import SmartRouter
import config

logger = logging.getLogger("codenexus.engine")


@dataclass
class CodeFix:
    """Tek bir satir duzeltmesini temsil eder."""
    hata_satir: int
    orijinal_kod: str
    duzeltilmis_kod: str
    aciklama: str


@dataclass
class FixResult:
    """Motor tarafindan donen tam sonuc."""
    success: bool
    original_code: str
    fixed_code: str
    fix: CodeFix | None
    provider: str
    model: str
    response_time_ms: float
    error: str | None = None


@dataclass
class RestructureResult:
    """Yeniden yapilandirma isleminden donen sonuc."""
    success: bool
    original_code: str
    restructured_code: str
    provider: str
    model: str
    response_time_ms: float
    error: str | None = None


class CodeEngine:
    """
    Kod analiz ve duzeltme motoru.
    
    Is akisi:
      1. Kullanicidan kod alir
      2. Router uzerinden AI'ya gonderir (JSON format talep eder)
      3. AI yanitini parse edip dogrular
      4. Sadece hata satirini degistirerek yeni kodu olusturur
      5. Orijinal vs duzeltilmis karsilastirmasini doner
    """

    def __init__(self, router: SmartRouter):
        self._router = router

    async def fix_code(self, code: str, language: str = "python", 
                       error_line: int | None = None, error_hint: str | None = None) -> FixResult:
        """
        Kodu analiz edip tek satir duzeltme uygular.
        
        Args:
            code: Analiz edilecek kaynak kod
            language: Programlama dili
            error_line: Kullanici tarafindan belirtilmiş tahmini hata satiri (opsiyonel)
            error_hint: Kullanicidan ek hata açıklaması (opsiyonel)
            
        Returns:
            FixResult: Orijinal ve duzeltilmis kod karsilastirmasi
        """
        # 1. Kodu numaralandir (AI'nin satir numarasini dogru bulabilmesi icin)
        numbered_code = self._add_line_numbers(code)

        # 2. Opsiyonel ipuçlarını system prompt'a ekle
        system_prompt = config.FIX_SYSTEM_PROMPT
        if error_line or error_hint:
            system_prompt += "\n\nEk İpuçları (Kullanıcıdan):"
            if error_line:
                system_prompt += f"\n- Kullanıcı şundan şüpheleniyor, hata satırı: {error_line}"
            if error_hint:
                system_prompt += f"\n- Hata Açıklaması: {error_hint}"
            system_prompt += "\nLütfen analizinde bu ipuçlarına odaklan ve özellikle o satırı/problemi düzeltmeye çalış. Ancak yine de kodun genel doğruluğunu kontrol et."

        # 3. Router uzerinden AI'ya gonder
        logger.info(f"Kod analiz ediliyor ({len(code)} karakter, {language})")
        result = await self._router.analyze_with_prompt(
            code=numbered_code,
            language=language,
            system_prompt=system_prompt,
        )

        if not result.success:
            return FixResult(
                success=False,
                original_code=code,
                fixed_code=code,
                fix=None,
                provider=result.provider_name,
                model=result.model,
                response_time_ms=result.response_time_ms,
                error=result.error,
            )

        # 4. AI yanitini parse et
        fix = self._parse_ai_response(result.content)
        if fix is None:
            return FixResult(
                success=False,
                original_code=code,
                fixed_code=code,
                fix=None,
                provider=result.provider_name,
                model=result.model,
                response_time_ms=result.response_time_ms,
                error="AI yanitindan JSON parse edilemedi",
            )

        # 5. Satir numarasini logla ama gecersizse hata firlatma (bilgi amacli tutulur)
        lines = code.splitlines()
        if fix.hata_satir < 1 or fix.hata_satir > len(lines):
            logger.warning(f"AI tarafindan donen hata satiri gecersiz: {fix.hata_satir} (toplam {len(lines)} satir)")
            fix.hata_satir = 0

        # 6. Tum kodu duzeltilmis_kod ile degistir
        # AI bazen yanlislikla markdown bloklarini json/xml icine koyabilir
        fixed_code = fix.duzeltilmis_kod.strip()
        if fixed_code.startswith("```"):
            flines = fixed_code.splitlines()
            if flines and flines[0].startswith("```"):
                flines.pop(0)
            if flines and flines[-1].startswith("```"):
                flines.pop(-1)
            fixed_code = "\n".join(flines).strip()

        logger.info(
            f"Duzeltme uyguland: satir {fix.hata_satir}, "
            f"provider: {result.provider_name}, sure: {result.response_time_ms:.0f}ms"
        )

        return FixResult(
            success=True,
            original_code=code,
            fixed_code=fixed_code,
            fix=fix,
            provider=result.provider_name,
            model=result.model,
            response_time_ms=result.response_time_ms,
        )

    async def restructure_code(self, code: str, language: str = "python") -> RestructureResult:
        """
        Kodu analiz edip genel mantigi bozmadan yeniden yapilandirir (refactor).
        
        Args:
            code: Duzenlenecek kaynak kod
            language: Programlama dili
            
        Returns:
            RestructureResult: Orijinal ve yeniden yapilandirilmis kod
        """
        logger.info(f"Kod yeniden yapilandiriliyor ({len(code)} karakter, {language})")
        
        # Router uzerinden AI'ya ozel refactor prompt'u ile gonder
        result = await self._router.analyze_with_prompt(
            code=code,
            language=language,
            system_prompt=config.RESTRUCTURE_SYSTEM_PROMPT,
        )

        if not result.success:
            return RestructureResult(
                success=False,
                original_code=code,
                restructured_code=code,
                provider=result.provider_name,
                model=result.model,
                response_time_ms=result.response_time_ms,
                error=result.error,
            )

        # AI'dan gelen cevap direkt olarak yeni kod olmalidir
        # Markdown kod bloklarini temizle (```python ... ```)
        restructured_code = result.content.strip()
        if restructured_code.startswith("```"):
            lines = restructured_code.splitlines()
            if lines and lines[0].startswith("```"):
                lines.pop(0)
            if lines and lines[-1].startswith("```"):
                lines.pop(-1)
            restructured_code = "\n".join(lines).strip()
        
        logger.info(
            f"Yeniden yapilandirma basarili, "
            f"provider: {result.provider_name}, sure: {result.response_time_ms:.0f}ms"
        )

        return RestructureResult(
            success=True,
            original_code=code,
            restructured_code=restructured_code,
            provider=result.provider_name,
            model=result.model,
            response_time_ms=result.response_time_ms,
        )

    # -- Yardimci Metodlar -------------------------------------------

    @staticmethod
    def _add_line_numbers(code: str) -> str:
        """Koda satir numaralari ekler."""
        lines = code.splitlines()
        numbered = [f"{i+1}: {line}" for i, line in enumerate(lines)]
        return "\n".join(numbered)

    @staticmethod
    def _parse_ai_response(content: str) -> CodeFix | None:
        """
        AI yanitindan XML etiketlerini cikarir. JSON'un kacis hatalarina karsi tam guvenlidir.
        """
        def extract_tag(tag: str, text: str, default: str = "") -> str:
            # Tagin icinde olabilecek ozellikleri (lang="python" vb.) tolere etmek icin [^>]*
            pattern = rf"<{tag}[^>]*>(.*?)</{tag}>"
            match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            return match.group(1).strip() if match else default

        logger.info(f"--- AI RAW CONTENT START ---\n{content}\n--- AI RAW CONTENT END ---")

        # Eger hic XML tagi yoksa, fallback olarak JSON denemesi
        if "<duzeltilmis_kod>" not in content.lower() and "<hata_satir>" not in content.lower():
            if content.strip().startswith("{") and content.strip().endswith("}"):
                try:
                    import json
                    data = json.loads(content.strip())
                    return CodeFix(
                        hata_satir=int(data.get("hata_satir", 0)),
                        orijinal_kod=str(data.get("orijinal_kod", "")),
                        duzeltilmis_kod=str(data.get("duzeltilmis_kod", "")),
                        aciklama=str(data.get("aciklama", "")),
                    )
                except Exception:
                    pass
            
            # JSON da degilse ve XML de yoksa, dogrudan formatlanmis kod donmus demektir
            logger.warning("AI formati tamamen bozdu, dogrudan kod cikarimi yapiliyor.")
            return CodeFix(
                hata_satir=0,
                orijinal_kod="",
                duzeltilmis_kod=content.strip(),
                aciklama="Yapay zeka yapısal etiketleri atlayıp doğrudan kodu dönüştürdü. Kod satırı detayı mevcut değil."
            )

        try:
            hata_satir_str = extract_tag("hata_satir", content, "0")
            hata_satir_match = re.search(r'\d+', hata_satir_str)
            hata_satir = int(hata_satir_match.group(0)) if hata_satir_match else 0

            return CodeFix(
                hata_satir=hata_satir,
                orijinal_kod=extract_tag("orijinal_kod", content),
                duzeltilmis_kod=extract_tag("duzeltilmis_kod", content),
                aciklama=extract_tag("aciklama", content),
            )
        except Exception as e:
            logger.error(f"XML parse basarisiz ({str(e)}). AI yaniti:\n{content[:500]}")
            return None
