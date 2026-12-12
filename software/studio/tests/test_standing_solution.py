import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import onboard
from studio.imu import ImuBackend


def result(bus, cal, rec):
    return onboard.imu_row({"bus": bus, "calib": {"calibration": cal}}, rec, {"kind": "motion"})


def check_standing_solution():
    old, new = [1, 0, 0, 0], [0.99996, 0.009, 0, 0]
    board = {"protocol": "feetech", "board": "ft6", "identity": [6, 0, 0, 0, 242]}
    bus = {"imu_bus": board, "native": {"imu_source": "bus"}}
    cal = {"imu_mount_quat": old, "imu_mount_verified": True, "imu_bus_protocol": "feetech"}
    record = {}
    log = SimpleNamespace(info=lambda *a, **kw: None, error=lambda *a, **kw: None)
    def put(k, v, **kwargs):
        record[k] = v
        return True
    book = SimpleNamespace(wall=lambda: 10, _put=put)
    endpoint = SimpleNamespace(on_check=lambda c: onboard.Onboarding.note_imu_check(book, c), log=log)
    solved = {"mode": "full", "ok": True, "quality": {"grade": "good"}, "mount": new,
              "parts": {"total_deg": 1.03, "stand_tilt_deg": 0.8}}
    view = {"source": "bus", "imu_bus": board}
    def record_check(res):
        return ImuBackend._check(endpoint, res, view, old, True, "test")
    assert record_check(solved)["recorded"]
    assert result(bus, cal, record)["state"] == "ok"
    cal["imu_mount_quat"] = [-v for v in new]
    assert result(bus, cal, record)["state"] == "ok"
    changed = copy.deepcopy(bus)
    changed["imu_bus"]["identity"][-1] += 1
    assert result(changed, cal, record)["state"] != "ok"
    assert result(bus, dict(cal, imu_mount_verified=False), record)["state"] != "ok"
    assert result(bus, dict(cal, imu_mount_quat=[0, 1, 0, 0]), record)["state"] != "ok"
    for overrides in ({"confirm": ["review"]}, {"mode": "coarse"}, {"ok": False},
                      {"parts": {"total_deg": 2.2, "stand_tilt_deg": 1.0}},
                      {"parts": {"total_deg": 1.1, "stand_tilt_deg": 6.0}}):
        record_check(dict(solved, **overrides))
        assert result(bus, cal, record)["state"] != "ok", overrides



class StandingSolutionTest(unittest.TestCase):
    def test_solve_and_readback(self):
        check_standing_solution()
