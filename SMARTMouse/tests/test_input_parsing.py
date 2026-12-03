from __future__ import annotations

import unittest

from smartmouse.input_parsing import parse_repeat_count_input


class InputParsingTests(unittest.TestCase):
    def test_blank_repeat_count_means_infinite(self) -> None:
        self.assertEqual(parse_repeat_count_input("", 5), 0)

    def test_numeric_repeat_count_is_used(self) -> None:
        self.assertEqual(parse_repeat_count_input("10", 1), 10)

    def test_invalid_repeat_count_falls_back(self) -> None:
        self.assertEqual(parse_repeat_count_input("abc", 3), 3)


if __name__ == "__main__":
    unittest.main()
