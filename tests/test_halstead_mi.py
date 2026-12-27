r"""
Unit tests for scripts/halstead_mi.py on 2 tiny, hand-countable Java files.

Run with:
  .\backend\venv\Scripts\python.exe -m unittest tests/test_halstead_mi.py -v
"""

from __future__ import annotations

import math
import unittest

from scripts.halstead_mi import (
    compute_basic_cocomo_organic,
    compute_maintainability_index,
    extract_halstead_tokens,
)


TINY_ADDER_JAVA = b"""\
public class Adder {
    public int add(int a, int b) {
        int sum = a + b;
        return sum;
    }
}
"""

TINY_GREETER_JAVA = b"""\
class Greeter {
    String greet(boolean loud) {
        if (loud) {
            return "HI";
        }
        return "hi";
    }
}
"""


class TestHalsteadAndMI(unittest.TestCase):
    def test_tiny_adder_hand_counted(self) -> None:
        """
        Hand-counted operators (10 distinct, 16 total):
          public(2), class(1), {(2), int(4), ((1), ,(1), =(1), +(1), ;(2), return(1)
        Hand-counted operands (5 distinct, 8 total):
          Adder(1), add(1), a(2), b(2), sum(2)
        """
        res = extract_halstead_tokens(TINY_ADDER_JAVA)
        self.assertFalse(res["has_syntax_error"])
        self.assertEqual(res["n1"], 10)
        self.assertEqual(res["n2"], 5)
        self.assertEqual(res["N1"], 16)
        self.assertEqual(res["N2"], 8)
        self.assertEqual(res["vocabulary"], 15)
        self.assertEqual(res["length"], 24)
        self.assertAlmostEqual(res["volume"], round(24 * math.log2(15), 2))
        self.assertAlmostEqual(res["difficulty"], 8.0)

    def test_tiny_greeter_hand_counted(self) -> None:
        """
        Hand-counted operators (7 distinct, 12 total):
          class(1), {(3), ((2), boolean(1), if(1), return(2), ;(2)
        Hand-counted operands (6 distinct, 7 total):
          Greeter(1), String(1), greet(1), loud(2), "HI"(1), "hi"(1)
        """
        res = extract_halstead_tokens(TINY_GREETER_JAVA)
        self.assertFalse(res["has_syntax_error"])
        self.assertEqual(res["n1"], 7)
        self.assertEqual(res["n2"], 6)
        self.assertEqual(res["N1"], 12)
        self.assertEqual(res["N2"], 7)
        self.assertEqual(res["vocabulary"], 13)
        self.assertEqual(res["length"], 19)
        self.assertAlmostEqual(res["volume"], round(19 * math.log2(13), 2))
        self.assertAlmostEqual(res["difficulty"], round((7 / 2) * (7 / 6), 2))

    def test_maintainability_index_and_cocomo(self) -> None:
        mi = compute_maintainability_index(volume=93.76, cc=1.0, loc=6)
        self.assertGreater(mi["mi_normalized"], 65.0)
        self.assertLessEqual(mi["mi_normalized"], 100.0)

        cocomo = compute_basic_cocomo_organic(26331)
        self.assertEqual(cocomo["kloc"], 26.331)
        self.assertAlmostEqual(cocomo["effort_person_months"], round(2.4 * (26.331**1.05), 2))


if __name__ == "__main__":
    unittest.main()
