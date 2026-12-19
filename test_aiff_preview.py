from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

CLI = Path(__file__).with_name("aiff_preview.py")


def chunk(name, data):
    return struct.pack(">4sI", name, len(data)) + data + b"\0" * (len(data) % 2)


def aiff(samples, bits=16, channels=1, rate=8000, offset=0, variant=b"AIFF", frames=None):
    frames = len(samples) // channels if frames is None else frames
    payload = b"".join(n.to_bytes(bits // 8, "big", signed=True) for n in samples)
    e = rate.bit_length() - 1
    extended = struct.pack(">HQ", e + 16383, rate << (63 - e))
    common = chunk(b"COMM", struct.pack(">HIH", channels, frames, bits) + extended)
    sound = chunk(b"SSND", struct.pack(">II", offset, 0) + b"\0" * offset + payload)
    body = variant + common + chunk(b"JUNK", b"odd") + sound
    return struct.pack(">4sI", b"FORM", len(body)) + body


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "track.aiff"
        self.dest = self.root / "preview.wav"

    def run_cli(self):
        return subprocess.run([sys.executable, str(CLI), str(self.source), str(self.dest)],
                              capture_output=True, text=True, check=False)

    def test_stereo_16_bit_samples_and_offset(self):
        samples = [-32768, 32767, -2, 17]
        original = aiff(samples, channels=2, rate=44100, offset=3)
        self.source.write_bytes(original)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.source.read_bytes(), original)
        with wave.open(str(self.dest), "rb") as wav:
            self.assertEqual(wav.getparams()[:4], (2, 2, 44100, 2))
            self.assertEqual(wav.readframes(2), struct.pack("<hhhh", *samples))

    def test_signed_8_bit_maps_to_unsigned_and_pads_riff(self):
        self.source.write_bytes(aiff([-128, 0, 127], bits=8))
        self.assertEqual(self.run_cli().returncode, 0)
        raw = self.dest.read_bytes()
        self.assertEqual(len(raw) % 2, 0)
        self.assertEqual(struct.unpack_from("<I", raw, 4)[0], len(raw) - 8)
        with wave.open(str(self.dest), "rb") as wav:
            self.assertEqual(wav.readframes(3), bytes([0, 128, 255]))

    def test_24_and_32_bit_samples_are_preserved(self):
        for width in (3, 4):
            with self.subTest(width=width):
                samples = [-(1 << (width * 8 - 1)), 17, 0x12345]
                self.source.write_bytes(aiff(samples, bits=width * 8))
                result = self.run_cli()
                self.assertEqual(result.returncode, 0, result.stderr)
                with wave.open(str(self.dest), "rb") as wav:
                    self.assertEqual(wav.getsampwidth(), width)
                    self.assertEqual(wav.readframes(3), b"".join(
                        n.to_bytes(width, "little", signed=True) for n in samples))
                self.dest.unlink()

    def test_invalid_input_does_not_create_preview(self):
        for invalid in (aiff([1, 2])[:-1], aiff([1, 2], frames=3),
                        aiff([1, 2], variant=b"AIFC"), b"not aiff"):
            with self.subTest(length=len(invalid)):
                self.source.write_bytes(invalid)
                self.assertEqual(self.run_cli().returncode, 1)
                self.assertFalse(self.dest.exists())

    def test_never_overwrites_existing_preview(self):
        self.source.write_bytes(aiff([1, 2]))
        self.dest.write_bytes(b"existing file")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.dest.read_bytes(), b"existing file")


if __name__ == "__main__":
    unittest.main()
