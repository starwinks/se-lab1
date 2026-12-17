"""Unit checks for conversion from a form value to integer cents."""

import unittest
from decimal import localcontext

from qixing.domain import BusinessError, cents


class AmountTest(unittest.TestCase):
    def test_valid_amounts(self):
        cases = {
            "0": 0,
            "-0": 0,
            "0.01": 1,
            "1": 100,
            "1.2": 120,
            "1.2300": 123,
            " 23.45 ": 2345,
            "1E-2": 1,
            "999999.99": 99_999_999,
            "1000000": 100_000_000,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(cents(text), expected)

    def test_invalid_amounts(self):
        for text in (
            "",
            "房价",
            "-0.01",
            ".001",
            "1.23000000000000000000000000001",
            "1e-1000050",
            "1000000.01",
            "NaN",
            "sNaN",
            "Infinity",
            "-Infinity",
        ):
            with self.subTest(text=text):
                with self.assertRaises(BusinessError) as error:
                    cents(text)
                self.assertEqual(error.exception.status, 400)

    def test_amount_precision_is_independent_of_the_callers_context(self):
        with localcontext() as context:
            context.prec = 2
            self.assertEqual(cents("123.45"), 12_345)
            with self.assertRaises(BusinessError):
                cents("1.0001")
