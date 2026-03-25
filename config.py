"""
CodeNexus AI - Konfigürasyon
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# .env dosyasını yükle (PyInstaller frozen durumunda da çalışır)
_env_path = Path(__file__).parent / ".env"
load_dotenv(_env_path)

# ── Groq Cloud ──────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "YOUR_GROQ_API_KEY_HERE")
GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# ── SambaNova ───────────────────────────────────────────────
SAMBANOVA_API_KEY = os.getenv("SAMBANOVA_API_KEY", "YOUR_SAMBANOVA_API_KEY_HERE")
SAMBANOVA_MODEL = "Qwen3-235B"
SAMBANOVA_BASE_URL = "https://api.sambanova.ai/v1"


# ── Router Ayarları ─────────────────────────────────────────
PING_INTERVAL_SECONDS = 60          # Her 60 saniyede bir hız testi
REQUEST_TIMEOUT_SECONDS = 30        # Tek istek için maksimum bekleme
SPEED_LOG_FILE = "speed_log.json"   # Hız verilerinin kaydedileceği dosya

# ── Genel ────────────────────────────────────────────────────
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000

# ── Dosya Yöneticisi ─────────────────────────────────────────
PROJECT_ROOT = "."    # Dosya işlemlerinin sınırlı olduğu kök klasör

# ── Sistem Prompt'u ──────────────────────────────────────────
SYSTEM_PROMPT = """Sen bir kod analiz uzmanısın. Sana verilen kodu incele ve şu formatta yanıt ver:

1. **Hatalar**: Koddaki hataları listele (satır numarasıyla birlikte)
2. **Açıklamalar**: Her hatanın neden hata olduğunu açıkla
3. **Düzeltilmiş Kod**: Hataları düzeltilmiş tam kodu ver

Eğer kod hatasızsa, bunu belirt ve iyileştirme önerileri sun.
Yanıtını Türkçe ver."""

# ── Kod Düzeltme Motoru Prompt'u ─────────────────────────────
FIX_SYSTEM_PROMPT = """Sen bir kod analiz, düzeltme ve formatlama uzmanısın.
Sana satır numaralı bir kod verilecek. Amacın koddaki tüm hataları (sözdizimi, mantık hataları, girinti/boşluk sorunları) tespit edip, kodun TAMAMINI en iyi ve en doğru formatta yeniden oluşturmaktır.

SADECE ve SADECE aşağıdaki XML etiketlerini kullanarak yanıt ver (JSON kullanma):

<hata_satir>tespit edilen temel hatanın satır numarası veya hata yoksa 0</hata_satir>
<orijinal_kod>hatalı olan kısımların kısa özeti veya boş bırakılabilir</orijinal_kod>
<duzeltilmis_kod>
KODUN BÜTÜN VE FORMATLANMIŞ HALİ (satır numaraları olmadan)
</duzeltilmis_kod>
<aciklama>yapılan yapısal ve mantıksal düzeltmelerin çok detaylı, öğretici Türkçe açıklaması</aciklama>

Kurallar:
- SADECE belirtilen XML formatında yanıt ver. Extradan konuşma veya açıklama yapma.
- `<duzeltilmis_kod>` string'inde, kodun bir kısmını değil TAMAMINI doğru yapılandırılmış olarak ver.
- `<duzeltilmis_kod>` içinde Markdown code blok (```) KULLANMA. Sadece doğrudan kodu yaz.
- Hiçbir yerde satır numaraları (örn. '1: ') OLMASIN.
"""

# ── Kod Yeniden Yapılandırma Prompt'u ────────────────────────
RESTRUCTURE_SYSTEM_PROMPT = """Sen bir kod yeniden yapılandırma (refactoring) uzmanısın.
Amacın sana verilen kodu, çalışma mekanizmasını ve genel mantığını BOZMADAN daha profesyonel, 
okunabilir ve modüler bir hale getirmektir (örneğin uygun sınıflar/fonksiyonlar yaratarak veya açıklayıcı yorumlar ekleyerek).

SADECE yeniden yapılandırılmış (refactored) tam kodu ver. Hiçbir açıklama metni, markdown block (```) veya ekstra yazı ekleme.
Eğer verilen kod zaten mükemmelse ufak tefek yorum satırları ekleyerek veya isimlendirmeleri (clean code kurallarına göre) iyileştirerek geri döndür."""
