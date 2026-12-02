import contextlib
import io
import json
import os
import tempfile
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

    def run_main(self, *args):
        err = io.StringIO()
        out = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = cp.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_missing_file_gives_short_error(self):
        code, out, err = self.run_main("/nonexistent/nope.csv")
        self.assertEqual(code, 2)
        self.assertIn("cannot read /nonexistent/nope.csv", err)
        self.assertNotIn("Traceback", err)

    def test_invalid_utf8_gives_short_error(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.csv")
            with open(path, "wb") as f:
                f.write(b"a,b\n1,\xff\n")
            code, out, err = self.run_main(path)
        self.assertEqual(code, 2)
        self.assertIn("not valid UTF-8", err)

    def test_utc_suffix_z_is_a_datetime(self):
        s, _, _ = self.run_profile("t\n2026-01-02T03:04:05Z\n2026-01-02T03:04:05+02:00\n2026-01-02T03:04Z\n")
        self.assertEqual(s[0]["type"], "datetime")

    def test_date_and_datetime_mix_is_datetime(self):
        s, _, _ = self.run_profile("t\n2026-01-02\n2026-01-03 08:30\n")
        self.assertEqual(s[0]["type"], "datetime")
        self.assertEqual(s[0]["min"], "2026-01-02")

    def test_markdown_output(self):
        s, t, r = self.run_profile('a,b\n1,x|y\n2,z\n')
        out = cp.render_markdown(s, t, r, "x.csv")
        lines = out.splitlines()
        self.assertEqual(lines[0], "**x.csv**: 2 rows, 2 columns")
        self.assertEqual(lines[2], "| column | type | nulls | unique | min | max | mean |")
        self.assertEqual(lines[3], "| --- | --- | --- | --- | --- | --- | --- |")
        self.assertIn("x\\|y", lines[5])

    def test_json_and_markdown_are_exclusive(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                cp.main(["--json", "--markdown", "x.csv"])

    def test_top_values(self):
        s, t, r = self.run_profile(SAMPLE, top=2)
        by = {c["column"]: c for c in s}
        self.assertEqual(by["note"]["top"], [["hello", 2], ["world", 1]])
        out = cp.render(s, t, r, "x.csv")
        self.assertIn("most common in note: hello (2), world (1)", out)

    def test_top_is_absent_by_default(self):
        s, _, _ = self.run_profile(SAMPLE)
        self.assertNotIn("top", s[0])

    def test_top_must_be_positive(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                cp.main(["--top", "0", "x.csv"])

    def test_max_unique_caps_the_distinct_count(self):
        text = "id\n" + "\n".join(str(i) for i in range(50)) + "\n"
        s, t, r = self.run_profile(text, max_unique=10)
        self.assertEqual(s[0]["unique"], 10)
        self.assertTrue(s[0]["unique_capped"])
        self.assertEqual(s[0]["type"], "int")
        self.assertIn("10+", cp.render(s, t, r, "x.csv"))

    def test_max_unique_not_reached_changes_nothing(self):
        s, _, _ = self.run_profile(SAMPLE, max_unique=100)
        self.assertEqual(s[0]["unique"], 4)
        self.assertNotIn("unique_capped", s[0])

    def test_thousands_separators_are_opt_in(self):
        text = 'amount\n"1,234"\n"12,345.50"\n7\n'
        s, _, _ = self.run_profile(text)
        self.assertEqual(s[0]["type"], "mixed")
        s, _, _ = self.run_profile(text, thousands=True)
        self.assertEqual(s[0]["type"], "float")
        self.assertEqual((s[0]["min"], s[0]["max"]), (7.0, 12345.5))

    def test_thousands_rejects_malformed_groups(self):
        s, _, _ = self.run_profile('a\n"1,23"\n"12,3456"\n', thousands=True)
        self.assertEqual(s[0]["type"], "str")

    def test_limit_stops_early(self):
        text = "n\n" + "\n".join(str(i) for i in range(1, 1001)) + "\n"
        s, total, _ = self.run_profile(text, limit=10)
        self.assertEqual(total, 10)
        self.assertEqual((s[0]["min"], s[0]["max"]), (1, 10))

    def test_limit_is_named_in_the_output(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.csv")
            with open(path, "w") as f:
                f.write(SAMPLE)
            code, out, err = self.run_main(path, "--limit", "2")
            self.assertIn("(--limit 2): 2 rows", out)
            code, out, err = self.run_main(path, "--limit", "2", "--json")
        self.assertEqual(json.loads(out)["limit"], 2)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.csv")
            with open(path, "w") as f:
                f.write(SAMPLE)
            code, out, err = self.run_main(path, "--json")
        data = json.loads(out)
        self.assertEqual(data["rows"], 4)
        self.assertEqual(data["columns"][0]["mean"], 2.5)

    def test_padding_does_not_create_new_distinct_values(self):
        s, _, _ = self.run_profile("a,b\n1,x\n2, x\n3,x  \n4,   \n")
        self.assertEqual(s[1]["unique"], 1)
        self.assertEqual(s[1]["nulls"], 1)

    def test_header_only_file_reports_empty_columns(self):
        s, total, ragged = self.run_profile("a,b\n")
        out = cp.render(s, total, ragged, "x.csv")
        self.assertIn("x.csv: 0 rows, 2 columns", out)
        self.assertEqual([c["type"] for c in s], ["empty", "empty"])

    def test_empty_input_prints_one_line(self):
        s, total, ragged = self.run_profile("")
        self.assertEqual(cp.render(s, total, ragged, "x.csv"), "x.csv: 0 rows, 0 columns")

    def test_column_selection_keeps_file_order(self):
        s, total, _ = self.run_profile(SAMPLE, only=["note", "id"])
        self.assertEqual([c["column"] for c in s], ["id", "note"])
        self.assertEqual(total, 4)

    def test_unknown_column_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.csv")
            with open(path, "w") as f:
                f.write(SAMPLE)
            code, out, err = self.run_main(path, "-c", "nope")
        self.assertEqual(code, 2)
        self.assertIn("no such column: nope", err)

    def test_large_file_tracks_stats_without_storing_values(self):
        rows = "\n".join(str((i * 7919) % 100003 - 50000) for i in range(100000))
        s, total, _ = self.run_profile("n\n" + rows + "\n")
        self.assertEqual(total, 100000)
        self.assertEqual((s[0]["min"], s[0]["max"]), (-50000, 50002))
        col = cp.Column("n")
        col.add("5", cp.DEFAULT_NULLS)
        self.assertFalse(hasattr(col, "nums"))

    def test_render(self):
        s, t, r = self.run_profile(SAMPLE)
        out = cp.render(s, t, r, "x.csv")
        self.assertIn("x.csv: 4 rows, 5 columns", out)
        self.assertIn("1 (25%)", out)


if __name__ == "__main__":
    unittest.main()
