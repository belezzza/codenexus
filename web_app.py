"""
CodeNexus AI - Flask Web Arayuzu
Gercek Groq ve SambaNova API'leri ile kod analizi.
"""

import asyncio
import sys
import os
import logging
from pathlib import Path

# UTF-8 encoding
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"

from flask import Flask, render_template, request, jsonify

# Proje kokunu path'e ekle
sys.path.insert(0, str(Path(__file__).parent))

from providers import GroqProvider, SambaNovaProvider
from router import SmartRouter
from engine import CodeEngine
from file_manager import FileManager
import config

# -- Logging ---------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("codenexus.web")

# -- Flask App -------------------------------------------------
app = Flask(__name__)

# -- Global Nesneler -------------------------------------------
providers = [GroqProvider(), SambaNovaProvider()]
smart_router = SmartRouter(providers)
code_engine = CodeEngine(smart_router)
file_mgr = FileManager()


def run_async(coro):
    """Async fonksiyonlari sync Flask icinden calistir."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# Baslangicta ilk ping'i yap
logger.info("Ilk ping yapiliyor...")
run_async(smart_router._ping_all())
logger.info("Web arayuzu hazir.")


# -- Sayfalar --------------------------------------------------

@app.route("/")
def index():
    """Ana sayfa: Kod girisi formu."""
    status = smart_router.get_status()
    return render_template("index.html", providers=status)


@app.route("/web-analyze", methods=["POST"])
def web_analyze():
    """Kodu AI'ya gonderip analiz sonucunu doner."""
    data = request.get_json()
    code = data.get("code", "").strip()
    language = data.get("language", "python")
    error_line = data.get("error_line")
    error_hint = data.get("error_hint")

    if not code:
        return jsonify({"success": False, "error": "Kod alani bos"}), 400

    logger.info(f"Web analiz istegi: {len(code)} karakter, dil: {language}, satir: {error_line}, ipucu: {error_hint}")

    # Engine ile analiz
    result = run_async(code_engine.fix_code(code, language, error_line, error_hint))

    if result.success and result.fix:
        return jsonify({
            "success": True,
            "provider": result.provider,
            "model": result.model,
            "response_time_ms": round(result.response_time_ms, 2),
            "fix": {
                "hata_satir": result.fix.hata_satir,
                "orijinal_kod": result.fix.orijinal_kod,
                "duzeltilmis_kod": result.fix.duzeltilmis_kod,
                "aciklama": result.fix.aciklama,
            },
            "original_code": result.original_code,
            "fixed_code": result.fixed_code,
        })
    else:
        return jsonify({
            "success": False,
            "error": result.error or "Analiz basarisiz",
            "provider": result.provider,
            "response_time_ms": round(result.response_time_ms, 2),
        })


@app.route("/web-restructure", methods=["POST"])
def web_restructure():
    """Kodu genel amacini bozmadan yeniden yapilandirir (Refactor)."""
    data = request.get_json()
    code = data.get("code", "").strip()
    language = data.get("language", "python")

    if not code:
        return jsonify({"success": False, "error": "Kod alani bos"}), 400

    logger.info(f"Web restructure istegi: {len(code)} karakter, dil: {language}")

    # Engine ile yeniden yapilandirma
    result = run_async(code_engine.restructure_code(code, language))

    if result.success:
        return jsonify({
            "success": True,
            "provider": result.provider,
            "model": result.model,
            "response_time_ms": round(result.response_time_ms, 2),
            "original_code": result.original_code,
            "restructured_code": result.restructured_code,
        })
    else:
        return jsonify({
            "success": False,
            "error": result.error or "Yeniden yapilandirma basarisiz",
            "provider": result.provider,
            "response_time_ms": round(result.response_time_ms, 2),
        })


@app.route("/web-apply", methods=["POST"])
def web_apply():
    """Duzeltmeyi dosyaya uygular."""
    data = request.get_json()
    result = file_mgr.apply_fix(
        file_path=data.get("file_path", ""),
        line_number=data.get("line_number", 0),
        original_line=data.get("original_line", ""),
        fixed_line=data.get("fixed_line", ""),
    )
    return jsonify({
        "success": result.success,
        "backup_path": result.backup_path,
        "message": result.message,
    })


@app.route("/web-providers")
def web_providers():
    """Provider durumlarini JSON olarak doner."""
    run_async(smart_router._ping_all())
    return jsonify(smart_router.get_status())


@app.route("/web-save-new", methods=["POST"])
def web_save_new():
    """Duzeltilmis kodu yeni dosya olarak kaydeder (ornek_fixed.py)."""
    data = request.get_json()
    file_path = data.get("file_path", "").strip()
    fixed_code = data.get("fixed_code", "")

    if not file_path:
        return jsonify({"success": False, "message": "Dosya yolu bos"})

    # Guvenlik kontrolu
    resolved = file_mgr._resolve_path(file_path)
    if resolved is None:
        return jsonify({
            "success": False,
            "message": f"Guvenlik hatasi: Dosya yolu proje klasoru disinda ({file_path})",
        })

    # Yeni dosya adi olustur: ornek.py -> ornek_fixed.py
    stem = resolved.stem
    suffix = resolved.suffix
    new_path = resolved.with_name(f"{stem}_fixed{suffix}")

    try:
        new_path.write_text(fixed_code, encoding="utf-8")
        logger.info(f"Yeni dosya olusturuldu: {new_path}")
        return jsonify({
            "success": True,
            "message": f"Duzeltilmis kod yeni dosyaya kaydedildi: {new_path.name}",
            "new_path": str(new_path),
        })
    except IOError as e:
        logger.error(f"Dosya yazma hatasi: {e}")
        return jsonify({
            "success": False,
            "message": f"Dosya olusturulamadi: {e}",
        })


@app.route("/web-restore", methods=["POST"])
def web_restore():
    """Dosyayi .bak yedeginden geri yukler."""
    data = request.get_json()
    file_path = data.get("file_path", "").strip()
    if not file_path:
        return jsonify({"success": False, "message": "Dosya yolu bos"})

    result = file_mgr.restore_from_backup(file_path)
    return jsonify({
        "success": result.success,
        "message": result.message,
        "backup_path": result.backup_path,
    })


# -- Baslatma --------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
