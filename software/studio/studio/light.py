"""Bounded client for the optional J6 controller. Studio never opens GPIO."""
import asyncio
import json

from pathlib import Path

from deploy.j6.protocol import check_board, validate
from . import helper


def supported():
    """Read only the device tree. The installer independently checks board and pin ownership."""
    root = Path("/proc/device-tree")
    try:
        check_board((root / "model").read_text().rstrip("\0"), (root / "compatible").read_text())
    except (OSError, UnicodeError, RuntimeError):
        return False
    return True


async def enable():
    if not supported():
        return {"ok": False, "error": "仅支持瑞莎 ZERO 3W 的 J6 灯板。"}, 409
    ok, reason, _ = await asyncio.to_thread(helper._call, "j6-enable", {"confirmed": True}, timeout=260)
    if not ok:
        if reason in ("busy", "native_update_active", "imu_redo_active"):
            message = "请等待更新、标定或动作结束后重试。"
        elif reason in ("bad_verb", "j6_gate", "j6_untrusted"):
            message = "请检查 Studio 安装包和更新服务。"
        else:
            message = "启用失败，请核对引脚、编译器和已有灯控服务。"
        return {"ok": False, "error": message, "installed": False, "can_enable": True}, 409
    return await request({"action": "status"})


async def exchange(command):
    reader, writer = await asyncio.open_unix_connection("/run/microduck-j6.sock", limit=2048)
    try:
        writer.write(json.dumps(command, separators=(",", ":"), allow_nan=False).encode() + b"\n")
        await writer.drain()
        line = await reader.readline()
        if not line.endswith(b"\n"):
            raise ValueError
        return json.loads(line)
    finally:
        writer.close()
        await writer.wait_closed()


async def request(command):
    try:
        result = await asyncio.wait_for(exchange(command), timeout=4)
        if not isinstance(result, dict) or type(result.get("ok")) is not bool:
            raise ValueError
        if not result["ok"]:
            if not isinstance(result.get("error"), str):
                raise ValueError
            return {"ok": False, "error": result["error"]}, 409
        if type(result.get("active")) is not bool:
            raise ValueError
        if result["active"]:
            current = {k: v for k, v in result.items() if k not in ("ok", "active")}
            validate(current)
            if current["action"] in ("off", "status"):
                raise ValueError
            return result, 200
        return {"ok": True, "active": False}, 200
    except FileNotFoundError:
        return {"ok": False, "installed": False, "can_enable": supported(),
                "error": "未检测到 J6 灯控服务，当前仅可预览。"}, 503
    except (OSError, asyncio.TimeoutError, ValueError, RecursionError):
        return {"ok": False, "error": "灯控服务未响应，请重新检查 J6。"}, 503
