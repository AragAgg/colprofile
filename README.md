Colprofile reads a comma-separated file the way a tired analyst squints at it on a Friday afternoon and reports what each column seems to hold.

It is a single Python file with no dependencies. You point it at a CSV, and it prints one row per column showing the inferred type, how many cells were empty, how many distinct values appeared, and the smallest and largest value it saw. For numeric columns it also shows the mean. The goal is to answer the first questions you have about an unfamiliar export before you write any loading code: is this column really a number, does it contain blanks, are the dates all in one format, and is that "status" field a free-text mess or a small set of labels.

## Install

Colprofile needs Python 3.8 or newer and nothing else. Copy the file into a directory on your path, or run it in place:

```
cp colprofile.py ~/bin/
chmod +x colprofile.py
python3 colprofile.py --version
```

There is nothing to compile and no package to install. The tests use only `unittest`, so `python3 test_colprofile.py` runs them from a plain checkout.

## Usage

Given a small file called `orders.csv`:

```
id,price,signup,active,city
1,9.50,2026-01-02,yes,Oslo
2,12,2026-02-03,no,
3,NA,2026-03-04,yes,Bergen
4,7.25,2026-03-09,no,Oslo
```

running `python3 colprofile.py orders.csv` prints:

```
orders.csv: 4 rows, 5 columns
column  type   nulls    unique  min         max         mean
id      int    0 (0%)   4       1           4           2.5
price   float  1 (25%)  3       7.25        12.0        9.583333
signup  date   0 (0%)   4       2026-01-02  2026-03-09  -
active  bool   0 (0%)   2       no          yes         -
city    str    1 (25%)  2       Bergen      Oslo        -
```

Notice that the `price` column mixes `9.50`, `12` and `NA`. The integer and float cells combine into a float column, and `NA` is counted as a null rather than as text. Colprofile can also read from a pipe, which is handy for compressed files:

```
gunzip -c big.csv.gz | python3 colprofile.py --delimiter ';'
```

For scripts, ask for JSON:

```
python3 colprofile.py orders.csv --json
```

which prints an object with `rows`, `ragged_rows` and a `columns` list. Each column entry has `column`, `type`, `rows`, `nulls`, `unique`, `min`, `max` and `mean`.

## Options

| Option | Meaning |
| --- | --- |
| `file` | Path to the CSV. Omit it to read standard input. |
| `-d`, `--delimiter` | Field separator. The default is a comma. Use `\t` for tab-separated data. |
| `--no-header` | Treat the first row as data and name the columns `col1`, `col2` and so on. |
| `-c`, `--column NAME` | Profile only the named column. May be repeated. Columns appear in file order, and an unknown name is an error. |
| `--null TEXT` | Count this string as a null. May be repeated. Matching ignores case. |
| `--json` | Print JSON instead of a table. |
| `--markdown` | Print a Markdown table instead of the aligned text table, ready to paste into an issue or a README. Cannot be combined with `--json`. |
| `--top N` | Also list the N most common values of each column, with their counts. In JSON output each column gains a `top` list of `[value, count]` pairs. |
| `--max-unique N` | Stop remembering new distinct values in a column once N are held. The unique count is then shown as `N+` (and `unique_capped` is true in JSON). Types, nulls, minimum, maximum and mean are unaffected. |
| `--thousands` | Accept comma thousands separators in numbers, so a quoted `"1,234.50"` counts as a float. Groups must be exactly three digits. |
| `--limit N` | Read only the first N data rows and stop, for a quick look at a very large file. The title line names the limit, and JSON output gains a `limit` field. |
| `--version` | Print the version and exit. |

## How types are decided

Every non-null cell is classified on its own as one of `int`, `float`, `bool`, `date`, `datetime` or `str`. A column takes the single type shared by all its non-null cells. A mix of integers and floats becomes `float`, and a mix of plain dates and datetimes becomes `datetime`. Any other mix is reported as `mixed`, which is usually the sign of a column that needs cleaning. A column with no non-null cells is reported as `empty`.

The cells that count as null by default are the empty string, `NA`, `N/A`, `null`, `none` and `nan`, compared without regard to case. Whitespace around a cell is ignored, both for null detection and when counting distinct values, so `x` and ` x ` are one value. Booleans are `true`, `false`, `yes` and `no`. Dates must be ISO 8601 calendar dates such as `2026-03-09`, and datetimes must start with a date followed by `T` or a space and an hour and minute. A trailing `Z` or a numeric UTC offset such as `+02:00` is accepted.

For text, date and boolean columns the minimum and maximum are plain string comparisons. That is correct for ISO dates and is a reasonable alphabetical bound for labels. For numeric columns the values are compared as numbers.

## Ragged rows

Real exports often contain rows with too few or too many cells. Colprofile pads short rows with empty cells, which count as nulls, and ignores extra cells. If any row had a different length from the header, a warning line is added to the table and the JSON output reports the count in `ragged_rows`. Completely blank lines are skipped.

## Markdown output

`--markdown` prints the same table as a Markdown pipe table, with a bold title line above it and any ragged-row warning below it. Pipe characters inside values are escaped, so a value such as `x|y` does not break the table.

## Errors

If the file does not exist, cannot be opened or is not valid UTF-8, colprofile prints a one-line message to standard error and exits with status 2 instead of showing a Python traceback.

## Empty files

A file that holds only a header row is reported as zero rows with every column typed `empty`. A completely empty file prints a single line saying it has no rows and no columns, with no table.

## Limitations

- The whole file is read once and numeric statistics are kept as running values, but the set of distinct values for each column is held in memory. A column with hundreds of millions of unique strings will be expensive; `--max-unique` puts a ceiling on that memory, at the price of an approximate unique count and approximate `--top` counts.
- Only ISO dates are recognised. A column of `03/09/2026` is reported as text.
- Numbers with currency symbols or percent signs are reported as text, and so are numbers with thousands separators unless you pass `--thousands`. Cleaning those is outside the scope of a quick look.
- Encoding is assumed to be UTF-8. A leading byte order mark is removed.
- The mean is computed over floats, so very large integers lose precision in that one figure. Minimum and maximum of integer columns are printed as integers.
- `--limit` takes the first N rows rather than a random sample, and there is no histogram and no correlation. It is meant to be a first glance, not a statistics package.

## Testing

```
python3 test_colprofile.py
```

The tests cover type inference, null handling, custom delimiters, headerless files, ragged rows and the table renderer.

## License

MIT. See the `LICENSE` file for the full text. Copyright belongs to the authors.
