import unittest
from wiimote_gamepad import Mapping, B, PLUS, MINUS, HOME, UP, DOWN, LEFT, RIGHT


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.mapper = Mapping()

    def neutral(self, buttons):
        keys, axes = self.mapper.frame(buttons, 1)
        self.assertFalse(any(axes.values()))
        self.assertFalse(keys[315])

    def test_connection_with_held_buttons_requires_release(self):
        self.neutral({B, UP, PLUS})
        self.neutral({B, UP})
        self.mapper.frame(set(), 2)
        keys, axes = self.mapper.frame({B, UP, PLUS}, 3)
        self.assertEqual(axes[1], -8192)
        self.assertEqual(keys[315], 1)

    def test_b_is_required_for_motion_and_start(self):
        self.mapper.frame(set(), 0)
        self.neutral({UP, PLUS})
        self.mapper.frame(set(), 2)
        self.mapper.frame({B, UP, PLUS}, 3)
        keys, axes = self.mapper.frame({UP, PLUS}, 4)
        self.assertEqual(keys[315], 0)
        self.assertFalse(any(axes.values()))

    def test_pressing_b_does_not_activate_already_held_plus(self):
        self.mapper.frame(set(), 0)
        self.mapper.frame({PLUS}, 1)
        keys, _ = self.mapper.frame({PLUS, B}, 2)
        self.assertEqual(keys[315], 0)

    def test_directions_and_opposites(self):
        self.mapper.frame(set(), 0)
        for key, axis, expected in ((UP, 1, -8192), (DOWN, 1, 8192),
                                    (LEFT, 3, -8192), (RIGHT, 3, 8192)):
            self.assertEqual(self.mapper.frame({B, key}, 1)[1][axis], expected)
        self.assertFalse(any(self.mapper.frame({B, UP, DOWN, LEFT, RIGHT}, 2)[1].values()))

    def test_emergency_stop_is_short_even_when_held(self):
        for stop in (MINUS, HOME):
            self.mapper = Mapping()
            self.mapper.frame(set(), 0)
            self.mapper.frame({B, UP}, 1)
            keys, axes = self.mapper.frame({B, UP, stop}, 2)
            self.assertEqual(keys[314], 1)
            self.assertFalse(any(axes.values()))
            keys, axes = self.mapper.frame({B, UP, stop}, 5)
            self.assertEqual(keys[314], 0)
            self.assertFalse(any(axes.values()))
            self.neutral({B, UP})
            self.mapper.frame(set(), 6)
            self.assertEqual(self.mapper.frame({B, UP}, 7)[1][1], -8192)

    def test_unused_buttons_do_not_trigger_skills(self):
        self.mapper.frame(set(), 0)
        keys, axes = self.mapper.frame({304, 257, 258}, 1)
        self.assertFalse(any(keys.values()))
        self.assertFalse(any(axes.values()))


if __name__ == '__main__':
    unittest.main()
