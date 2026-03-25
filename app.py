"""
CodeNexus AI - FastAPI Backend
Ana uygulama: Kod analizi endpoint'i, sağlık kontrolü, provider durumu.
"""

import logging
import sys
import io
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# Console ciktilarinda Unicode harsi (PyInstaller icin)
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')


from providers import GroqProvider, SambaNovaProvider
from router import SmartRouter
from engine import CodeEngine
from file_manager import FileManager
import config

# ── Logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("codenexus.app")

# ── Global Router ────────────────────────────────────────────
router: SmartRouter | None = None
engine: CodeEngine | None = None
file_mgr: FileManager | None = None


# ── App Yaşam Döngüsü ───────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Uygulama başlarken router, engine ve file manager'ı başlat."""
    global router, engine, file_mgr
    providers = [GroqProvider(), SambaNovaProvider()]
    router = SmartRouter(providers)
    engine = CodeEngine(router)
    file_mgr = FileManager()
    await router.start()
    logger.info("=" * 50)
    logger.info("  CodeNexus AI  aktif")
    logger.info("=" * 50)
    yield
    await router.stop()
    logger.info("CodeNexus AI kapatıldı.")


# ── FastAPI App ──────────────────────────────────────────────
app = FastAPI(
    title="CodeNexus AI",
    description="AI destekli kod düzeltme platformu",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response Modelleri ─────────────────────────────
class CodeRequest(BaseModel):
    code: str
    language: str = "python"


class AnalysisResponse(BaseModel):
    provider: str
    model: str
    analysis: str
    response_time_ms: float
    success: bool
    error: str | None = None


class FixRequest(BaseModel):
    code: str
    language: str = "python"
    error_line: int | None = None
    error_hint: str | None = None


class FixDetail(BaseModel):
    hata_satir: int
    orijinal_kod: str
    duzeltilmis_kod: str
    aciklama: str


class FixResponse(BaseModel):
    success: bool
    original_code: str
    fixed_code: str
    fix: FixDetail | None = None
    provider: str
    model: str
    response_time_ms: float
    error: str | None = None


class RestructureResponse(BaseModel):
    success: bool
    original_code: str
    restructured_code: str
    provider: str
    model: str
    response_time_ms: float
    error: str | None = None


# ── Endpoint'ler ─────────────────────────────────────────────
@app.get("/health")
async def health_check():
    """Sistem sağlık kontrolü."""
    return {
        "status": "healthy",
        "service": "CodeNexus AI",
        "version": "1.0.0",
    }


@app.get("/providers")
async def list_providers():
    """Mevcut provider'ların durumunu listeler."""
    if router is None:
        return {"error": "Router henüz başlatılmadı"}
    return router.get_status()


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze_code(request: CodeRequest):
    """
    Kullanıcıdan kod alır, AI'ya gönderir, hatayı buldurup düzeltmesini ister.
    En hızlı provider otomatik seçilir. Biri çalışmazsa diğerine geçilir.
    """
    if router is None:
        return AnalysisResponse(
            provider="none",
            model="",
            analysis="Sistem henüz hazır değil.",
            response_time_ms=0,
            success=False,
            error="Router başlatılmadı",
        )

    logger.info(f"Yeni analiz isteği — dil: {request.language}, kod boyutu: {len(request.code)} karakter")
    result = await router.analyze(request.code, request.language)

    return AnalysisResponse(
        provider=result.provider_name,
        model=result.model,
        analysis=result.content,
        response_time_ms=round(result.response_time_ms, 2),
        success=result.success,
        error=result.error,
    )


@app.post("/fix", response_model=FixResponse)
async def fix_code(request: FixRequest):
    """
    Kullanicidan kod alir, AI ile analiz edip tek satir duzeltme uygular.
    Orijinal vs duzeltilmis kodu karsilastirmali olarak doner.
    """
    if engine is None:
        return FixResponse(
            success=False,
            original_code=request.code,
            fixed_code=request.code,
            provider="none",
            model="",
            response_time_ms=0,
            error="Engine henuz baslatilmadi",
        )

    logger.info(f"Yeni fix istegi -- dil: {request.language}, kod boyutu: {len(request.code)} karakter, satir: {request.error_line}, ipucu: {request.error_hint}")
    result = await engine.fix_code(request.code, request.language, request.error_line, request.error_hint)

    fix_detail = None
    if result.fix:
        fix_detail = FixDetail(
            hata_satir=result.fix.hata_satir,
            orijinal_kod=result.fix.orijinal_kod,
            duzeltilmis_kod=result.fix.duzeltilmis_kod,
            aciklama=result.fix.aciklama,
        )

    return FixResponse(
        success=result.success,
        original_code=result.original_code,
        fixed_code=result.fixed_code,
        fix=fix_detail,
        provider=result.provider,
        model=result.model,
        response_time_ms=round(result.response_time_ms, 2),
        error=result.error,
    )


@app.post("/restructure", response_model=RestructureResponse)
async def restructure_app_code(request: FixRequest):
    """
    Kodu genel amacini bozmadan yeniden yapilandirir (Refactor).
    """
    if engine is None:
        return RestructureResponse(
            success=False,
            original_code=request.code,
            restructured_code=request.code,
            provider="none",
            model="",
            response_time_ms=0,
            error="Engine henuz baslatilmadi",
        )

    logger.info(f"Yeni restructure istegi -- dil: {request.language}, kod boyutu: {len(request.code)} karakter")
    result = await engine.restructure_code(request.code, request.language)

    return RestructureResponse(
        success=result.success,
        original_code=result.original_code,
        restructured_code=result.restructured_code,
        provider=result.provider,
        model=result.model,
        response_time_ms=round(result.response_time_ms, 2),
        error=result.error,
    )


# ── Dosya Düzeltme Endpoint'leri ─────────────────────────────
class ApplyFixRequest(BaseModel):
    file_path: str
    line_number: int
    original_line: str
    fixed_line: str


class ApplyFixResponse(BaseModel):
    success: bool
    backup_path: str | None = None
    message: str
    file_path: str
    line_number: int


class RestoreRequest(BaseModel):
    file_path: str


@app.post("/apply-fix", response_model=ApplyFixResponse)
async def apply_fix(request: ApplyFixRequest):
    """
    Dosyadaki belirtilen satiri duzeltir.
    Orijinal dosyayi .bak olarak yedekler.
    Hata olursa otomatik geri alir.
    """
    if file_mgr is None:
        return ApplyFixResponse(
            success=False, message="FileManager henuz baslatilmadi",
            file_path=request.file_path, line_number=request.line_number,
        )

    logger.info(f"Apply-fix: {request.file_path} satir {request.line_number}")
    result = file_mgr.apply_fix(
        file_path=request.file_path,
        line_number=request.line_number,
        original_line=request.original_line,
        fixed_line=request.fixed_line,
    )

    return ApplyFixResponse(
        success=result.success,
        backup_path=result.backup_path,
        message=result.message,
        file_path=result.file_path,
        line_number=result.line_number,
    )


@app.post("/restore", response_model=ApplyFixResponse)
async def restore_file(request: RestoreRequest):
    """Dosyayi .bak yedeginden geri yukler."""
    if file_mgr is None:
        return ApplyFixResponse(
            success=False, message="FileManager henuz baslatilmadi",
            file_path=request.file_path, line_number=0,
        )

    logger.info(f"Restore: {request.file_path}")
    result = file_mgr.restore_from_backup(request.file_path)

    return ApplyFixResponse(
        success=result.success,
        backup_path=result.backup_path,
        message=result.message,
        file_path=result.file_path,
        line_number=result.line_number,
    )


@app.post("/read-file")
async def read_file(request: dict):
    """Dosya icerigini okur (desktop app icin)."""
    from pathlib import Path as P
    fp = request.get("file_path", "")
    try:
        content = P(fp).read_text(encoding="utf-8")
        return {"success": True, "content": content}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.post("/save-new")
async def save_new(request: dict):
    """Duzeltilmis kodu yeni dosyaya kaydeder."""
    from pathlib import Path as P
    fp = request.get("file_path", "")
    fixed_code = request.get("fixed_code", "")
    try:
        p = P(fp)
        new_path = p.with_name(f"{p.stem}_fixed{p.suffix}")
        new_path.write_text(fixed_code, encoding="utf-8")
        return {"success": True, "message": f"Kaydedildi: {new_path.name}", "new_path": str(new_path)}
    except Exception as e:
        return {"success": False, "message": str(e)}


# ── Başlatma ─────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(
        app,
        host=config.SERVER_HOST,
        port=config.SERVER_PORT,
        reload=False,
    )
