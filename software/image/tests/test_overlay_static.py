#!/usr/bin/env python3
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import BASE, REAL_OVERLAY, require_sh  # noqa: E402


class OverlayStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        require_sh()

    def test_padd_dropin(self):
        p = REAL_OVERLAY / "etc/systemd/system/padd.service.d/zzzz-replica-padd.conf"
        text = p.read_text(encoding="utf-8")
        self.assertNotIn("startup_gate", text)
        self.assertIn(
            "ExecStart=/opt/robot/feetech-ft5-r5/padd --socket /run/robotd.sock "
            "--config /etc/robot/feetech-ft5/robotd.toml --max-head 2.5 "
            "--input-settings /etc/robot/feetech-ft5/pad-settings.json",
            text,
        )
        self.assertIn("RuntimeDirectory=padd", text)
        self.assertIn("RestartPreventExitStatus=78", text)
        self.assertTrue(text.startswith("#"))

    def test_studio_dropin(self):
        p = REAL_OVERLAY / "etc/systemd/system/microduck-studio.service.d/10-image.conf"
        text = p.read_text(encoding="utf-8")
        self.assertIn("ExecStart=/usr/bin/python3 -I run.py --listen 0.0.0.0:8000", text)
        self.assertNotIn("二号鸭", text)

    def test_enable_list(self):
        lines = [line.strip() for line in
                 (REAL_OVERLAY / "enable.list").read_text(encoding="utf-8").splitlines()]
        self.assertIn("ssh.service", lines)

    def test_ssh_generates_missing_host_keys(self):
        # 10-21 验收卡：sshd-keygen 靠 ConditionFirstBoot，空 machine-id 不算第一次开机，钥匙没生成、sshd 起不来
        conf = REAL_OVERLAY / "etc/systemd/system/ssh.service.d/10-microduck-hostkeys.conf"
        lines = [line.strip() for line in conf.read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.startswith("#")]
        self.assertEqual(lines, ["[Service]", "ExecStartPre=",
                                 "ExecStartPre=/usr/bin/ssh-keygen -A",
                                 "ExecStartPre=/usr/sbin/sshd -t"])

    def test_model_doc(self):
        text = (REAL_OVERLAY / "usr/share/doc/microduck/模型说明.txt").read_text(encoding="utf-8")
        self.assertIn("本镜像 /opt/robot/feetech-ft5-r5/models/ 和 roller/ 下列出的全部模型", text)
        self.assertNotIn("本目录中当前五个自训练策略", text)
        self.assertIn("@@MODEL_LIST@@", text)
        self.assertIn("个人非商业使用许可", text)

    def test_signal_traps(self):
        for rel in ["apply-rootfs.sh", "build-image.sh", "capture-payload.sh"]:
            text = (BASE / rel).read_text(encoding="utf-8")
            self.assertIn("trap 'exit 130' INT", text, rel)
            self.assertIn("trap 'exit 143' TERM", text, rel)
            self.assertIn("trap 'exit 129' HUP", text, rel)

    def test_overlay_has_no_symlinks(self):
        for root, dirs, files in os.walk(REAL_OVERLAY):
            for name in dirs + files:
                self.assertFalse(os.path.islink(os.path.join(root, name)), name)

    def test_thermal_power_tuning_overlay(self):
        script = REAL_OVERLAY / "usr/local/sbin/microduck-cpufreq-tune"
        script_text = script.read_text(encoding="utf-8")
        self.assertIn("schedutil", script_text)
        self.assertIn("1800000", script_text)
        self.assertIn("fde40000.npu", script_text)
        self.assertIn("[follow]", script_text)

        unit = REAL_OVERLAY / "etc/systemd/system/microduck-cpufreq-tune.service"
        unit_text = unit.read_text(encoding="utf-8")
        self.assertIn("After=armbian-hardware-optimize.service", unit_text)
        self.assertNotIn("After=multi-user.target", unit_text)
        self.assertIn("ExecStart=/usr/local/sbin/microduck-cpufreq-tune", unit_text)

        enable_lines = [line.strip() for line in
                        (REAL_OVERLAY / "enable.list").read_text(encoding="utf-8").splitlines()]
        self.assertIn("microduck-cpufreq-tune.service", enable_lines)

        mode_lines = [line.strip() for line in
                      (REAL_OVERLAY / "modes.list").read_text(encoding="utf-8").splitlines()]
        self.assertIn("usr/local/sbin/microduck-cpufreq-tune 0755", mode_lines)

        blacklist = REAL_OVERLAY / "etc/modprobe.d/blacklist-panfrost.conf"
        self.assertIn("blacklist panfrost", blacklist.read_text(encoding="utf-8"))

        apply_text = (BASE / "apply-rootfs.sh").read_text(encoding="utf-8")
        for link in (
            "multi-user.target.wants/nfcd.service",
            "multi-user.target.wants/rsyslog.service",
            "getty.target.wants/getty@tty1.service",
            "multi-user.target.wants/systemd-networkd.service",
            "sockets.target.wants/systemd-networkd.socket",
        ):
            self.assertIn(link, apply_text)
        self.assertNotIn("multi-user.target.wants/btd.service", apply_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
