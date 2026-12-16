import unittest
from wiimote_gamepad import Mapping, B, PLUS, MINUS, HOME, UP, DOWN, LEFT, RIGHT


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.mapper = Mapping()

    def neutral(self, buttons, now=1):
        keys, axes = self.mapper.frame(buttons, now)
        self.assertFalse(any(axes.values()))
        self.assertFalse(keys[315])

    def test_connection_with_held_buttons_requires_release(self):
        self.neutral({UP, PLUS})
        self.neutral({UP})
        self.mapper.frame(set(), 2)
        keys, axes = self.mapper.frame({B, UP, PLUS}, 3)
        self.assertEqual(axes[1], -8192)
        self.assertEqual(keys[315], 1)

    def test_b_only_gates_start(self):
        self.mapper.frame(set(), 0)
        keys, axes = self.mapper.frame({UP, PLUS}, 1)
        self.assertEqual(keys[315], 0)
        self.assertEqual(axes[1], -8192)
        self.mapper.frame(set(), 2)
        keys, axes = self.mapper.frame({B, UP, PLUS}, 3)
        self.assertEqual(keys[315], 1)
        self.assertEqual(axes[1], -8192)
        keys, axes = self.mapper.frame({UP, PLUS}, 4)
        self.assertEqual(keys[315], 0)
        self.assertEqual(axes[1], -8192)
        self.neutral(set(), 5)

    def test_pressing_b_does_not_activate_already_held_plus(self):
        self.mapper.frame(set(), 0)
        self.mapper.frame({PLUS}, 1)
        keys, _ = self.mapper.frame({PLUS, B}, 2)
        self.assertEqual(keys[315], 0)

    def test_directions_and_opposites(self):
        self.mapper.frame(set(), 0)
        for key, axis, expected in ((UP, 1, -8192), (DOWN, 1, 8192),
                                    (LEFT, 3, -8192), (RIGHT, 3, 8192)):
            self.assertEqual(self.mapper.frame({key}, 1)[1][axis], expected)
            self.neutral(set())
        self.neutral({UP, DOWN, LEFT, RIGHT}, 2)

    def test_releasing_one_direction_centers_only_that_axis(self):
        self.mapper.frame(set(), 0)
        self.assertEqual(self.mapper.frame({UP, LEFT}, 1)[1], {1: -8192, 3: -8192})
        self.assertEqual(self.mapper.frame({LEFT}, 2)[1], {1: 0, 3: -8192})
        self.neutral(set(), 3)

    def test_overlapping_stop_buttons_cannot_extend_select(self):
        for overlap in (0.10, 0.15, 0.16):
            with self.subTest(overlap=overlap):
                mapper = Mapping()
                mapper.frame(set(), 0)
                self.assertEqual(mapper.frame({MINUS, UP}, 0)[0][314], 1)
                mapper.frame({MINUS, HOME, UP}, overlap)
                buttons, axes = mapper.frame({MINUS, HOME, UP}, 0.17)
                self.assertEqual(buttons[314], 0)
                self.assertFalse(any(axes.values()))
                self.assertFalse(any(mapper.frame({UP}, 0.18)[1].values()))
                mapper.frame(set(), 0.19)
                self.assertEqual(mapper.frame({HOME}, 0.20)[0][314], 1)

    def test_emergency_stop_is_short_even_when_held(self):
        for stop in (MINUS, HOME):
            self.mapper = Mapping()
            self.mapper.frame(set(), 0)
            self.mapper.frame({UP}, 1)
            keys, axes = self.mapper.frame({UP, stop}, 2)
            self.assertEqual(keys[314], 1)
            self.assertFalse(any(axes.values()))
            keys, axes = self.mapper.frame({UP, stop}, 5)
            self.assertEqual(keys[314], 0)
            self.assertFalse(any(axes.values()))
            self.neutral({UP}, 5.5)
            self.mapper.frame(set(), 6)
            self.assertEqual(self.mapper.frame({UP}, 7)[1][1], -8192)

    def test_unused_buttons_do_not_trigger_skills(self):
        self.mapper.frame(set(), 0)
        keys, axes = self.mapper.frame({304, 257, 258}, 1)
        self.assertFalse(any(keys.values()))
        self.assertFalse(any(axes.values()))


if __name__ == '__main__':
    unittest.main()
