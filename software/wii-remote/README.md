# Wii Remote via Studio pairing

[Русский](README.ru.md)

In Studio, open the gamepad pairing wizard, press the remote's red SYNC button
and select the Nintendo device. Use one controller at a time. For a bare remote,
udev starts the adapter when the main Bluetooth input appears. The adapter passes
its Bluetooth address to the virtual gamepad so Studio can match the paired device.
Disconnecting the remote removes the gamepad. Other controllers use stock input.

Release all buttons before testing **Microduck Wii Remote** in Studio. With
the robot supported and torque off, check the D-pad alone for left stick Y and
right stick X at 25% travel. Release the D-pad to center both sticks. Hold B then
press + for Start. Minus or Home pulses Select. Release all buttons to rearm.
Finish the test manually because automatic completion requires over 50% stick travel.
Verify emergency stop on the supported robot before testing movement.

## Installation

This experimental module is optional. On a stock system with systemd, udev,
Python 3, hid-wiimote, UHID and hid-generic, disconnect the remote and run
the following commands from this directory. The 1104 image and the 2026.12.9
Studio update do not install these files.

```sh
sudo install -Dm644 wiimote_gamepad.py /usr/local/lib/microduck-wiimote/wiimote_gamepad.py
sudo install -Dm644 microduck-wiimote@.service /etc/systemd/system/microduck-wiimote@.service
sudo systemctl daemon-reload
sudo install -Dm644 99-microduck-wiimote.rules /etc/udev/rules.d/99-microduck-wiimote.rules
sudo udevadm control --reload-rules
```

To remove the adapter, disconnect the remote, remove these three installed files
and reload the systemd manager and udev rules.

Run `python3 -m unittest discover` here for button tests. For the integration
test, use an isolated Linux VM with the rule installed, hid-wiimote and uhid
loaded, and no active systemd device manager. Set `MICRODUCK_WII_UHID_TEST=1`.
The test simulates a Wii Remote through the kernel and starts the adapter itself.
