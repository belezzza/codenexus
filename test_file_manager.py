"""
CodeNexus AI - FileManager Mock Test
Dosya duzeltme, yedekleme, geri alma ve guvenlik testleri.
"""

import sys
import os
import tempfile
import shutil
from pathlib import Path

if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).parent))

import logging
from file_manager import FileManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)


# -- Yardimci ---------------------------------------------------

def create_test_file(directory: Path, name: str, content: str) -> Path:
    """Test dosyasi olusturur."""
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return path


# -- Test Senaryolari -------------------------------------------

def test_1_basarili_satir_degistirme():
    """Test 1: Satir basariyla degistirilir, .bak olusturulur."""
    print("\n" + "=" * 60)
    print("TEST 1: Basarili Satir Degistirme + Yedekleme")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        code = "def topla(a, b):\n    return a * b\ndef cikar(a, b):\n    return a - b\n"
        f = create_test_file(Path(tmpdir), "ornek.py", code)
        fm = FileManager(project_root=tmpdir)

        result = fm.apply_fix(
            file_path="ornek.py",
            line_number=2,
            original_line="    return a * b",
            fixed_line="    return a + b",
        )

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")
        print(f"  Backup: {result.backup_path}")

        # Dosya guncellenmis mi?
        new_content = f.read_text(encoding="utf-8")
        print(f"  Yeni icerik: {repr(new_content)}")

        assert result.success is True
        assert "a + b" in new_content
        assert "a * b" not in new_content
        # Diger satirlar korunmus mu?
        assert "def topla(a, b):" in new_content
        assert "return a - b" in new_content

        # .bak olusturulmus mu?
        bak = Path(result.backup_path)
        assert bak.exists(), f".bak dosyasi yok: {bak}"
        bak_content = bak.read_text(encoding="utf-8")
        assert "a * b" in bak_content  # orijinal icerik korunmus mu?

        print("\n  [OK] TEST 1 BASARILI")


def test_2_satir_icerigi_uyumsuz():
    """Test 2: Orijinal satir beklenen ile eslesmiyor -> hata donmeli."""
    print("\n" + "=" * 60)
    print("TEST 2: Satir Icerigi Uyumsuz")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        code = "x = 1\ny = 2\nz = 3\n"
        create_test_file(Path(tmpdir), "test.py", code)
        fm = FileManager(project_root=tmpdir)

        result = fm.apply_fix(
            file_path="test.py",
            line_number=2,
            original_line="y = 999",  # yanlis beklenti
            fixed_line="y = 42",
        )

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")

        assert result.success is False
        assert "eslesmedi" in result.message
        print("\n  [OK] TEST 2 BASARILI")


def test_3_dosya_bulunamadi():
    """Test 3: Dosya yok -> hata donmeli."""
    print("\n" + "=" * 60)
    print("TEST 3: Dosya Bulunamadi")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        fm = FileManager(project_root=tmpdir)

        result = fm.apply_fix(
            file_path="olmayan_dosya.py",
            line_number=1,
            original_line="x = 1",
            fixed_line="x = 2",
        )

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")

        assert result.success is False
        assert "bulunamadi" in result.message.lower()
        print("\n  [OK] TEST 3 BASARILI")


def test_4_guvenlik_path_traversal():
    """Test 4: Proje koku disina cikmaya calisirsa -> guvenlik hatasi."""
    print("\n" + "=" * 60)
    print("TEST 4: Guvenlik - Path Traversal")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        fm = FileManager(project_root=tmpdir)

        result = fm.apply_fix(
            file_path="../../etc/passwd",
            line_number=1,
            original_line="root",
            fixed_line="hacked",
        )

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")

        assert result.success is False
        assert "guvenlik" in result.message.lower() or "disinda" in result.message.lower()
        print("\n  [OK] TEST 4 BASARILI")


def test_5_gecersiz_satir_numarasi():
    """Test 5: Gecersiz satir numarasi -> hata donmeli."""
    print("\n" + "=" * 60)
    print("TEST 5: Gecersiz Satir Numarasi")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        code = "a = 1\nb = 2\n"
        create_test_file(Path(tmpdir), "test.py", code)
        fm = FileManager(project_root=tmpdir)

        result = fm.apply_fix(
            file_path="test.py",
            line_number=99,
            original_line="a = 1",
            fixed_line="a = 2",
        )

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")

        assert result.success is False
        assert "satir numarasi" in result.message.lower()
        print("\n  [OK] TEST 5 BASARILI")


def test_6_restore_from_backup():
    """Test 6: .bak'tan geri yukleme calismali."""
    print("\n" + "=" * 60)
    print("TEST 6: Yedekten Geri Yukleme (Restore)")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmpdir:
        original = "def topla(a, b):\n    return a * b\n"
        create_test_file(Path(tmpdir), "ornek.py", original)
        fm = FileManager(project_root=tmpdir)

        # Oncelikle fix uygula
        fm.apply_fix("ornek.py", 2, "    return a * b", "    return a + b")

        # Simdi geri yukle
        result = fm.restore_from_backup("ornek.py")

        print(f"\n  Basarili: {result.success}")
        print(f"  Mesaj: {result.message}")

        restored = (Path(tmpdir) / "ornek.py").read_text(encoding="utf-8")
        print(f"  Geri yuklenen icerik: {repr(restored)}")

        assert result.success is True
        assert "a * b" in restored  # orijinal geri geldi mi?
        print("\n  [OK] TEST 6 BASARILI")


# -- Ana Calistirici -------------------------------------------

def main():
    print("\n" + "=" * 60)
    print("  CodeNexus AI -- FileManager Test Suite")
    print("=" * 60)

    tests = [
        test_1_basarili_satir_degistirme,
        test_2_satir_icerigi_uyumsuz,
        test_3_dosya_bulunamadi,
        test_4_guvenlik_path_traversal,
        test_5_gecersiz_satir_numarasi,
        test_6_restore_from_backup,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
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


if __name__ == "__main__":
    main()
