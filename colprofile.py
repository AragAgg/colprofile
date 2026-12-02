#!/usr/bin/env python3
"""colprofile: print a per-column profile (type, nulls, unique, min, max, mean) of a CSV file."""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date, datetime

__version__ = "0.1.12"
DEFAULT_NULLS = {"", "na", "n/a", "null", "none", "nan"}
INT_RE = re.compile(r"[+-]?\d+$")
THOUSANDS_RE = re.compile(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")
FLOAT_RE = re.compile(r"[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")


def positive_int(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


def classify(value, thousands=False):
    """Return int, float, bool, date, datetime or str for a non-null cell."""
    v = value.strip()
    if INT_RE.match(v):
        return "int"
    if FLOAT_RE.match(v):
        return "float"
    if thousands and THOUSANDS_RE.match(v):
        return "float" if "." in v else "int"
    if v.lower() in ("true", "false", "yes", "no"):
        return "bool"
    try:
        if re.match(r"\d{4}-\d{2}-\d{2}$", v):
            date.fromisoformat(v)
            return "date"
        if re.match(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", v):
            datetime.fromisoformat(v[:-1] + "+00:00" if v[-1] in "Zz" else v)
            return "datetime"
    except ValueError:
        pass
    return "str"


class Column:
    def __init__(self, name, max_unique=None, thousands=False):
        self.thousands = thousands
        self.name = name
        self.max_unique = max_unique
        self.capped = False
        self.rows = 0
        self.nulls = 0
        self.types = Counter()
        self.values = Counter()
        self.num_min = self.num_max = None
        self.num_sum = 0.0
        self.num_count = 0
        self.text_min = self.text_max = None

    def add(self, cell, null_values):
        self.rows += 1
        if cell.strip().lower() in null_values:
            self.nulls += 1
            return
        kind = classify(cell, self.thousands)
        self.types[kind] += 1
        if cell.strip() in self.values or self.max_unique is None or len(self.values) < self.max_unique:
            self.values[cell.strip()] += 1
        else:
            self.capped = True
        if kind in ("int", "float"):
            x = float(cell.replace(",", ""))
            self.num_sum += x
            self.num_count += 1
            self.num_min = x if self.num_min is None or x < self.num_min else self.num_min
            self.num_max = x if self.num_max is None or x > self.num_max else self.num_max
        v = cell.strip()
        self.text_min = v if self.text_min is None or v < self.text_min else self.text_min
        self.text_max = v if self.text_max is None or v > self.text_max else self.text_max

    def type_name(self):
        kinds = set(self.types)
        if not kinds:
            return "empty"
        if len(kinds) == 1:
            return kinds.pop()
        if kinds == {"int", "float"}:
            return "float"
        if kinds == {"date", "datetime"}:
            return "datetime"
        return "mixed"

    def summary(self, top=0):
        t = self.type_name()
        numeric = t in ("int", "float")
        fmt = (lambda x: int(x) if t == "int" else round(x, 6)) if numeric else None
        out = {
            "column": self.name, "type": t, "rows": self.rows, "nulls": self.nulls,
            "unique": len(self.values),
            "min": fmt(self.num_min) if numeric else self.text_min,
            "max": fmt(self.num_max) if numeric else self.text_max,
            "mean": round(self.num_sum / self.num_count, 6) if numeric else None,
        }
        if self.capped:
            out["unique_capped"] = True
        if top:
            out["top"] = [[v, n] for v, n in self.values.most_common(top)]
        return out


def profile(handle, delimiter=",", header=True, extra_nulls=(), only=(), top=0, max_unique=None, thousands=False, limit=None):
    nulls = DEFAULT_NULLS | {n.lower() for n in extra_nulls}
    reader = csv.reader(handle, delimiter=delimiter)
    first = next(reader, None)
    if first is None:
        return [], 0, 0
    names = first if header else ["col%d" % (i + 1) for i in range(len(first))]
    missing = [n for n in only if n not in names]
    if missing:
        raise ValueError("no such column: " + ", ".join(missing))
    cols = [(i, Column(names[i], max_unique, thousands)) for i in range(len(names)) if not only or names[i] in only]
    ragged = total = 0
    rows = reader if header else [first] + list(reader)
    for row in rows:
        if not row:
            continue
        total += 1
        if len(row) != len(names):
            ragged += 1
        for i, col in cols:
            col.add(row[i] if i < len(row) else "", nulls)
        if limit is not None and total >= limit:
            break
    return [c.summary(top) for _, c in cols], total, ragged


def table_rows(summaries):
    """Header plus one list of display strings per column."""
    table = [["column", "type", "nulls", "unique", "min", "max", "mean"]]
    for s in summaries:
        pct = "%d (%.0f%%)" % (s["nulls"], 100.0 * s["nulls"] / s["rows"]) if s["rows"] else "0"
        table.append([s["column"], s["type"], pct, str(s["unique"]) + ("+" if s.get("unique_capped") else "")] +
                     ["-" if s[k] is None else str(s[k]) for k in ("min", "max", "mean")])
    return table


def top_lines(summaries):
    """One 'most common values' line per column, empty if --top was not used."""
    return ["most common in %s: %s" % (s["column"], ", ".join("%s (%d)" % (v, n) for v, n in s["top"]))
            for s in summaries if s.get("top")]


def render_markdown(summaries, total, ragged, label):
    lines = ["**%s**: %d rows, %d columns" % (label, total, len(summaries))]
    if summaries:
        table = [[c.replace("|", "\\|") for c in r] for r in table_rows(summaries)]
        lines += ["", "| " + " | ".join(table[0]) + " |", "|" + " --- |" * len(table[0])]
        lines += ["| " + " | ".join(r) + " |" for r in table[1:]]
    tops = top_lines(summaries)
    if tops:
        lines += [""] + ["- " + t for t in tops]
    if ragged:
        lines += ["", "Warning: %d row(s) had a different cell count than the header." % ragged]
    return "\n".join(lines)


def render(summaries, total, ragged, label):
    summary_line = "%s: %d rows, %d columns" % (label, total, len(summaries))
    if not summaries:
        return summary_line
    table = table_rows(summaries)
    head = table[0]
    widths = [max(len(r[i]) for r in table) for i in range(len(head))]
    lines = [summary_line]
    lines += ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in table]
    lines += top_lines(summaries)
    if ragged:
        lines.append("warning: %d row(s) had a different cell count than the header" % ragged)
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(prog="colprofile", description=__doc__)
    p.add_argument("file", nargs="?", help="CSV file (default: stdin)")
    p.add_argument("-d", "--delimiter", default=",", help="field delimiter (default ,)")
    p.add_argument("--no-header", action="store_true", help="first row is data; name columns col1, col2...")
    p.add_argument("--top", type=positive_int, default=0, metavar="N",
                   help="also list the N most common values of each column")
    p.add_argument("--max-unique", type=positive_int, default=None, metavar="N",
                   help="stop remembering new distinct values per column after N (saves memory)")
    p.add_argument("--thousands", action="store_true",
                   help="accept comma thousands separators in numbers, such as 1,234.5")
    p.add_argument("--limit", type=positive_int, default=None, metavar="N",
                   help="read only the first N data rows, for a quick look at a huge file")
    p.add_argument("-c", "--column", action="append", default=[], metavar="NAME",
                   help="profile only this column (repeatable)")
    p.add_argument("--null", action="append", default=[], help="extra string to count as null (repeatable)")
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    fmt.add_argument("--markdown", action="store_true", help="emit a Markdown table")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)
    label = a.file or "<stdin>"
    shown = label + (" (--limit %d)" % a.limit if a.limit else "")
    try:
        handle = open(a.file, newline="", encoding="utf-8-sig") if a.file else sys.stdin
        with handle:
            summaries, total, ragged = profile(handle, "\t" if a.delimiter == "\\t" else a.delimiter,
                                               not a.no_header, a.null, a.column, a.top, a.max_unique, a.thousands, a.limit)
    except OSError as e:
        print("colprofile: cannot read %s: %s" % (label, e.strerror or e), file=sys.stderr)
        return 2
    except UnicodeDecodeError as e:
        print("colprofile: %s is not valid UTF-8 (bad byte at offset %d)" % (label, e.start), file=sys.stderr)
        return 2
    except ValueError as e:
        print("colprofile: %s" % e, file=sys.stderr)
        return 2
    except csv.Error as e:
        print("colprofile: %s is not readable as CSV: %s" % (label, e), file=sys.stderr)
        return 2
    if a.json:
        doc = {"rows": total, "ragged_rows": ragged, "columns": summaries}
        if a.limit:
            doc["limit"] = a.limit
        print(json.dumps(doc, indent=2))
    elif a.markdown:
        print(render_markdown(summaries, total, ragged, shown))
    else:
        print(render(summaries, total, ragged, shown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
