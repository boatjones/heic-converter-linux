import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("converter", ROOT / "heic-converter.py")
converter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(converter)

# A simulated payload; this suite checks the wrapper, not actual JPEG decoding.
JPEG = b"\xff\xd8 simulated JPEG \xff\xd9"


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.folder / "photo with spaces.HEIC"
        self.source.write_bytes(b"original test photo")

    def decoder(self, args, **kwargs):
        self.assertEqual(args[:3], ["heif-convert", "-q", "95"])
        self.assertEqual(Path(args[3]), self.source)
        Path(args[4]).write_bytes(JPEG)
        return subprocess.CompletedProcess(args, 0, "", "")

    def test_single_conversion_and_original_preserved(self):
        with patch.object(converter.subprocess, "run", self.decoder):
            result = converter.convert(self.source)
        self.assertEqual(result, [self.folder / "photo with spaces.jpg"])
        self.assertEqual(result[0].read_bytes(), JPEG)
        self.assertEqual(self.source.read_bytes(), b"original test photo")

    def test_filename_collision_does_not_overwrite(self):
        existing = self.folder / "photo with spaces.jpg"
        existing.write_bytes(b"keep me")
        with patch.object(converter.subprocess, "run", self.decoder):
            one = converter.convert(self.source)
            two = converter.convert(self.source)
        self.assertEqual(existing.read_bytes(), b"keep me")
        self.assertEqual(one[0].name, "photo with spaces-1.jpg")
        self.assertEqual(two[0].name, "photo with spaces-2.jpg")

    def test_alternate_output_folder(self):
        dest = self.folder / "converted"
        dest.mkdir()
        with patch.object(converter.subprocess, "run", self.decoder):
            result = converter.convert(self.source, output_dir=dest)
        self.assertEqual(result[0].parent, dest)

    def test_decoder_failure(self):
        with patch.object(converter.subprocess, "run", return_value=
                          subprocess.CompletedProcess([], 1, "", "Unsupported codec")):
            with self.assertRaisesRegex(RuntimeError, "Unsupported codec"):
                converter.convert(self.source)
        self.assertEqual(list(self.folder.glob("*.jpg")), [])

    def test_decoder_produces_no_output(self):
        with patch.object(converter.subprocess, "run", return_value=
                          subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaisesRegex(RuntimeError, "No JPEG was produced"):
                converter.convert(self.source)

    def test_multiple_images(self):
        def multi(args, **kwargs):
            output = Path(args[4])
            output.with_name("image-1.jpg").write_bytes(JPEG)
            output.with_name("image-2.jpg").write_bytes(JPEG)
            return subprocess.CompletedProcess(args, 0, "", "")
        with patch.object(converter.subprocess, "run", multi):
            result = converter.convert(self.source)
        self.assertEqual([p.name for p in result],
                         ["photo with spaces-1.jpg", "photo with spaces-2.jpg"])

    def test_quality_and_missing_files(self):
        with self.assertRaises(ValueError):
            converter.convert(self.source, 101)
        with self.assertRaises(FileNotFoundError):
            converter.convert(self.folder / "missing.heic")
        with self.assertRaises(NotADirectoryError):
            converter.convert(self.source, output_dir=self.folder / "missing")
