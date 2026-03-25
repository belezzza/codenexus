"""
CodeNexus AI - Base Provider (Abstract)
Tüm AI provider'ların uyması gereken ortak arayüz.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AnalysisResult:
    """AI'dan dönen analiz sonucu."""
    provider_name: str
    model: str
    content: str
    response_time_ms: float
    success: bool
    error: str | None = None


class BaseProvider(ABC):
    """Tüm AI provider'lar bu sınıftan türetilir."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider adı (örn: 'groq', 'sambanova')."""
        ...

    @abstractmethod
    async def analyze_code(self, code: str, language: str = "python") -> AnalysisResult:
        """
        Kodu AI'ya gönderip analiz sonucunu döner.
        
        Args:
            code: Analiz edilecek kaynak kod
            language: Programlama dili
            
        Returns:
            AnalysisResult nesnesi
        """
        ...

    @abstractmethod
    async def analyze_code_with_prompt(
        self, code: str, language: str, system_prompt: str
    ) -> AnalysisResult:
        """Özel sistem prompt'u ile kod analizi yapar."""
        ...

    @abstractmethod
    async def ping(self) -> float:
        """
        Provider'a basit bir test isteği gönderip yanıt süresini ölçer.
        
        Returns:
            Yanıt süresi (milisaniye). Hata durumunda float('inf') döner.
        """
        ...
