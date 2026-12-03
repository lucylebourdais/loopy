from pathlib import Path

import pytest

from interpreter import run_pattern
from loopy_parser import parse_pattern, parse_file
from validator import validate, format_report, ERROR, WARNING, NOTE

ROOT = Path(__file__).parent
REFERENCE_FILES = sorted((ROOT / "reference_patterns").glob("*.loopy"))

# 4 in = 10 sts, 12 rows  ->  2.5 sts/in and 3 rows/in
GAUGE = "gauge: 4 in = 10 sts, 12 rows\n"


def check(src):
    """Loopy source text -> ValidationReport (the whole pipeline)."""
    return validate(run_pattern(parse_pattern(src)))


# ---------------------------------------------------------------- clean patterns

def test_clean_pattern_has_no_issues():
    report = check(GAUGE + "cast_on 40 sts\nrow: k to end.\nbind_off\n")
    assert report.issues == []
    assert report.ok


def test_rib_that_divides_evenly_is_fine():
    # 40 sts, (k2, p2) is 4 wide: 40 / 4 = 10 repeats, 0 left over
    report = check(GAUGE + "cast_on 40 sts\nrow: (k2, p2) to end.\nbind_off\n")
    assert report.issues == []


def test_edge_stitches_with_to_last_are_fine():
    # k1 leaves 41; (k1, p1) to last 1 takes (41 - 1) // 2 = 20 repeats = 40; k1 -> 0 left
    report = check(GAUGE + "cast_on 42 sts\nrow: k1, (k1, p1) to last 1, k1.\nbind_off\n")
    assert report.issues == []


# ---------------------------------------------------------------- unworked stitches

def test_leftover_stitch_is_an_error():
    # 41 sts, (k2, p2) is 4 wide: 41 // 4 = 10 repeats = 40 worked, 1 left over
    report = check(GAUGE + "cast_on 41 sts\nrow: (k2, p2) to end.\nbind_off\n")
    assert not report.ok
    assert len(report.errors) == 1
    issue = report.errors[0]
    assert issue.severity == ERROR
    assert issue.rows == (1, 1)
    assert issue.message.startswith("Row 1 leaves 1 stitch unworked")
    assert "(41 on the needle, 40 worked)" in issue.message
    assert "4 stitches wide" in issue.message


def test_several_leftover_stitches_are_plural():
    # 43 sts, (k2, p2) is 4 wide: 43 // 4 = 10 repeats = 40 worked, 3 left over
    report = check(GAUGE + "cast_on 43 sts\nrow: (k2, p2) to end.\nbind_off\n")
    assert "leaves 3 stitches unworked" in report.errors[0].message


def test_fixed_count_row_that_is_too_short():
    # k10 on 40 sts: 10 worked, 30 left over; no repeat, so no width hint
    report = check(GAUGE + "cast_on 40 sts\nrow: k10.\nbind_off\n")
    message = report.errors[0].message
    assert "leaves 30 stitches unworked" in message
    assert "wide" not in message


# ---------------------------------------------------------------- too many stitches

def test_row_asking_for_too_many_stitches_is_an_error():
    # k50 on 40 sts: 10 more than exist
    report = check(GAUGE + "cast_on 40 sts\nrow: k50.\nbind_off\n")
    assert not report.ok
    message = report.errors[0].message
    assert message.startswith("Row 1 asks for 10 stitches more than are on the needle")
    assert "(40 on the needle, 50 worked)" in message


def test_odd_edge_count_catches_the_leftover():
    # k1 leaves 40; (k1, p1) to last 1 takes (40 - 1) // 2 = 19 repeats = 38; k1 -> 1 left
    report = check(GAUGE + "cast_on 41 sts\nrow: k1, (k1, p1) to last 1, k1.\nbind_off\n")
    assert report.errors[0].message.startswith("Row 1 leaves 1 stitch unworked")


def test_one_extra_stitch_is_singular():
    report = check(GAUGE + "cast_on 40 sts\nrow: k41.\nbind_off\n")
    assert "asks for 1 stitch more than" in report.errors[0].message


# ---------------------------------------------------------------- merging

def test_same_problem_in_a_loop_is_reported_once():
    # for 4 times: 4 rows, each leaves 1 over. One merged issue, not four.
    src = GAUGE + "cast_on 41 sts\nfor 4 times:\n  row: (k2, p2) to end.\nend\nbind_off\n"
    report = check(src)
    assert len(report.errors) == 1
    assert report.errors[0].rows == (1, 4)
    assert report.errors[0].message.startswith("Rows 1-4 each leave 1 stitch unworked")


def test_different_problems_are_not_merged():
    # row 1 leaves 1 over, row 2 leaves 30 over
    src = GAUGE + "cast_on 41 sts\nrow: (k2, p2) to end.\nrow: k10.\nbind_off\n"
    report = check(src)
    assert [i.rows for i in report.errors] == [(1, 1), (2, 2)]


def test_good_row_between_bad_rows_splits_the_run():
    src = (GAUGE + "cast_on 41 sts\nrow: (k2, p2) to end.\n"
           "row: k to end.\nrow: (k2, p2) to end.\nbind_off\n")
    report = check(src)
    assert [i.rows for i in report.errors] == [(1, 1), (3, 3)]


# ---------------------------------------------------------------- structure

def test_missing_bind_off_is_a_warning_not_an_error():
    report = check(GAUGE + "cast_on 40 sts\nrow: k to end.\n")
    assert report.ok
    assert len(report.warnings) == 1
    assert "never binds off" in report.warnings[0].message


def test_pattern_with_no_rows_is_a_warning():
    report = check(GAUGE + "cast_on 40 sts\nbind_off\n")
    assert report.ok
    assert any("no rows" in w.message for w in report.warnings)


def test_rows_after_bind_off_are_a_warning():
    report = check(GAUGE + "cast_on 40 sts\nrow: k to end.\nbind_off\nrow: k to end.\n")
    assert any("after the bind off" in w.message for w in report.warnings)


# ---------------------------------------------------------------- notes

def test_adjusted_loop_becomes_a_note():
    # 7 in x 3 rows/in = 21 rows, 1-row body -> 21 repeats, exact. No note.
    exact = check(GAUGE + "cast_on 40 sts\nfor 7 in:\n  row: k to end.\nend\nbind_off\n")
    assert exact.notes == []
    # 7.5 in x 3 = 22.5 rows -> half up = 23 repeats, so an adjustment note
    adjusted = check(GAUGE + "cast_on 40 sts\nfor 7.5 in:\n  row: k to end.\nend\nbind_off\n")
    assert len(adjusted.notes) == 1
    assert adjusted.notes[0].severity == NOTE
    assert adjusted.notes[0].message.startswith("Adjusted")
    assert adjusted.ok


def test_adjusted_cast_on_width_becomes_a_note():
    # 4.1 in x 2.5 sts/in = 10.25 -> 10 sts
    report = check(GAUGE + "cast_on 4.1 in\nrow: k to end.\nbind_off\n")
    assert len(report.notes) == 1
    assert "cast_on" in report.notes[0].message


# ---------------------------------------------------------------- report text

def test_clean_report_text():
    report = check(GAUGE + "cast_on 40 sts\nrow: k to end.\nbind_off\n")
    assert format_report(report) == "Pattern checks passed."


def test_error_report_text():
    report = check(GAUGE + "cast_on 41 sts\nrow: (k2, p2) to end.\nbind_off\n")
    text = format_report(report)
    assert text.startswith("Errors:\n  - Row 1 leaves 1 stitch unworked")
    assert text.endswith("Found 1 error: the pattern can't be knitted as written.")


def test_warnings_only_report_text():
    text = format_report(check(GAUGE + "cast_on 40 sts\nrow: k to end.\n"))
    assert text.startswith("Warnings:")
    assert text.endswith("No errors found: the pattern can be knitted as written.")


def test_report_order_is_errors_warnings_notes():
    src = GAUGE + "cast_on 41 sts\nfor 7.5 in:\n  row: (k2, p2) to end.\nend\n"
    text = format_report(check(src))
    assert text.index("Errors:") < text.index("Warnings:") < text.index("Notes:")


def test_validation_is_deterministic():
    src = GAUGE + "cast_on 41 sts\nrow: (k2, p2) to end.\nbind_off\n"
    assert format_report(check(src)) == format_report(check(src))


# ---------------------------------------------------------------- reference patterns

@pytest.mark.parametrize("path", REFERENCE_FILES, ids=lambda p: p.name)
def test_reference_patterns_have_no_errors_or_warnings(path):
    # The four reference patterns are valid, so any error or warning here
    # would be a false positive in the validator.
    report = validate(run_pattern(parse_file(path)))
    assert report.errors == []
    assert report.warnings == []


def test_reference_adjustment_notes():
    # Hand-checked in Week 4: the dishcloth fits exactly, the other three adjust.
    notes = {p.name: len(validate(run_pattern(parse_file(p))).notes)
             for p in REFERENCE_FILES}
    assert notes == {"dishcloth.loopy": 0, "handtowel.loopy": 1,
                     "scarf.loopy": 1, "waffle_stitch.loopy": 1}