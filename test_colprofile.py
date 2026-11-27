import io
import unittest
import colprofile as cp

SAMPLE = """id,price,when,note,ok
1,9.50,2026-01-02,hello,yes
2,12,2026-02-03,,no
3,NA,2026-03-04,world,yes
4,7.25,,hello,no
"""


class Tests(unittest.TestCase):
    def run_profile(self, text, **kw):
        return cp.profile(io.StringIO(text), **kw)

    def test_types_and_stats(self):
        s, total, ragged = self.run_profile(SAMPLE)
        by = {c["column"]: c for c in s}
        self.assertEqual(total, 4)
        self.assertEqual(by["id"]["type"], "int")
        self.assertEqual((by["id"]["min"], by["id"]["max"], by["id"]["mean"]), (1, 4, 2.5))
        self.assertEqual(by["price"]["type"], "float")
        self.assertEqual(by["price"]["nulls"], 1)
        self.assertEqual(by["price"]["max"], 12.0)
        self.assertEqual(by["when"]["type"], "date")
        self.assertEqual(by["when"]["min"], "2026-01-02")
        self.assertEqual(by["note"]["unique"], 2)
        self.assertEqual(by["ok"]["type"], "bool")

    def test_mixed_and_empty(self):
        s, _, _ = self.run_profile("a,b\n1,\nx,\n")
        self.assertEqual(s[0]["type"], "mixed")
        self.assertEqual(s[1]["type"], "empty")

    def test_ragged_and_no_header(self):
        s, total, ragged = self.run_profile("1,2\n3\n", header=False)
        self.assertEqual((total, ragged), (2, 1))
        self.assertEqual(s[1]["nulls"], 1)
        self.assertEqual(s[0]["column"], "col1")

    def test_custom_null_and_delimiter(self):
        s, _, _ = self.run_profile("a;b\n1;?\n2;?\n", delimiter=";", extra_nulls=["?"])
        self.assertEqual(s[1]["nulls"], 2)

    def test_render(self):
        s, t, r = self.run_profile(SAMPLE)
        out = cp.render(s, t, r, "x.csv")
        self.assertIn("x.csv: 4 rows, 5 columns", out)
        self.assertIn("1 (25%)", out)


if __name__ == "__main__":
    unittest.main()
