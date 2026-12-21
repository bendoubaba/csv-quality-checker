# csv-quality-checker

Small, dependency-free tool that inspects a CSV file and reports missing values,
duplicate rows, empty columns and encoding errors, with the line of each problem.

## Features

- Missing values per column, with configurable tokens
- Duplicate rows, linked to their first occurrence
- Empty columns, repeated column names and rows with a wrong number of fields
- Encoding errors with line, byte offset and the offending bytes
- Column statistics: type, unique values, min, max, mean, standard deviation, text lengths
- Delimiter detection (comma, semicolon, tab, pipe) or an explicit delimiter
- JSON report and exit codes suited to CI

## Installation

Requires Python 3.9 or later. From a clone of this repository:

```bash
python -m pip install .
```

## Quick start

```bash
csv-quality-checker examples/customers.csv
```

```text
File: examples/customers.csv
Rows: 5   Columns: 5   Delimiter: ','   Encoding: utf-8

  Missing values          7
  Duplicate rows          1
  Empty columns           1
  Inconsistent rows       0
  Encoding errors         0
  Duplicate column names  0

Columns:
  1. id [number] missing=0 (0%) unique=4  min=1 max=4 mean=2.2
  2. name [text] missing=0 (0%) unique=4
  3. city [text] missing=1 (20%) unique=3
  4. age [number] missing=1 (20%) unique=3  min=27 max=45 mean=33.5
  5. notes [empty] missing=5 (100%) unique=0

Duplicate rows at line: 5
```

More options:

```bash
csv-quality-checker data.csv --json report.json          # also write JSON
csv-quality-checker data.csv --json -                    # JSON on stdout
csv-quality-checker data.tsv -d '\t' -e cp1252 --missing "-"
```

Exit status is `0` when no problem is found, `1` when there are problems and
`2` when the file could not be checked.

From Python:

```python
from csv_quality_checker import check_csv

report = check_csv("examples/customers.csv")
report["summary"]["duplicate_rows"]  # 1
report["empty_columns"]              # ["notes"]
```

By default, blank cells and `NA`, `N/A`, `NaN`, `null` and `none` (any case)
count as missing. The files in `examples/` contain synthetic data.

## Testing

```bash
python -m pip install -e ".[test]"
python -m pytest
```

## Known limitations

- The first row must be a header.
- The whole file is loaded into memory, so it is not meant for multi-gigabyte files.
- Numbers use a dot as the decimal separator; `3,14` is treated as text.
- Single-byte encodings such as `latin-1` accept any byte, so they never report encoding errors.
- The JSON report lists at most 100 items per problem; the summary holds full counts.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
