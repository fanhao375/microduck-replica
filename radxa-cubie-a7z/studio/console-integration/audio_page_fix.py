"""Apply the reviewed media-page fix to the pinned A7Z backend."""
BEFORE = '            if conn is None or conn in self._gone or conn in self._closed:\n                raise Refused("请先回到手柄遥控区操作语音")'
AFTER = '            # Audio switches are also available on the voice/media page.\n            # Leaving the driving area must not grant driving access or block audio.\n            if conn is None or conn in self._gone:\n                raise Refused("页面连接已断开，请刷新后操作语音")'
def apply(text):
    if text.count(BEFORE) != 1:
        raise ValueError("unexpected audio handler baseline")
    return text.replace(BEFORE, AFTER)
