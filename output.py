from decimal import Decimal, ROUND_HALF_UP

from results import CastOnStep, RowStep, NoteStep, BindOffStep

# Small formatting helpers
def _num(x):
    # Rounds halves up 2 decimals (20.625 -> '20.63')
    rounded = Decimal(repr(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(rounded, "f").rstrip("0").rstrip(".")

def _stitch_word(count):
    return "stitch" if count == 1 else "stitches"

def _mode_text(mode):
    # handles RepeatMode
    if mode.kind == "to_end":
        return "to end"
    if mode.kind == "to_last":
        return f"to last {mode.value} {_stitch_word(mode.value)}"
    if mode.kind == "times":
        return f"{mode.value} time" if mode.value == 1 else f"{mode.value} times"
    raise ValueError(f"Unknown repeat mode {mode.kind!r}")

def _stitch_name(kind, count, bare):
    # Name of one stitch type and its count
    # bare=True lets single knit or purl stitch be written as just "K" or "P"
    # bare=False writes count "K1"
    if kind in ("k", "p"):
        letter = kind.upper()
        return letter if (bare and count == 1) else f"{letter}{count}"
    if kind in ("sl1k", "sl1p"):
        way = "kwise" if kind == "sl1k" else "pwise"
        return f"Sl{count} {way}"
    return f"{kind.upper()}{count}"

# Row instructions
def stitch_text(stitch):
    # Handles stitch objects. Ex: "K1", "K to end"
    if stitch.mode is None:
        return _stitch_name(stitch.kind, stitch.count, bare=False)
    name = _stitch_name(stitch.kind, stitch.count, bare=True)
    if stitch.mode.kind == "times" or stitch.count > 1:
        return f"({name}) {_mode_text(stitch.mode)}"
    return f"{name} {_mode_text(stitch.mode)}"

def group_text(group):
    # Handles groups of stitches. Ex: "(K2, P2) to end"
    inside = ", ".join(_stitch_name(s.kind, s.count, bare=False) for s in group.stitches)
    return f"({inside}) {_mode_text(group.mode)}"


def describe_items(items):
    # Handles list of stitch/group objects in a row. Ex: "K2, (P2, K2) to end"
    parts = []
    for item in items:
        # A Group has a list of stitches; a Stitch has a single kind.
        if hasattr(item, "stitches"):
            parts.append(group_text(item))
        else:
            parts.append(stitch_text(item))
    return ", ".join(parts)

# Collapsing repeated rows
def _collapse_rows(rows):
    """rows is a list of (row_number, text, notes) for rows worked back to back.
        `notes` are the notes that must be printed just BEFORE that row.
        Returns lines of text, collapsing repeats the way a printed pattern would:

            Rows 1-24: K to end.                       (one row repeated)

            Row 1: K to end.                           (a block of rows repeated)
            Row 2: P to end.
            Repeat Rows 1-2 14 more times (Rows 3-30).

        A note that sits inside a loop is only printed on the loop's first pass, so
        it appears once, inside the first block (or just before the "Repeat" line
        if it came right after the block). A note anywhere later in a repeat would
        be lost by collapsing, so it stops the collapse there.
        """
    texts = [text for _, text, _ in rows]
    notes = [n for _, _, n in rows]
    n = len(rows)

    def repeat_ok(i, p, r):
        # Can the block starting at row i + r*p count as repeat number r + 1?
        start = i + r * p
        if texts[start:start + p] != texts[i:i + p]:
            return False
        # A note right before the second block (r == 1) is moved up to sit
        # before the "Repeat" line, so it is allowed there for blocks
        # of 2+ rows.
        # Every other row of a repeat must have no notes.
        first_checked = start + (1 if (r == 1 and p >= 2) else 0)
        return not any(notes[k] for k in range(first_checked, start + p))

    def note_lines(k):
        return [f"Note: {text}" for text in notes[k]]

    lines = []
    i = 0
    while i < n:
        # Find the repeat that covers the most rows starting at row i.
        # p = rows in the repeating block, r = how many times it occurs.
        best = None  # (rows covered, p, r)
        for p in range(1, (n - i) // 2 + 1):
            r = 1
            while repeat_ok(i, p, r):
                r += 1
            # '>' means a tie goes to the smaller block, so
            # K,K,K,K collapses as one row repeated, not as a 2-row block.
            if r >= 2 and (best is None or p * r > best[0]):
                best = (p * r, p, r)

        if best is None:
            lines.extend(note_lines(i))
            lines.append(f"Row {rows[i][0]}: {texts[i]}")
            i += 1
            continue

        covered, p, r = best
        first = rows[i][0]
        last = rows[i + covered - 1][0]
        if p == 1:
            lines.extend(note_lines(i))
            lines.append(f"Rows {first}-{last}: {texts[i]}")
        else:
            for k in range(p):
                lines.extend(note_lines(i + k))
                lines.append(f"Row {rows[i + k][0]}: {texts[i + k]}")
            lines.extend(note_lines(i + p))
            block_last = rows[i + p - 1][0]
            extra = r - 1
            how = "once more" if extra == 1 else f"{extra} more times"
            lines.append(
                f"Repeat Rows {first}-{block_last} {how} "
                f"(Rows {rows[i + p][0]}-{last})."
            )
        i += covered
    return lines

# The whole pattern
def _step_lines(steps):
    lines = []
    pending = []   # Rows worked back to back: (number, text, notes before it)
    held = []      # Notes waiting to be attached to the next row

    def flush():
        # Called when a cast on or bind off arrives, and at the very end.
        lines.extend(_collapse_rows(pending))
        pending.clear()
        # Notes with no row after them print where they were written.
        lines.extend(f"Note: {text}" for text in held)
        held.clear()

    for step in steps:
        if isinstance(step, RowStep):
            pending.append((step.number, describe_items(step.items) + ".", list(held)))
            held.clear()
        elif isinstance(step, NoteStep):
            held.append(step.text)
        elif isinstance(step, CastOnStep):
            flush()
            lines.append(f"Cast on {step.stitches} {_stitch_word(step.stitches)}.")
        elif isinstance(step, BindOffStep):
            flush()
            if step.stitches == 1:
                lines.append("Bind off 1 stitch.")
            else:
                lines.append(f"Bind off all {step.stitches} stitches.")
        else:
            raise TypeError(f"Don't know how to write {step!r}")
    flush()
    return lines


def generate_instructions(result):
    # RunResult -> the finished written pattern as one string
    unit = result.unit
    lines = [result.title or "Untitled pattern", ""]

    lines.append(
        f"Gauge: {_num(result.stitches_per_unit)} stitches and "
        f"{_num(result.rows_per_unit)} rows per {unit}."
    )
    if result.final_stitches > 0 and result.total_rows > 0:
        width = result.final_stitches / result.stitches_per_unit
        lines.append(
            f"Finished size: about {_num(width)} {unit} wide x "
            f"{_num(result.total_length)} {unit} long "
            f"({result.final_stitches} {_stitch_word(result.final_stitches)}, "
            f"{result.total_rows} {'row' if result.total_rows == 1 else 'rows'})."
        )
    lines.append("")

    lines.extend(_step_lines(result.steps))

    if result.messages:
        lines.append("")
        lines.append("Adjustments:")
        lines.extend(f"- {message}" for message in result.messages)

    return "\n".join(lines) + "\n"



