# Wii Remote via Studio pairing

[Русский](README.ru.md)

In Studio, open the gamepad pairing wizard, press the remote's red SYNC button
and select the Nintendo device. Use one controller at a time. For a bare remote,
udev starts the adapter when the main Bluetooth input appears. The adapter passes
its Bluetooth address to the virtual gamepad so Studio can match the paired device.
Disconnecting the remote removes the gamepad. Other controllers use stock input.

## Wii Remote controls

**Use Home for emergency stop with the default input map.** First update Studio
to a version that recognizes **Microduck Wii Remote v2**, then install the v2
adapter separately. The original **Microduck Wii Remote** sends Select on both
Minus and Home. On v2, Minus alone sends LT. If you remapped physical inputs,
check Select and Start in Studio before relying on the printed labels.
Retest emergency stop after replacing the adapter, even on the same remote.

The tables below describe v2 with the public control.69 factory bindings.
Custom bindings take precedence. The first 10% step can be inside the dead zone.
 Home overrides other
inputs with a short Select pulse (150 ms). Support the robot as it relaxes.
Release every button to resume control.

Hold the rear B trigger before pressing a second button. Release the D-pad
before changing layers. Walking works without B.

### Starting and adjusting walking

1. Support the duck. If torque is off, hold B, press +, release both buttons and wait for it to stand steadily.
2. If the duck is holding its stance, press B and + again and release both buttons. Skip this step if Studio already shows that the duck is ready to walk.
3. Hold ↑ or ↓ to move, or ← or → to turn. Leave B released.
4. While holding a direction, tap + to speed up or − to slow down. Virtual stick deflection starts at 10%. Each press changes it by 10 percentage points, from 10% to 100%. Holding the button does not repeat the adjustment. Studio shows the current deflection. Actual speed depends on the walking policy.
5. Release the D-pad to stop. The next movement starts at 10%. Press B and + to return to standing.

Press the direction first. Speed adjustments do not trigger the beak or sound. To use the beak, release all buttons and press + or − separately.

### Button assignments

| Wii Remote | Xbox | Default action |
| --- | --- | --- |
| ↑ / ↓ | Left stick Y | Walk forward / backward |
| ← / → | Right stick X | Turn |
| A | A | Ground pick |
| 1 / 2 | LB / RB | Left / right kick |
| − | LT | Open the beak and sustain the sound while held |
| + | RT | Open the beak and quack |
| B and + | Start | Stand, start walking or stop, depending on posture |
| B and − together | D-pad down | Sit / stand |
| B and A | X | Roll forward, hold to repeat |
| B and 1 | Y | Toggle head control |
| B and 2 | B | Toggle body control |
| B and ← / → | Left stick X | Strafe |
| B and ↑ / ↓ | Right stick Y | Pitch the neck or body in the corresponding mode |

### Hold B and Minus, then press a third button

Press B and − together and add the third button within 0.3 seconds.
Holding just B and − triggers sit / stand once after 0.3 seconds.
A shorter tap triggers it on release. Release all buttons after **one** command.
Pressing all three at once does not activate the command.

| Third button | Xbox | Default action |
| --- | --- | --- |
| ↑ for 3 s | D-pad up | Toggle walking / skating with wheels and the roller model |
| ← | D-pad left | Handstand |
| → | D-pad right | Relax and restart the servos. Support the robot |
| 1 | L3 | Jump |
| 2 for 2 s | Hold Select | Sit, relax and power off. Releasing early triggers emergency stop |

The adapter does not generate Guide or R3. While holding B, strafing uses
10% stick travel and tilt uses 25%. Triggers are digital. Check the current
actions in Studio before trying a chord. A late third button may arrive
after D-pad down has already been sent.

Release all buttons before testing **Microduck Wii Remote v2** in Studio. With
the robot supported and torque off, check Home first. Release the D-pad to
center both sticks. Finish the test manually because automatic completion
requires over 50% stick travel. Verify emergency stop on the supported robot
before testing movement.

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
