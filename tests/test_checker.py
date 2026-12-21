import json
import subprocess
import sys

import pytest

from csv_quality_checker import CsvReadError, check_csv


@pytest.fixture
def make(tmp_path):
    def write(content):
        path = tmp_path / "data.csv"
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    return write


def test_clean_file(make):
    report = check_csv(make("a,b\n1,x\n2,y\n"))
    assert report["ok"] and report["rows"] == 2 and report["column_count"] == 2


def test_missing_and_empty_columns(make):
    report = check_csv(make("a,b,c\n1,,\n NA ,x,\n"))
    assert [c["missing"] for c in report["columns"]] == [1, 1, 2]
    assert report["columns"][0]["missing_percent"] == 50.0
    assert report["empty_columns"] == ["c"]


def test_custom_missing_token(make):
    report = check_csv(make("a\n-\n1\n"), missing=["-"])
    assert report["columns"][0]["missing"] == 1
    assert report["columns"][0]["type"] == "number"


def test_duplicate_rows_point_to_first(make):
    report = check_csv(make("a,b\n1,2\n3,4\n1,2\n1,2\n"))
    assert report["duplicate_rows"] == [
        {"line": 4, "first_line": 2},
        {"line": 5, "first_line": 2},
    ]


def test_line_numbers_with_multiline_field_and_blank_line(make):
    report = check_csv(make('a,b\n"x\ny",1\n\n1,2,3\n'))
    assert report["rows"] == 2
    assert report["inconsistent_rows"] == [{"line": 5, "expected": 2, "found": 3}]


def test_short_row_counts_as_missing(make):
    report = check_csv(make("a,b\n1\n"))
    assert report["columns"][1]["missing"] == 1
    assert report["summary"]["inconsistent_rows"] == 1


def test_numeric_statistics(make):
    column = check_csv(make("n\n2\n4\n4\n4\n5\n5\n7\n9\n"))["columns"][0]
    assert (column["min"], column["max"], column["mean"], column["std"]) == (2, 9, 5, 2)
    assert column["unique"] == 5


@pytest.mark.parametrize("value", ["inf", "1_000", "12a"])
def test_non_numbers_stay_text(make, value):
    assert check_csv(make(f"n\n1\n{value}\n"))["columns"][0]["type"] == "text"


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_delimiter_detection(make, delimiter):
    report = check_csv(make(f"a{delimiter}b\n1{delimiter}2\n"))
    assert report["delimiter"] == delimiter and report["column_count"] == 2


def test_quoted_delimiter_does_not_mislead_detection(make):
    assert check_csv(make('"x,y,z";b\n1;2\n'))["delimiter"] == ";"


def test_explicit_delimiter(make):
    assert check_csv(make("a:b\n1:2\n"), delimiter=":")["column_count"] == 2
    with pytest.raises(ValueError):
        check_csv(make("a\n"), delimiter="::")


def test_encoding_errors_are_located(make):
    report = check_csv(make(b"name\nok\ncaf\xe9\n\xff\n"))
    assert report["encoding_errors"] == [
        {"line": 3, "byte_offset": 11, "bytes": "e9"},
        {"line": 4, "byte_offset": 13, "bytes": "ff"},
    ]
    assert report["rows"] == 3


def test_other_encoding(make):
    path = make("ville\nOran\nBéjaïa\n".encode("cp1252"))
    report = check_csv(path, encoding="cp1252")
    assert report["ok"]
    with pytest.raises(ValueError):
        check_csv(path, encoding="no-such-encoding")


def test_bom_is_not_part_of_header(make):
    report = check_csv(make(b"\xef\xbb\xbfa,b\n1,2\n"))
    assert report["columns"][0]["name"] == "a"


def test_duplicate_column_names(make):
    assert check_csv(make("a,a\n1,2\n"))["duplicate_column_names"] == ["a"]


def test_empty_and_header_only_files(make):
    empty = check_csv(make(""))
    assert empty["rows"] == empty["column_count"] == 0
    header = check_csv(make("a,b\n"))
    assert header["rows"] == 0 and header["columns"][0]["missing_percent"] == 0.0


def test_field_too_large(make):
    with pytest.raises(CsvReadError):
        check_csv(make("a\n" + "x" * 200_000 + "\n"))


def run(*args):
    return subprocess.run(
        [sys.executable, "-m", "csv_quality_checker", *map(str, args)],
        capture_output=True,
    )


def test_cli_exit_codes(make, tmp_path):
    assert run(make("a\n1\n")).returncode == 0
    assert run(make("a,b\n1,\n")).returncode == 1
    assert run(tmp_path / "missing.csv").returncode == 2


def test_cli_json(make, tmp_path):
    path = make("اسم\tville\nسمير\tBéjaïa\n")
    result = run(path, "-d", r"\t", "--json", "-")
    assert json.loads(result.stdout.decode())["columns"][0]["name"] == "اسم"
    target = tmp_path / "report.json"
    assert run(path, "--json", target).returncode == 0
    assert json.loads(target.read_text(encoding="utf-8"))["ok"] is True
