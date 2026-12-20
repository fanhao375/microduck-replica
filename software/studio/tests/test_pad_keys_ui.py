"""「手柄 → 按键设置」页的纯计算（tests/pad_keys_ui_unit.mjs）纳入标准 unittest 回归。"""
import shutil
import subprocess
import unittest
from pathlib import Path

NODE = shutil.which('node')
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(NODE, '需要 Node 才能运行按键设置页的单测')
class PadKeysUiTests(unittest.TestCase):
    def test_pad_keys_ui(self):
        result = subprocess.run([NODE, '--test', str(ROOT / 'tests/pad_keys_ui_unit.mjs'),
                                 str(ROOT / 'tests/wii.test.mjs')], cwd=ROOT, capture_output=True,
                                text=True, encoding='utf-8', errors='replace', timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
