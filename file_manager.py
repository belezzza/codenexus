"""
CodeNexus AI - Dosya Duzeltme ve Yedekleme Yoneticisi

Islevler:
  1. Orijinal dosyayi .bak uzantili yedekler
  2. Sadece belirtilen satiri degistirir
  3. Hata olursa .bak'tan otomatik geri alir (rollback)
  4. Guvenlik: Dosya yolu sadece proje klasoru icinde olmali
"""

import shutil
import logging
from pathlib import Path
from dataclasses import dataclass

import config

logger = logging.getLogger("codenexus.file_manager")


@dataclass
class ApplyResult:
    """Dosya duzeltme isleminin sonucu."""
    success: bool
    backup_path: str | None
    message: str
    file_path: str
    line_number: int


class FileManager:
    """
    Dosya duzeltme ve yedekleme yoneticisi.

    Guvenlik:
      - Dosya yolu sadece PROJECT_ROOT altinda olmali
      - Path traversal saldirilarina karsi koruma (../ vb.)
    """

    def __init__(self, project_root: str | None = None):
        self._project_root = Path(project_root or config.PROJECT_ROOT).resolve()

    # -- Ana Islem: Duzeltme Uygula ----------------------------------

    def apply_fix(
        self,
        file_path: str,
        line_number: int,
        original_line: str,
        fixed_line: str,
    ) -> ApplyResult:
        """
        Dosyadaki belirtilen satiri degistirir.

        Adimlar:
          1. Dosya yolunu dogrula (guvenlik)
          2. Orijinal dosyayi .bak olarak yedekle
          3. Satiri degistir
          4. Hata olursa .bak'tan geri al

        Args:
            file_path: Degistirilecek dosyanin yolu (proje kokunE gore goreceli veya mutlak)
            line_number: Degistirilecek satir numarasi (1-indexed)
            original_line: Beklenen orijinal satir icerigi (dogrulama icin)
            fixed_line: Yeni satir icerigi

        Returns:
            ApplyResult
        """
        # 1. Dosya yolunu coz ve guvenlik kontrolu
        resolved = self._resolve_path(file_path)
        if resolved is None:
            return ApplyResult(
                success=False,
                backup_path=None,
                message=f"Guvenlik hatasi: Dosya yolu proje klasoru disinda ({file_path})",
                file_path=file_path,
                line_number=line_number,
            )

        # 2. Dosyanin var olup olmadigini kontrol et
        if not resolved.is_file():
            return ApplyResult(
                success=False,
                backup_path=None,
                message=f"Dosya bulunamadi: {resolved}",
                file_path=str(resolved),
                line_number=line_number,
            )

        # 3. Dosyayi oku
        try:
            lines = resolved.read_text(encoding="utf-8").splitlines(keepends=True)
        except (IOError, UnicodeDecodeError) as e:
            return ApplyResult(
                success=False,
                backup_path=None,
                message=f"Dosya okunamadi: {e}",
                file_path=str(resolved),
                line_number=line_number,
            )

        # 4. Satir numarasini dogrula
        if line_number < 1 or line_number > len(lines):
            return ApplyResult(
                success=False,
                backup_path=None,
                message=f"Gecersiz satir numarasi: {line_number} (dosyada {len(lines)} satir var)",
                file_path=str(resolved),
                line_number=line_number,
            )

        # 5. Orijinal satiri dogrula
        current_line = lines[line_number - 1].rstrip("\n").rstrip("\r")
        expected = original_line.strip()
        if current_line.strip() != expected:
            return ApplyResult(
                success=False,
                backup_path=None,
                message=(
                    f"Satir icerigi eslesmedi.\n"
                    f"  Beklenen: '{expected}'\n"
                    f"  Mevcut:   '{current_line.strip()}'"
                ),
                file_path=str(resolved),
                line_number=line_number,
            )

        # 6. Yedek olustur (.bak)
        backup_path = resolved.with_suffix(resolved.suffix + ".bak")
        try:
            shutil.copy2(str(resolved), str(backup_path))
            logger.info(f"Yedek olusturuldu: {backup_path}")
        except IOError as e:
            return ApplyResult(
                success=False,
                backup_path=None,
                message=f"Yedek olusturulamadi: {e}",
                file_path=str(resolved),
                line_number=line_number,
            )

        # 7. Satiri degistir ve dosyaya yaz
        try:
            # Mevcut satirdan newline karakterini koru
            if lines[line_number - 1].endswith("\n"):
                new_line = fixed_line.rstrip("\n") + "\n"
            elif lines[line_number - 1].endswith("\r\n"):
                new_line = fixed_line.rstrip("\r\n") + "\r\n"
            else:
                new_line = fixed_line

            lines[line_number - 1] = new_line
            resolved.write_text("".join(lines), encoding="utf-8")

            logger.info(f"Dosya guncellendi: {resolved}, satir {line_number}")
            return ApplyResult(
                success=True,
                backup_path=str(backup_path),
                message=f"Dosya basariyla guncellendi (satir {line_number})",
                file_path=str(resolved),
                line_number=line_number,
            )

        except Exception as e:
            # 8. Hata olursa otomatik geri al
            logger.error(f"Dosya yazma hatasi: {e} -- geri aliniyor")
            return self._rollback(resolved, backup_path, line_number, str(e))

    # -- Geri Alma (Rollback) ----------------------------------------

    def _rollback(
        self, file_path: Path, backup_path: Path, line_number: int, error_msg: str
    ) -> ApplyResult:
        """Yedekten geri yukler."""
        try:
            shutil.copy2(str(backup_path), str(file_path))
            logger.info(f"Geri alma basarili: {file_path}")
            return ApplyResult(
                success=False,
                backup_path=str(backup_path),
                message=f"Dosya yazma hatasi ({error_msg}). Orijinal dosya yedekten geri yuklendi.",
                file_path=str(file_path),
                line_number=line_number,
            )
        except IOError as restore_error:
            logger.critical(f"GERI ALMA DA BASARISIZ: {restore_error}")
            return ApplyResult(
                success=False,
                backup_path=str(backup_path),
                message=(
                    f"KRITIK: Dosya yazma hatasi ({error_msg}) ve geri alma da basarisiz ({restore_error}). "
                    f"Manuel olarak {backup_path} dosyasindan geri yukleyin."
                ),
                file_path=str(file_path),
                line_number=line_number,
            )

    # -- Yardimcilar -------------------------------------------------

    def restore_from_backup(self, file_path: str) -> ApplyResult:
        """Manuel olarak .bak dosyasindan geri yukler."""
        resolved = self._resolve_path(file_path)
        if resolved is None:
            return ApplyResult(
                success=False, backup_path=None,
                message="Guvenlik hatasi: Dosya yolu proje klasoru disinda",
                file_path=file_path, line_number=0,
            )

        backup_path = resolved.with_suffix(resolved.suffix + ".bak")
        if not backup_path.exists():
            return ApplyResult(
                success=False, backup_path=None,
                message=f"Yedek dosya bulunamadi: {backup_path}",
                file_path=str(resolved), line_number=0,
            )

        try:
            shutil.copy2(str(backup_path), str(resolved))
            logger.info(f"Manuel geri alma basarili: {resolved}")
            return ApplyResult(
                success=True, backup_path=str(backup_path),
                message="Dosya yedekten basariyla geri yuklendi",
                file_path=str(resolved), line_number=0,
            )
        except IOError as e:
            return ApplyResult(
                success=False, backup_path=str(backup_path),
                message=f"Geri yukleme hatasi: {e}",
                file_path=str(resolved), line_number=0,
            )

    def _resolve_path(self, file_path: str) -> Path | None:
        """
        Dosya yolunu cozumler ve proje koku icinde olup olmadigini kontrol eder.
        Path traversal saldirilarina karsi koruma saglar.
        """
        try:
            # Goreceli yol ise proje kokune gore coz
            path = Path(file_path)
            if not path.is_absolute():
                path = self._project_root / path
            resolved = path.resolve()

            # Guvenlik: proje koku icinde mi?
            if not str(resolved).startswith(str(self._project_root)):
                logger.warning(f"Guvenlik ihlali: {resolved} proje koku disinda ({self._project_root})")
                return None

            return resolved
        except (ValueError, OSError) as e:
            logger.error(f"Yol cozumleme hatasi: {e}")
            return None
