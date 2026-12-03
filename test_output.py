from pathlib import Path

import pytest

from ast_nodes import Stitch, Group, RepeatMode
from interpreter import run_pattern
from loopy_parser import parse_pattern, parse_file
from output import generate_instructions, describe_items

ROOT = Path(__file__).parent
REFERENCE_FILES = sorted((ROOT / "reference_patterns").glob("*.loopy"))

# 4 in = 10 sts, 12 rows  ->  2.5 sts/in and 3 rows/in
GAUGE = "gauge: 4 in = 10 sts, 12 rows\n"


def write(src):
    """Loopy source text -> written instructions (the whole pipeline)."""
    return generate_instructions(run_pattern(parse_pattern(src)))


def body(text):
    """Just the step lines. The output has blank-line separated sections:
    title / gauge + size / steps / (optional) adjustments."""
    return text.rstrip("\n").split("\n\n")[2].split("\n")


# ----------------------------------------------------------------------
# whole patterns, checked line by line
# ----------------------------------------------------------------------
def test_dishcloth_exact_output():
    # 8 in * 3 rows/in = 24 rows, one-row body -> 24 repeats of "K to end".
    # width = 40 sts / 2.5 sts per in = 16 in
    src = ('project: "Simple Dishcloth"\n' + GAUGE +
           "cast_on 40 sts\nfor 8 in:\n row: k to end.\nend\nbind_off\n")
    assert write(src) == (
        "Simple Dishcloth\n"
        "\n"
        "Gauge: 2.5 stitches and 3 rows per in.\n"
        "Finished size: about 16 in wide x 8 in long (40 stitches, 24 rows).\n"
        "\n"
        "Cast on 40 stitches.\n"
        "Rows 1-24: K to end.\n"
        "Bind off all 40 stitches.\n"
    )


def test_two_row_body_collapses_into_a_repeat_line():
    # 10 in * 3 rows/in = 30 rows, two-row body -> 15 repeats.
    # Rows 1-2 are written out, then 14 more repeats cover Rows 3-30.
    # width = 36 / 2.5 = 14.4 in
    src = ('project: "Stockinette Scarf"\n' + GAUGE +
           "cast_on 36 sts\nfor 10 in:\n row: k to end.\n row: p to end.\nend\nbind_off\n")
    assert write(src) == (
        "Stockinette Scarf\n"
        "\n"
        "Gauge: 2.5 stitches and 3 rows per in.\n"
        "Finished size: about 14.4 in wide x 10 in long (36 stitches, 30 rows).\n"
        "\n"
        "Cast on 36 stitches.\n"
        "Row 1: K to end.\n"
        "Row 2: P to end.\n"
        "Repeat Rows 1-2 14 more times (Rows 3-30).\n"
        "Bind off all 36 stitches.\n"
    )


def test_metric_gauge_is_written_in_cm():
    # 10 cm = 20 sts, 30 rows -> 2 sts/cm, 3 rows/cm.
    # 20 cm * 3 = 60 rows. width = 40 / 2 = 20 cm.
    src = "gauge: 10 cm = 20 sts, 30 rows\ncast_on 40 sts\nfor 20 cm:\n row: k to end.\nend\n"
    text = write(src)
    assert "Gauge: 2 stitches and 3 rows per cm." in text
    assert "Finished size: about 20 cm wide x 20 cm long (40 stitches, 60 rows)." in text
    assert body(text) == ["Cast on 40 stitches.", "Rows 1-60: K to end."]


def test_adjusted_loop_lists_the_interpreters_message():
    # 4 in = 10 sts, 10 rows -> 2.5 rows/in. 10 in = 25 rows, two-row body,
    # 12.5 repeats -> 13 (half up) = 26 rows = 26 / 2.5 = 10.4 in.
    src = ("gauge: 4 in = 10 sts, 10 rows\ncast_on 40 sts\n"
           "for 10 in:\n row: k to end.\n row: p to end.\nend\n")
    result = run_pattern(parse_pattern(src))
    text = generate_instructions(result)
    assert "Finished size: about 16 in wide x 10.4 in long (40 stitches, 26 rows)." in text
    assert body(text)[-1] == "Repeat Rows 1-2 12 more times (Rows 3-26)."
    assert len(result.messages) == 1
    assert text.rstrip("\n").endswith("Adjustments:\n- " + result.messages[0])


def test_no_adjustments_section_when_nothing_was_adjusted():
    src = GAUGE + "cast_on 10 sts\nfor 8 in:\n row: k to end.\nend\n"
    assert "Adjustments" not in write(src)


# ----------------------------------------------------------------------
# row wording, one feature at a time
# ----------------------------------------------------------------------
@pytest.mark.parametrize("items, expected", [
    ([Stitch("k")], "K1"),
    ([Stitch("k", 2), Stitch("p", 2)], "K2, P2"),
    ([Stitch("k", 1, RepeatMode("to_end"))], "K to end"),
    ([Stitch("p", 1, RepeatMode("to_end"))], "P to end"),
    ([Stitch("p", 2, RepeatMode("to_end"))], "(P2) to end"),
    ([Stitch("k", 1, RepeatMode("to_last", 2))], "K to last 2 stitches"),
    ([Stitch("k", 1, RepeatMode("to_last", 1))], "K to last 1 stitch"),
    ([Stitch("k", 1, RepeatMode("times", 5))], "(K) 5 times"),
    ([Stitch("k", 2, RepeatMode("times", 1))], "(K2) 1 time"),
    ([Group([Stitch("k", 2), Stitch("p", 2)], RepeatMode("to_end"))], "(K2, P2) to end"),
    ([Group([Stitch("k", 2), Stitch("p", 2)], RepeatMode("times", 5))], "(K2, P2) 5 times"),
    ([Group([Stitch("k"), Stitch("p")], RepeatMode("to_last", 2)), Stitch("k", 2)],
     "(K1, P1) to last 2 stitches, K2"),
    ([Stitch("sl1k")], "Sl1 kwise"),
    ([Stitch("sl1p")], "Sl1 pwise"),
    ([Stitch("sl1k", 1, RepeatMode("to_end"))], "Sl1 kwise to end"),
])
def test_describe_items(items, expected):
    assert describe_items(items) == expected


def test_uppercase_source_prints_the_same():
    # The transformer lowercases stitch names, so K2 and k2 are the same row.
    upper = body(write(GAUGE + "cast_on 10 sts\nrow: K2, P2.\n"))
    lower = body(write(GAUGE + "cast_on 10 sts\nrow: k2, p2.\n"))
    assert upper == lower == ["Cast on 10 stitches.", "Row 1: K2, P2."]


def test_row_numbers_come_from_the_interpreter_not_the_label():
    # The "5" in "5 row:" is the pattern author's label. Rows are still counted 1, 2.
    text = write(GAUGE + "cast_on 10 sts\n5 row: k to end.\nrow: p to end.\n")
    assert body(text) == ["Cast on 10 stitches.", "Row 1: K to end.", "Row 2: P to end."]


# ----------------------------------------------------------------------
# collapsing repeated rows
# ----------------------------------------------------------------------
def rows_of(row_lines):
    return body(write(GAUGE + "cast_on 10 sts\n" + row_lines))[1:]


def test_identical_rows_are_summarised():
    assert rows_of("row: k to end.\nrow: k to end.\n") == ["Rows 1-2: K to end."]


def test_alternating_rows_repeat_once_more():
    assert rows_of("row: k to end.\nrow: p to end.\nrow: k to end.\nrow: p to end.\n") == [
        "Row 1: K to end.",
        "Row 2: P to end.",
        "Repeat Rows 1-2 once more (Rows 3-4).",
    ]


def test_alternating_rows_repeat_several_times():
    src = "row: k to end.\nrow: p to end.\n" * 3
    assert rows_of(src) == [
        "Row 1: K to end.",
        "Row 2: P to end.",
        "Repeat Rows 1-2 2 more times (Rows 3-6).",
    ]


def test_rows_that_never_repeat_are_not_collapsed():
    assert rows_of("row: k to end.\nrow: p to end.\nrow: k to end.\n") == [
        "Row 1: K to end.",
        "Row 2: P to end.",
        "Row 3: K to end.",
    ]


def test_a_note_between_identical_rows_stops_them_being_merged():
    text = write(GAUGE + 'cast_on 10 sts\nrow: k to end.\nnote: "Switch needles"\nrow: k to end.\n')
    assert body(text) == [
        "Cast on 10 stitches.",
        "Row 1: K to end.",
        "Note: Switch needles",
        "Row 2: K to end.",
    ]


# ----------------------------------------------------------------------
# casting on, binding off, notes
# ----------------------------------------------------------------------
def test_cast_on_by_width_uses_the_converted_stitch_count():
    # 16 in * 2.5 sts/in = 40. No rows, so no "Finished size" line.
    assert write(GAUGE + "cast_on 16 in\nbind_off\n") == (
        "Untitled pattern\n"
        "\n"
        "Gauge: 2.5 stitches and 3 rows per in.\n"
        "\n"
        "Cast on 40 stitches.\n"
        "Bind off all 40 stitches.\n"
    )


def test_single_stitch_wording():
    assert body(write(GAUGE + "cast_on 1 sts\nbind_off\n")) == [
        "Cast on 1 stitch.",
        "Bind off 1 stitch.",
    ]


def test_note_inside_a_loop_prints_once():
    src = GAUGE + ('cast_on 10 sts\nfor 3 times:\n note: "Slip first stitch"\n'
                   ' row: k to end.\nend\n')
    text = write(src)
    assert text.count("Slip first stitch") == 1
    assert body(text) == [
        "Cast on 10 stitches.",
        "Note: Slip first stitch",
        "Rows 1-3: K to end.",
    ]


def test_untitled_pattern_gets_a_default_heading():
    assert write(GAUGE + "cast_on 10 sts\n").startswith("Untitled pattern\n")


# ----------------------------------------------------------------------
# quality checks that apply to any pattern
# ----------------------------------------------------------------------
EVERYTHING = (
    'project: "Everything"\n' + GAUGE +
    'cast_on 40 sts\n'
    'note: "Use a stretchy cast on"\n'
    'for 2 times:\n'
    ' note: "Slip first stitch"\n'
    ' row: sl1k, (k2, p2) to last 3, k3.\n'
    ' row: (p2, k2) to end.\n'
    'end\n'
    'bind_off\n'
)


def test_everything_pattern_reads_correctly():
    # Row 1: sl1k uses 1 (39 left), (k2, p2) is 4 wide: (39 - 3) // 4 = 9 repeats,
    # 3 left, k3 uses them. Rows 3-4 repeat Rows 1-2 exactly.
    assert body(write(EVERYTHING)) == [
        "Cast on 40 stitches.",
        "Note: Use a stretchy cast on",
        "Note: Slip first stitch",
        "Row 1: Sl1 kwise, (K2, P2) to last 3 stitches, K3.",
        "Row 2: (P2, K2) to end.",
        "Repeat Rows 1-2 once more (Rows 3-4).",
        "Bind off all 40 stitches.",
    ]


def test_no_internal_details_leak_into_the_text():
    text = write(EVERYTHING)
    for leak in ["RowStep", "CastOnStep", "RunResult", "Fraction", "RepeatMode",
                 "Stitch(", "Group(", "None", "unworked", "{", "}"]:
        assert leak not in text, f"{leak!r} leaked into the output"


def test_same_input_gives_identical_output():
    assert write(EVERYTHING) == write(EVERYTHING)


def test_output_ends_with_exactly_one_newline():
    text = write(EVERYTHING)
    assert text.endswith("\n") and not text.endswith("\n\n")


# ----------------------------------------------------------------------
# every reference pattern must produce readable output
# ----------------------------------------------------------------------
@pytest.mark.parametrize("path", REFERENCE_FILES, ids=lambda p: p.name)
def test_reference_pattern_produces_instructions(path):
    text = generate_instructions(run_pattern(parse_file(path)))
    assert text.endswith("\n")
    assert "Cast on" in text
    assert "Gauge:" in text
    for leak in ["RowStep", "Fraction", "None", "Stitch(", "Group("]:
        assert leak not in text, f"{leak!r} leaked into {path.name}"


# ----------------------------------------------------------------------
# notes inside loops, and your real reference patterns
# (inline copies, so these tests keep working if the .loopy files change)
# ----------------------------------------------------------------------
def test_note_after_the_first_block_sits_before_the_repeat_line():
    # Loop of 2 rows run 3 times, note after the first pass:
    # the note belongs with the first block, not in the middle of the repeats.
    src = (GAUGE + 'cast_on 10 sts\nfor 3 times:\n row: k to end.\n row: p to end.\n'
           ' note: "End on a purl row"\nend\n')
    assert body(write(src)) == [
        "Cast on 10 stitches.",
        "Row 1: K to end.",
        "Row 2: P to end.",
        "Note: End on a purl row",
        "Repeat Rows 1-2 2 more times (Rows 3-6).",
    ]


def test_a_note_deep_inside_a_repeat_stops_the_collapse():
    # Collapsing rows 3-4 into "Repeat Rows 1-2" would hide the note, so
    # nothing is collapsed and every row is written out.
    src = (GAUGE + 'cast_on 10 sts\nrow: k to end.\nrow: p to end.\nrow: k to end.\n'
           'note: "Check length"\nrow: p to end.\n')
    assert body(write(src)) == [
        "Cast on 10 stitches.",
        "Row 1: K to end.",
        "Row 2: P to end.",
        "Row 3: K to end.",
        "Note: Check length",
        "Row 4: P to end.",
    ]


def test_displayed_numbers_round_half_up():
    # 1 in = 8 sts, 8 rows. One row is 1/8 = 0.125 in, which must show as 0.13
    # (Python's format() would give 0.12, rounding halves to even).
    text = write("gauge: 1 in = 8 sts, 8 rows\ncast_on 8 sts\nrow: k to end.\n")
    assert "Finished size: about 1 in wide x 0.13 in long (8 stitches, 1 row)." in text


HAND_TOWEL = '''project: "Hand towel"
gauge: 10 cm = 16 sts, 32 rows
cast_on 40 sts
for 4 times:
    row: k to end.
    row: k to end.
end
note: "1st stockinette band"
for 3 times:
    row: k to end.
    row: p to end.
    note: "End on a purl row"
end
note: "Main body"
for 12 cm:
    row: k to end.
    row: k to end.
end
note: "2nd stockinette band"
for 3 times:
    row: k to end.
    row: p to end.
    note: "End on a purl row"
end
for 4 times:
    row: k to end.
    row: k to end.
end
bind_off
'''


def test_hand_towel_reference_pattern():
    # 10 cm = 16 sts, 32 rows -> 1.6 sts/cm, 3.2 rows/cm.
    # 12 cm * 3.2 = 38.4 rows / 2-row body = 19.2 -> 19 repeats = 38 rows.
    # Rows: 8 + 6 + 38 + 6 + 8 = 66.  length = 66 / 3.2 = 20.625 -> 20.63 cm.
    # width = 40 / 1.6 = 25 cm.
    text = write(HAND_TOWEL)
    assert "Gauge: 1.6 stitches and 3.2 rows per cm." in text
    assert "Finished size: about 25 cm wide x 20.63 cm long (40 stitches, 66 rows)." in text
    assert body(text) == [
        "Cast on 40 stitches.",
        "Rows 1-8: K to end.",
        "Note: 1st stockinette band",
        "Row 9: K to end.",
        "Row 10: P to end.",
        "Note: End on a purl row",
        "Repeat Rows 9-10 2 more times (Rows 11-14).",
        "Note: Main body",
        "Rows 15-52: K to end.",
        "Note: 2nd stockinette band",
        "Row 53: K to end.",
        "Row 54: P to end.",
        "Note: End on a purl row",
        "Repeat Rows 53-54 2 more times (Rows 55-58).",
        "Rows 59-66: K to end.",
        "Bind off all 40 stitches.",
    ]


WAFFLE = '''project: "Waffle Stitch example"
gauge: 4 in = 26 sts, 52 rows
note: "This program demonstrates group repeats"
cast_on 43 sts
for 9 in:
    1 row: k1, p to last 1, k1.
    2 row: k to end.
    3 row: (k1, sl1p) to last 1, k1.
    4 row: (k1, sl1k) to last 1, k1.
    note: "end on row 3"
end
note: "follow this sequence as you bind off"
row: k1, (k1,p1) to last 2, k2.
bind_off
'''


def test_waffle_stitch_reference_pattern():
    # 4 in = 26 sts, 52 rows -> 6.5 sts/in, 13 rows/in.
    # 9 in * 13 = 117 rows / 4-row body = 29.25 -> 29 repeats = 116 rows,
    # plus 1 final row = 117 rows. length = 117 / 13 = 9 in. width = 43 / 6.5 = 6.615 -> 6.62.
    # Row 3 on 43 sts: (k1, sl1p) is 2 wide, (43 - 1) // 2 = 21 repeats = 42, k1 uses the last.
    text = write(WAFFLE)
    assert "Finished size: about 6.62 in wide x 9 in long (43 stitches, 117 rows)." in text
    assert body(text) == [
        "Note: This program demonstrates group repeats",
        "Cast on 43 stitches.",
        "Row 1: K1, P to last 1 stitch, K1.",
        "Row 2: K to end.",
        "Row 3: (K1, Sl1 pwise) to last 1 stitch, K1.",
        "Row 4: (K1, Sl1 kwise) to last 1 stitch, K1.",
        "Note: end on row 3",
        "Repeat Rows 1-4 28 more times (Rows 5-116).",
        "Note: follow this sequence as you bind off",
        "Row 117: K1, (K1, P1) to last 2 stitches, K2.",
        "Bind off all 43 stitches.",
    ]


def test_scarf_reference_pattern():
    # 4 in = 32 sts, 26 rows -> 8 sts/in, 6.5 rows/in. cast_on 11 in = 88 sts.
    # 71 in * 6.5 = 461.5 rows / 2-row body = 230.75 -> 231 repeats = 462 rows.
    # length = 462 / 6.5 = 71.077 -> 71.08 in. width = 88 / 8 = 11 in.
    src = ('project: "Stockinette Scarf"\ngauge: 4 in = 32 sts, 26 rows\ncast_on 11 in\n'
           'for 71 in:\n row: (k2, p2) to end.\n row: (p2, k2) to end.\nend\nbind_off\n')
    text = write(src)
    assert "Finished size: about 11 in wide x 71.08 in long (88 stitches, 462 rows)." in text
    assert body(text) == [
        "Cast on 88 stitches.",
        "Row 1: (K2, P2) to end.",
        "Row 2: (P2, K2) to end.",
        "Repeat Rows 1-2 230 more times (Rows 3-462).",
        "Bind off all 88 stitches.",
    ]