"""Call the fixed voice-headset helper; never invoke the gamepad pairing flow."""
from . import helper


def request(body):
    ok, result, detail = helper._call('voice-bluetooth', body, 15 if body.get('action') == 'status' else 85)
    if not ok:
        reason = detail.get('reason') if isinstance(detail, dict) else None
        raise RuntimeError(reason or '语音蓝牙操作未完成：' + str(result))
    data = detail.get('data') if isinstance(detail, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError('语音蓝牙服务未返回有效状态，请更新控制器软件')
    return data
