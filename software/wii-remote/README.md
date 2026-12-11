# Optional Wii Remote controller

[Русский](README.ru.md)

Experimental adapter for the upright Wii Remote (A, 1 and 2 buttons), without
Nunchuk. It reads Linux `hid-wiimote` buttons and exposes a gamepad through
`uinput`. The existing `padd` service still sends robot intents. Python standard
library only; repository Apache-2.0 license applies.

**The original controller remains the default.** The stock image builder and
signed updater do not install this directory. Installing it separately also
leaves Wii disabled. Only `microduck-controller wii` enables it. Selection is
over SSH; no Studio picker is added.

## Install and select

Requires Linux, systemd, udev, BlueZ, Python 3.8+, `kmod`, `hid-wiimote` / `uinput`
drivers and stock `robotd` / `padd`. Use native gamepad mode (`[netpad] enabled =
false` in the existing robotd configuration); the adapter does not change it.

Support the robot and use the existing emergency stop to release torque before
stopping services. Installation and selection refuse to proceed while `robotd`
or `padd` is active. Neither is restarted automatically.

From a checkout on the board:

```sh
sudo systemctl stop padd.service robotd.service
sudo python3 software/wii-remote/controller.py install
microduck-controller status
# original
```

Install/reinstall always resets to `original`, including removal of autostart and
module-load settings from the earlier custom Wii image. Stock service units,
robot configuration and Bluetooth pairing records are left unchanged.

Disconnect other gamepads, then select Wii:

```sh
sudo microduck-controller wii
microduck-controller status
# wii
systemctl status microduck-wiimote.service --no-pager
```

The saved choice survives reboot; the service can wait for a remote to connect.
Selection fails if another gamepad or multiple Wii Remotes are already connected.
Use only one controller at a time; do not connect other gamepads while using Wii.
This is not a multiplexer: `padd` retains its existing device selection behavior.
Failed activation clears the Wii opt-in and attempts to stop/disable the adapter.
`status` reports the saved choice, not service health.

To return to the original controller:

```sh
sudo systemctl stop padd.service robotd.service
sudo microduck-controller original
microduck-controller status
# original
```

This stops/disables the adapter, removes its virtual gamepad and restores normal
udev classification of the physical Wii device. Disconnect Wii and reconnect the
original gamepad. Once the intended controller is connected, resume the services:

```sh
sudo systemctl start robotd.service padd.service
```

Both systemd and the adapter require `/etc/microduck-controller/wii-enabled`.
Direct invocation without it creates no input device. The conditional udev
overrides never hide other gamepads. Drivers load on Wii service startup, not
on installation. No controller identity or pairing keys are bundled.

## Pairing

Pair over SSH; the Studio wizard has not been validated with the physical Wii
device and virtual gamepad combination. Run `sudo bluetoothctl`, then:

```text
power on
agent KeyboardDisplay
default-agent
scan on
```

Press the red SYNC button under the battery cover. Find your remote (usually
`Nintendo RVL-CNT-01` or `Nintendo RVL-CNT-01-TR`) and use its actual MAC below:

```text
pair AA:BB:CC:DD:EE:FF
trust AA:BB:CC:DD:EE:FF
connect AA:BB:CC:DD:EE:FF
info AA:BB:CC:DD:EE:FF
scan off
quit
```

Look for `Connected: yes`. If a PIN is requested or pairing fails, keep the exact
diagnostic instead of guessing; Wii pairing depends on BlueZ support. Release
every button, inspect `Microduck Wii Remote` input in Studio and test the stop
command with the robot supported before motion. Bluetooth connection alone is
not proof that robot control works. Logs:

```sh
journalctl -u microduck-wiimote.service -n 40 --no-pager
```

## Controls

Hold the remote upright, directional pad at the top. B is on the back.

| Wii input | Virtual input / intended stock action |
| --- | --- |
| Hold B + up / down | Forward / reverse, 25% stick deflection |
| Hold B + left / right | Turn, 25% stick deflection |
| Release B | Zero movement axes; servo torque remains enabled |
| Hold B, then press + | Start; stock stand / walking toggle |
| − or Home | Short Select pulse; stock emergency torque release |
| A, 1, 2 | Unassigned |

Release all buttons on connection and after a stop to rearm. Holding + before B
cannot trigger Start. Select lasts 150 ms, so holding − does not invoke the stock
two-second shutdown gesture. Disconnect removes the virtual gamepad; the stock
controller determines loss-of-input behavior. Accelerometer, pointer, LEDs,
rumble and extensions are not implemented.

## Image installation and verification

Optional installation into a mounted offline image root, with no host service
commands; this also defaults to `original` and does not rebuild or flash an image:

```sh
sudo python3 software/wii-remote/controller.py install --root /mnt/robot-root
```

Unit tests:

```sh
python3 -m unittest discover -s software/wii-remote -v
```

Three Linux integration tests are skipped unless explicitly enabled. **Run them
only in an isolated Linux VM/container, never on a robot:** they create gamepads,
emit control inputs and temporarily install a udev rule. They require root,
writable `/dev/uinput`, `/dev/input`, `udevadm` and a clean udev configuration.

```sh
MICRODUCK_WII_UINPUT_TEST=1 python3 -m unittest discover -s software/wii-remote -v
systemd-analyze verify software/wii-remote/microduck-wiimote.service
```

Verified in isolated Linux: default-off installation, saved choice, failed-start
recovery, refusal to switch with running control services or conflicting gamepads,
button mapping, evdev/uinput delivery, device removal, and udev restoration without
changing another gamepad. Selector service calls are mocked; the systemd unit is
syntax-checked, not boot-tested.

**Not yet verified:** real Wii Bluetooth pairing, ARM board service startup,
end-to-end native `padd` input and physical robot movement/stop behavior. An earlier
ARM `padd` attempt under QEMU hit `EVIOCGID: ENOTTY` and is not acceptance evidence.
Hardware validation is required before this feature can be considered ready.

Button codes follow [Linux hid-wiimote](https://github.com/torvalds/linux/blob/v6.1/drivers/hid/hid-wiimote-modules.c).
