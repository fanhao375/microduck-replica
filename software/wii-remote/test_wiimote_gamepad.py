import struct
import unittest
from wiimote_gamepad import (Mapping, B, A, ONE, TWO, PLUS, MINUS, HOME,
                              UP, DOWN, LEFT, RIGHT, WIIMOTE_KEYS, NAME, report)


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.mapper = Mapping()

    def check(self, keys=(), *, buttons=(), axes=None, now=1):
        output, sticks = self.mapper.frame(keys, now)
        self.assertEqual({k for k, v in output.items() if v}, set(buttons))
        self.assertEqual({k: v for k, v in sticks.items() if v}, axes or {})

    def test_connection_with_held_buttons_requires_release(self):
        for key in WIIMOTE_KEYS - {HOME}:
            self.mapper = Mapping()
            self.check({key, B})
            self.check({key})
            self.check()
            self.check({B, PLUS}, buttons=[315])

    def test_plain_and_shifted_buttons_are_exclusive(self):
        for key, plain, shifted in ((A, 304, 308), (ONE, 310, 307), (TWO, 311, 305)):
            self.check()
            self.check({key}, buttons=[plain])
            self.check({key, B})  # pressing B second never fires another action
            self.check({B})
            self.check({B, key}, buttons=[shifted])
            self.check({B, key}, buttons=[shifted], now=5)
            self.check({key}, now=6)  # releasing B first cannot trigger the plain key

    def test_triggers_and_start(self):
        self.check()
        self.check({MINUS}, axes={2: 255})
        self.check({PLUS}, axes={5: 255})
        self.check({PLUS, B})
        self.check({B})
        self.check({B, PLUS}, buttons=[315])
        self.check({PLUS})
        self.check()
        self.check({B, PLUS}, buttons=[315])

    def test_directions_and_opposites(self):
        for modifier, x, y, travel_y in ((set(), 3, 1, 3277), ({B}, 0, 4, 8192)):
            self.check()
            for key, axis, value in ((UP, y, -travel_y), (DOWN, y, travel_y),
                                     (LEFT, x, -3277), (RIGHT, x, 3277)):
                self.check(modifier | {key}, axes={axis: value})
            self.check(modifier | {UP, DOWN, LEFT, RIGHT})
            self.check(modifier | {UP, LEFT}, axes={x: -3277, y: -travel_y})
            self.check(modifier | {LEFT}, axes={x: -3277})
            self.check()

    def test_speed_changes_once_per_press_and_stays_with_held_direction(self):
        self.check()
        self.check({UP}, axes={1: -3277})
        self.check({UP, PLUS}, axes={1: -6553})
        self.check({UP, PLUS}, axes={1: -6553}, now=5)
        self.check({UP, RIGHT}, axes={1: -6553, 3: 6553})
        self.check({RIGHT, MINUS}, axes={3: 3277})
        self.check({RIGHT}, axes={3: 3277})
        self.check({RIGHT, MINUS}, axes={3: 3277})
        self.check({MINUS})  # no delayed beak trigger
        self.check({MINUS, DOWN}, axes={1: 3277})
        self.check()

    def test_speed_bounds_and_return_to_default(self):
        self.check()
        for key, levels in ((PLUS, [6553, 9830, 13107, 16384, 19660, 22937, 26214, 29490, 32767, 32767]),
                            (MINUS, [3277, 3277])):
            self.check({LEFT}, axes={3: -3277})
            for value in levels:
                self.check({LEFT, key}, axes={3: -value})
                self.check({LEFT}, axes={3: -value})
            self.check()

    def test_speed_keys_do_not_replay_or_override_home(self):
        self.check()
        self.check({RIGHT, PLUS}, axes={3: 3277})  # direction must be held first
        self.check({RIGHT}, axes={3: 3277})
        self.check({RIGHT, PLUS, MINUS}, axes={3: 3277})
        self.check({RIGHT}, axes={3: 3277})
        self.check({RIGHT, PLUS}, axes={3: 6553})
        self.check({PLUS})
        self.check({B, PLUS})
        self.check()
        self.check({UP}, axes={1: -3277})
        self.check({UP, MINUS}, axes={1: -3277})
        self.check({UP, MINUS, HOME}, buttons=[314])
        self.check({UP, MINUS}, now=2)
        self.check(now=2)
        self.check({UP}, axes={1: -3277}, now=2)

    def test_changing_modifier_does_not_redirect_a_held_stick(self):
        self.check()
        self.check({UP}, axes={1: -3277})
        self.check({B, UP})
        self.check({B, UP, RIGHT}, axes={0: 3277})
        self.check({UP, RIGHT})
        self.check()
        self.check({RIGHT}, axes={3: 3277})

    def test_holding_b_minus_sits_once_without_release(self):
        self.check()
        self.check({B, MINUS})
        self.check({B, MINUS}, now=1.2)
        self.check({B, MINUS}, axes={17: 1}, now=1.31)
        self.check({B, MINUS}, now=1.6)
        self.check({B, MINUS, RIGHT}, now=2)
        self.check({B, MINUS, TWO}, now=3)
        self.check(now=4)
        self.check({B}, now=5)
        self.check({B, MINUS}, now=5.1)
        self.check({B, MINUS}, axes={17: 1}, now=5.41)

    def test_quick_b_minus_tap(self):
        for remaining in ({B}, {MINUS}, set()):
            self.mapper = Mapping()
            self.check()
            self.check({B})
            self.check({B, MINUS})
            self.check({B, MINUS}, now=1.05)
            self.check(remaining, axes={17: 1}, now=1.1)
            self.check(remaining, axes={17: 1}, now=1.2)
            self.check(remaining, now=1.3)
            self.check(now=1.4)
            self.check({UP}, axes={1: -3277}, now=1.5)

    def test_third_key_never_also_sits(self):
        for key in WIIMOTE_KEYS - {B, MINUS, HOME}:
            self.check()
            self.check({B, MINUS})
            _, axes = self.mapper.frame({B, MINUS, key}, 1)
            self.assertNotEqual(axes[17], 1)
            self.check()
        self.check({B, MINUS})
        self.check({B, MINUS, DOWN})
        self.check({B, MINUS})
        self.check()
        self.check({MINUS}, axes={2: 255})
        self.check({MINUS, B})
        self.check()

    def test_home_preempts_sit_pulse(self):
        self.check()
        self.check({B, MINUS})
        self.check(axes={17: 1}, now=1.1)
        self.check({HOME}, buttons=[314], now=1.12)
        self.check(now=1.3)

    def test_service_directions_and_l3_require_an_armed_chord(self):
        for key, axis, sign in ((UP, 17, -1), (LEFT, 16, -1), (RIGHT, 16, 1)):
            self.check()
            self.check({B})
            self.check({B, MINUS})
            self.check({B, MINUS, key}, axes={axis: sign})
            self.check({B, MINUS, key}, axes={axis: sign}, now=5)
            self.check({B, key})
            self.check({key})
        self.check()
        self.check({B, MINUS})
        self.check({B, MINUS, ONE}, buttons=[317])
        self.check({B, MINUS})
        self.check({B, MINUS, RIGHT})  # only one command before neutral

    def test_ambiguous_chords_cannot_restart_servos_or_power_off(self):
        for key in (RIGHT, TWO):
            self.check()
            self.check({B, MINUS, key})  # all at once
            self.check({B, MINUS})
            self.check({B, MINUS, key})
            self.check()
            self.check({MINUS}, axes={2: 255})
            self.check({MINUS, B})
            self.check({MINUS, B, key})
            self.check()
            self.check({B, MINUS})
            self.check({B, MINUS, key, UP})
            self.check({B, MINUS, key})

    def test_only_deliberate_power_chord_holds_select(self):
        self.check()
        self.check({B, MINUS})
        self.check({B, MINUS, TWO}, buttons=[314])
        self.check({B, MINUS, TWO}, buttons=[314], now=4)
        self.check({MINUS, TWO}, now=5)
        self.check({TWO}, now=6)

    def test_home_preempts_every_layer_and_never_holds_select(self):
        for held in ({UP, A, ONE}, {B, PLUS}, {B, MINUS, DOWN}):
            self.mapper = Mapping()
            self.check()
            if MINUS in held:
                self.check({B, MINUS})
            self.mapper.frame(held, 1)
            self.check(held | {HOME}, buttons=[314], now=2)
            self.check(held | {HOME}, now=2.16)
            self.check(held | {HOME}, now=5)
            self.check(held, now=6)
            self.check(now=7)
            self.check({UP}, axes={1: -3277}, now=8)

    def test_home_releases_power_chord_immediately(self):
        self.check()
        self.check({B, MINUS})
        self.check({B, MINUS, TWO}, buttons=[314])
        self.check({B, MINUS, TWO, HOME}, now=2.95)
        self.check({B, MINUS, TWO}, now=3.1)

    def test_home_tap_completes_pulse_before_rearming(self):
        self.check()
        self.check({HOME}, buttons=[314])
        self.check(now=1.04, buttons=[314])
        self.check({HOME}, now=1.12, buttons=[314])
        self.check({A}, now=1.2)
        self.check(now=2)
        self.check({A}, buttons=[304], now=3)

    def test_home_at_pulse_boundary_always_sends_a_release(self):
        for overlap in (.10, .15, .16):
            with self.subTest(overlap=overlap):
                self.mapper = Mapping()
                self.check(now=0)
                self.check({HOME, UP}, buttons=[314], now=0)
                self.check({UP}, buttons=[314], now=.05)
                self.mapper.frame({HOME, UP}, overlap)
                self.check({HOME, UP}, now=.17)
                self.check({UP}, now=.18)
                self.check(now=.19)
                self.check({HOME}, buttons=[314], now=.20)

    def test_late_third_button_cancels_until_neutral_even_if_poll_woke_late(self):
        for key in (RIGHT, TWO, ONE, LEFT, UP):
            with self.subTest(key=key):
                self.mapper = Mapping()
                self.check()
                self.check({B, MINUS})
                self.check({B, MINUS, key}, now=1.31)
                self.check({B, MINUS}, now=1.32)
                self.check({B, PLUS}, now=1.4)
                self.check(now=2)
                self.check({B, PLUS}, buttons=[315], now=2.1)

    def test_uhid_report_keeps_home_distinct_from_minus(self):
        self.assertEqual(NAME, 'Microduck Wii Remote v2')
        self.check()
        def packet(keys):
            return struct.unpack('=IHH4h3B', report(self.mapper.frame(keys, 1)))
        self.assertEqual(packet({MINUS}), (12, 13, 0, 0, 0, 0, 0, 255, 0, 0))
        self.assertEqual(packet({MINUS, HOME}), (12, 13, 1 << 10, 0, 0, 0, 0, 0, 0, 0))


if __name__ == '__main__':
    unittest.main()
