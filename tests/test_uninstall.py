import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


converter = load_module("converter", ROOT / "heic-converter.py")
uninstaller = load_module("uninstaller", ROOT / "uninstall.py")


class AssociationTests(unittest.TestCase):
    def test_remove_exact_id_only(self):
        before = ("# keep comment\r\n"
                  "[Default Applications]\r\n"
                  "image/heif=heic-converter.desktop;viewer.desktop;\r\n"
                  "image/heic=heic-converter.desktop;\r\n"
                  "image/png=png-viewer.desktop;\r\n"
                  "[Added Associations]\r\n"
                  "image/heif=heic-converter.desktop;other-heic-converter.desktop;\r\n"
                  "[Removed Associations]\r\n"
                  "image/heic=heic-converter.desktop;\r\n"
                  "[Unknown Section]\r\n"
                  "image/heic=heic-converter.desktop;\r\n")
        expected = ("# keep comment\r\n"
                    "[Default Applications]\r\n"
                    "image/heif=viewer.desktop;\r\n"
                    "image/png=png-viewer.desktop;\r\n"
                    "[Added Associations]\r\n"
                    "image/heif=other-heic-converter.desktop;\r\n"
                    "[Removed Associations]\r\n"
                    "[Unknown Section]\r\n"
                    "image/heic=heic-converter.desktop;\r\n")
        self.assertEqual(uninstaller.clean_associations(before), expected)


class InstallUninstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.config = self.home / ".config"
        self.data = self.home / ".local/share"
        self.config.mkdir(parents=True)
        self.app = self.home / ".local/bin/heic-converter"
        self.desktop = self.data / "applications/heic-converter.desktop"
        with patch.object(Path, "home", return_value=self.home), \
             patch.dict(os.environ, {"XDG_DATA_HOME": str(self.data)}), \
             patch.object(converter.shutil, "which", return_value=None), \
             contextlib.redirect_stdout(io.StringIO()):
            converter.install()
        self.mime = self.config / "mimeapps.list"
        self.original = (b"[Default Applications]\n"
                         b"image/heic=heic-converter.desktop;other.desktop;\n"
                         b"image/png=png.desktop;\n")
        self.mime.write_bytes(self.original)

    def invoke(self, dry_run=False):
        with patch.object(uninstaller.shutil, "which", return_value=None), \
             contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            return uninstaller.uninstall(self.home, self.config, self.data, dry_run)

    def test_installer_copies_source_and_creates_launcher(self):
        self.assertEqual(self.app.read_bytes(), (ROOT / "heic-converter.py").read_bytes())
        self.assertTrue(self.app.stat().st_mode & 0o111)
        self.assertIn("Exec=", self.desktop.read_text())
        self.assertIn("MimeType=image/heif;image/heic;", self.desktop.read_text())

    def test_uninstall_dry_run_is_non_destructive(self):
        self.assertEqual(self.invoke(dry_run=True), 0)
        self.assertTrue(self.app.exists())
        self.assertTrue(self.desktop.exists())
        self.assertEqual(self.mime.read_bytes(), self.original)
        self.assertEqual(list(self.config.glob("*.bak*")), [])

    def test_uninstall_cleans_only_its_files_and_preserves_photos(self):
        photo = self.home / "image.heic"
        photo.write_bytes(b"original")
        jpeg = self.home / "image.jpg"
        jpeg.write_bytes(b"converted")
        desktop_specific = self.config / "mate-mimeapps.list"
        desktop_specific.write_text("[Default Applications]\nimage/heif=heic-converter.desktop;\n")
        self.assertEqual(self.invoke(), 0)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.desktop.exists())
        self.assertEqual(photo.read_bytes(), b"original")
        self.assertEqual(jpeg.read_bytes(), b"converted")
        self.assertEqual(self.mime.read_bytes(),
                         b"[Default Applications]\nimage/heic=other.desktop;\nimage/png=png.desktop;\n")
        self.assertEqual(desktop_specific.read_text(), "[Default Applications]\n")
        self.assertEqual((self.config / "mimeapps.list.heic-converter.bak").read_bytes(),
                         self.original)
        self.assertEqual(self.invoke(), 0)

    def test_unexpected_executable_is_not_deleted(self):
        self.app.write_text("unrelated file")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(self.app.read_text(), "unrelated file")
        self.assertTrue(self.desktop.exists())
        self.assertEqual(self.mime.read_bytes(), self.original)

    def test_association_symlink_is_not_modified(self):
        target = self.home / "external"
        target.write_bytes(self.original)
        self.mime.unlink()
        self.mime.symlink_to(target)
        self.assertEqual(self.invoke(), 1)
        self.assertTrue(self.mime.is_symlink())
        self.assertEqual(target.read_bytes(), self.original)

    def test_existing_backup_not_overwritten(self):
        backup = self.config / "mimeapps.list.heic-converter.bak"
        backup.write_bytes(b"previous backup")
        self.assertEqual(self.invoke(), 0)
        self.assertEqual(backup.read_bytes(), b"previous backup")
        self.assertEqual(backup.with_name(backup.name + ".1").read_bytes(), self.original)
