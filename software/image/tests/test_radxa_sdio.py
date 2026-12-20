"""Fail closed on mismatched Radxa inputs before invoking any build tools."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


BASH = shutil.which("bash")
HOOK = Path(__file__).resolve().parents[1] / "radxa-zero3w" / "sdio.sh"


@unittest.skipUnless(BASH, "requires Bash")
class RadxaSDIO(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "etc").mkdir()
        self.release = self.root / "etc/armbian-release"
        self.release.write_text("BOARD=radxa-zero3\nARCH=arm64\n", newline="\n")

    def run_hook(self, root, *options):
        return subprocess.run([BASH, HOOK.as_posix(), Path(root).as_posix(), *options], capture_output=True, text=True)

    def test_fixed_1104_never_skips_board_validation(self):
        for marker in ("BOARD=radxa-cubie-a7z\n", None):
            with self.subTest(marker=marker):
                if marker is None:
                    self.release.unlink()
                else:
                    self.release.write_text(marker, newline="\n")
                result = self.run_hook(self.root, "--require-zero3w")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("expected Radxa ZERO 3W", result.stderr)

    def test_required_mode_still_checks_architecture(self):
        self.release.write_text("BOARD=radxa-zero3\nARCH=amd64\n", newline="\n")
        result = self.run_hook(self.root, "--require-zero3w")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("wrong architecture", result.stderr)

    def test_refuses_live_system(self):
        result = self.run_hook("/")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("offline root", result.stderr)

    def test_other_images_are_untouched(self):
        for board in ("orangepi-zero3w", "radxa-cubie-a7z"):
            with self.subTest(board=board):
                original = f"BOARD={board}\nARCH=arm64\n"
                self.release.write_text(original, newline="\n")
                result = self.run_hook(self.root)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.release.read_text(), original)
        self.release.unlink()
        self.assertEqual(self.run_hook(self.root).returncode, 0)

    def test_unexpected_device_tree(self):
        boot = self.root / "boot/extlinux"
        boot.mkdir(parents=True)
        (boot / "extlinux.conf").write_text("  fdt /boot/dtb/other.dtb\n", newline="\n")
        result = self.run_hook(self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected boot device tree", result.stderr)

    @unittest.skipUnless(shutil.which("sha256sum"), "requires sha256sum")
    def test_unverified_kernel_stops_build_before_download(self):
        boot = self.root / "boot/extlinux"
        boot.mkdir(parents=True)
        (boot / "extlinux.conf").write_text("  fdt /boot/dtb/rockchip/rk3566-radxa-zero3.dtb\n", newline="\n")
        kernel = self.root / "boot/vmlinuz-6.1.115-vendor-rk35xx"
        kernel.write_bytes(b"other kernel")
        result = self.run_hook(self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected SHA-256", result.stderr)
        self.assertEqual(kernel.read_bytes(), b"other kernel")


if __name__ == "__main__":
    unittest.main()
