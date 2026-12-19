"""Fail closed on mismatched Radxa inputs before invoking any build tools."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


HOOK = Path(__file__).resolve().parents[1] / "radxa-zero3w" / "sdio.sh"


@unittest.skipUnless(shutil.which("bash"), "requires Bash")
class RadxaSDIO(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "etc").mkdir()
        self.release = self.root / "etc/armbian-release"
        self.release.write_text("BOARD=radxa-zero3\nARCH=arm64\n")

    def run_hook(self, root):
        return subprocess.run(["bash", HOOK, root], capture_output=True, text=True)

    def test_refuses_live_system(self):
        result = self.run_hook("/")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("offline root", result.stderr)

    def test_other_images_are_untouched(self):
        for board in ("orangepi-zero3w", "radxa-cubie-a7z"):
            with self.subTest(board=board):
                original = f"BOARD={board}\nARCH=arm64\n"
                self.release.write_text(original)
                result = self.run_hook(self.root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.release.read_text(), original)
        self.release.unlink()
        self.assertEqual(self.run_hook(self.root).returncode, 0)

    def test_unexpected_device_tree(self):
        boot = self.root / "boot/extlinux"
        boot.mkdir(parents=True)
        (boot / "extlinux.conf").write_text("  fdt /boot/dtb/other.dtb\n")
        result = self.run_hook(self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected boot device tree", result.stderr)

    @unittest.skipUnless(shutil.which("sha256sum"), "requires sha256sum")
    def test_unverified_kernel_stops_build_before_download(self):
        boot = self.root / "boot/extlinux"
        boot.mkdir(parents=True)
        (boot / "extlinux.conf").write_text("  fdt /boot/dtb/rockchip/rk3566-radxa-zero3.dtb\n")
        kernel = self.root / "boot/vmlinuz-6.1.115-vendor-rk35xx"
        kernel.write_bytes(b"other kernel")
        result = self.run_hook(self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected SHA-256", result.stderr)
        self.assertEqual(kernel.read_bytes(), b"other kernel")


if __name__ == "__main__":
    unittest.main()
