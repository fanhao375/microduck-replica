"""Read-only A7Z pad.status provider. No robot or Bluetooth mutations."""
import json
import os
from pathlib import Path
import socketserver
import subprocess


def collect(objects, root=Path('/sys/class/input')):
    if not any('org.bluez.Adapter1' in v for v in objects.values()):
        raise RuntimeError('Bluetooth adapter status unavailable')
    pads = []
    for interfaces in objects.values():
        d = interfaces.get('org.bluez.Device1')
        if d is None:
            continue
        uuids = {str(u).lower() for u in d.get('UUIDs', [])}
        name = str(d.get('Name', d.get('Alias', 'Bluetooth input')))
        hid = ('org.bluez.Input1' in interfaces or
               any(u.startswith(('00001124-', '00001812-')) for u in uuids) or
               str(d.get('Icon', '')).startswith('input-') or
               any(s in name.lower() for s in ('gamepad', 'controller', 'joystick', '8bitdo', 'xbox', 'dualshock', 'dualsense')))
        # Connected but unclassified devices are conservatively treated as input.
        if hid or bool(d.get('Connected')):
            if 'Connected' not in d:
                raise RuntimeError('Bluetooth connection status missing')
            pads.append(dict(mac=str(d.get('Address', '')), name=name,
                             paired=bool(d.get('Paired')), trusted=bool(d.get('Trusted')),
                             connected=bool(d['Connected'])))
    # Sysfs renders native unsigned-long bitmap words, high word first (A7Z 64-bit).
    events = sorted(p for p in root.iterdir() if p.name.startswith('event'))
    for event in events:
        device = event / 'device'
        words = (device / 'capabilities/key').read_text().split()
        if not words:
            raise RuntimeError('Empty input capability bitmap')
        bits = sum(int(w, 16) << (64*i) for i, w in enumerate(reversed(words)))
        if bits & (((1 << 64)-1) << 256):  # BTN_JOYSTICK through BTN_THUMBR
            pads.append(dict(mac='input:'+event.name, name=(device/'name').read_text().strip(),
                             paired=False, trusted=False, connected=True))
    return pads


def status():
    import dbus
    bus = dbus.SystemBus(private=True)
    try:
        objects = dbus.Interface(bus.get_object('org.bluez', '/'),
                                'org.freedesktop.DBus.ObjectManager').GetManagedObjects(timeout=1)
    finally:
        bus.close()
    pads = collect(objects)
    state = subprocess.run(['systemctl', 'show', 'padd.service', '--property=ActiveState', '--value'],
                           capture_output=True, text=True, timeout=1, check=True).stdout.strip()
    if not state:
        raise RuntimeError('padd state unavailable')
    return dict(pads=pads, driver=state)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(20)
        while True:
            raw = self.rfile.readline(65537)
            if not raw or len(raw) > 65536:
                return
            rid = None
            try:
                request = json.loads(raw)
                rid = request.get('id')
                if request.get('method') != 'pad.status':
                    reply = dict(error=dict(code=-32601, message='Read-only provider supports pad.status only'))
                elif request.get('params') not in ({}, None):
                    reply = dict(error=dict(code=-32602, message='Expected empty params'))
                else:
                    reply = dict(result=status())
            except Exception as exc:
                reply = dict(error=dict(code=-32000, message='Pad status unavailable: '+str(exc)))
            self.wfile.write((json.dumps(dict(jsonrpc='2.0', id=rid, **reply))+'\n').encode())


if __name__ == '__main__':
    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    path = '/run/a7z-pad-status/control.sock'
    if os.path.exists(path):
        os.unlink(path)
    with Server(path, Handler) as server:
        os.chmod(path, 0o600)
        server.serve_forever()
