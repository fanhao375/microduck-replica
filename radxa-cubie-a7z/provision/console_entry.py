"""A7Z short console entry; preserve the existing hostname and Avahi identity."""
import ipaddress
import logging
import re
import sys
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = '20261212-console-alias'
log = logging.getLogger('cubie-provision.console')


class ConsoleEntryError(RuntimeError):
    pass


def console_identity(ssid):
    """Use the actual delivered hotspot suffix, including a legacy override."""
    match = re.search(r'_([0-9a-fA-F]{4})$', ssid)
    if not match:
        raise ConsoleEntryError('本机热点缺少有效的四位编号，不能发布公共备用中控名称')
    return match[1].lower()


def console_hostname(ssid):
    return 'duck-' + console_identity(ssid)


def studio_url(ssid):
    return 'http://' + console_hostname(ssid) + '.local/'


def lan_address(address):
    try:
        ip = ipaddress.IPv4Address(address)
    except ipaddress.AddressValueError as exc:
        raise ConsoleEntryError('中控短入口需要有效的本机 IPv4 地址') from exc
    if (ip.is_unspecified or ip.is_multicast or ip.is_loopback or ip.is_link_local
            or str(ip) == '10.42.0.1'):
        raise ConsoleEntryError('中控短入口不能绑定热点、通配或非局域网接口地址')
    return str(ip)


class AvahiAlias:
    """Keep one forward-only alias alive for the current LAN connection."""

    SERVICE = 'org.freedesktop.Avahi'
    NO_REVERSE = 16  # AVAHI_PUBLISH_NO_REVERSE, the system hostname owns the PTR
    REGISTERING = 1
    ESTABLISHED = 2

    def __init__(self):
        self.bus = None
        self.group = None
        self.target = None

    def _close(self):
        # A private connection owns the group. Closing it releases every record,
        # including an incomplete registration or one from a previous address.
        if self.bus is not None and self.bus.get_is_connected():
            self.bus.close()
        self.bus = self.group = self.target = None

    def update(self, hostname=None, address=None):
        if address is None:
            self._close()
            return
        address = lan_address(address)
        if not re.fullmatch(r'duck-[0-9a-f]{4}', hostname or ''):
            raise ConsoleEntryError('Invalid A7Z console alias')
        fqdn = hostname + '.local'
        try:
            import dbus
        except ImportError as exc:
            raise ConsoleEntryError('python3-dbus required for console alias') from exc
        try:
            if self.target == (fqdn, address):
                state = self.group.GetState(timeout=2)
                if state in (self.REGISTERING, self.ESTABLISHED):
                    return
                self._close()
                raise ConsoleEntryError('Avahi alias %s withdrawn, state %d' % (fqdn, state))
            self._close()
            self.bus = dbus.SystemBus(private=True)
            server = dbus.Interface(self.bus.get_object(self.SERVICE, '/'), self.SERVICE + '.Server')
            path = server.EntryGroupNew(timeout=2)
            self.group = dbus.Interface(self.bus.get_object(self.SERVICE, path), self.SERVICE + '.EntryGroup')
            self.group.AddAddress(-1, 0, self.NO_REVERSE, fqdn, address, timeout=2)
            self.group.Commit(timeout=2)
            self.target = (fqdn, address)
            log.info('Submitted console alias %s -> %s', fqdn, address)
        except dbus.DBusException as exc:
            self._close()
            raise ConsoleEntryError('Avahi alias %s failed: %s' % (fqdn, exc)) from exc


class ConsoleEntryHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._redirect(True)

    def do_HEAD(self):
        self._redirect(False)

    def do_POST(self):
        self.send_error(405, 'This endpoint only opens Studio')

    def _redirect(self, include_body):
        if len(self.headers.get_all('Host', [])) != 1:
            self.send_error(421, 'Unexpected Host')
            return
        host = self.headers.get('Host', '').strip().lower()
        name, separator, port = host.partition(':')
        address, bound_port = self.server.server_address[:2]
        if (host.count(':') > 1 or separator and port != str(bound_port)
                or name not in {self.server.console_hostname + '.local', self.server.original_host, address}):
            self.send_error(421, 'Unexpected Host')
            return
        # The actual local IP is already accepted by Studio's existing OriginGuard.
        # Never construct Location from a Host header or user-supplied next URL.
        destination = 'http://%s:8000/' % address
        body = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<title>打开鸭子中控</title><p><a href="' + destination
                + '">打开本机中控</a></p></html>').encode()
        self.send_response(302)
        self.send_header('Location', destination)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if include_body:
            self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


class ConsoleEntry:
    def __init__(self, alias=None, port=80):
        self.alias = alias or AvahiAlias()
        self.port = port
        self.server = None

    def _stop_server(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def sync(self, address, ssid):
        if not address:
            self.close()
            return
        try:
            address = lan_address(address)
            hostname = console_hostname(ssid)
        except ConsoleEntryError:
            self.close()
            raise
        if (self.server and self.server.server_address[0] == address
                and self.server.console_hostname == hostname):
            self.alias.update(hostname, address)
            return
        self.close()
        server = ThreadingHTTPServer((address, self.port), ConsoleEntryHandler)
        server.console_hostname = hostname
        server.original_host = socket.gethostname().lower() + '.local'
        try:
            self.alias.update(hostname, address)
        except Exception:
            server.server_close()
            raise
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.server = server
        log.info('本机中控短入口 %s -> http://%s:8000/', studio_url(ssid), address)

    def close(self):
        self._stop_server()
        self.alias.update()


if __name__ == '__main__':
    if sys.argv[1:] != ['--clear-alias']:
        raise SystemExit('Usage: console_entry.py --clear-alias')
    # Old units invoke --clear-alias on stop. D-Bus releases the record on exit.
