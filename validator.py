# Severity levels:
#   ERROR   the pattern can't be knitted as written (stitches left over, or a
#           row asks for stitches that aren't on the needle)
#   WARNING it can be knitted, but it is probably not what the designer meant
#   NOTE    information only (the interpreter adjusted a measurement)
#
# from validator import validate, format_report
# report = validate(run_pattern(parse_file("scarf.loopy")))
# print(format_report(report))

from dataclasses import dataclass, field

from ast_nodes import Group, Stitch
from results import CastOnStep, RowStep, BindOffStep, RunResult

ERROR = "error"
WARNING = "warning"
NOTE = "note"


@dataclass
class Issue:
    severity: str          # ERROR, WARNING or NOTE
    message: str           # sentence for the knitter
    rows: tuple = ()       # (first_row, last_row) the issue applies to, or ()


@dataclass
class ValidationReport:
    issues: list = field(default_factory=list)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == ERROR]

    @property
    def warnings(self):
        return [i for i in self.issues if i.severity == WARNING]

    @property
    def notes(self):
        return [i for i in self.issues if i.severity == NOTE]

    @property
    def ok(self):
        return not self.errors


def _plural(n, word):
    if n == 1:
        return f"{n} {word}"
    return f"{n} {word}es" if word.endswith("ch") else f"{n} {word}s"


def _row_text(first, last):
    return f"Row {first}" if first == last else f"Rows {first}-{last}"


def _repeat_width(items):
    # Width of the widest 'to end' or 'to last' repeat in a row, else None
    # The number the stitch count has to divide evenly by
    widths = []
    for item in items:
        if isinstance(item, Group):
            width = sum(s.count for s in item.stitches)
        elif isinstance(item, Stitch):
            width = item.count
        else:
            continue
        mode = item.mode
        if mode is not None and mode.kind in ("to_end", "to_last") and width > 1:
            widths.append(width)
    return max(widths) if widths else None


def _row_problem(step, many=False):
    # Describe one bad row (without the row number), or None if it's fine
    # many=True picks the verb for 'Rows 1-4 each ...' instead of 'Row 1 ...'
    if step.unworked > 0:
        text = (f"{'leave' if many else 'leaves'} "
                f"{_plural(step.unworked, 'stitch')} unworked "
                f"({step.stitches_before} on the needle, {step.worked} worked)")
        width = _repeat_width(step.items)
        if width is not None:
            text += (f". The repeat is {width} stitches wide, so the stitch "
                     f"count needs to divide evenly by {width} after any "
                     f"edge stitches")
        return text
    if step.unworked < 0:
        short = -step.unworked
        return (f"{'ask' if many else 'asks'} for {_plural(short, 'stitch')} "
                f"more than are on the "
                f"needle ({step.stitches_before} on the needle, "
                f"{step.worked} worked)")
    return None


def validate(result):
    # Check a RunResult. Returns a ValidationReport
    issues = []

    # 1. Rows that don't fit
    # Neighbouring rows with the same problem inside a loop would give hundreds
    # of identical lines, so they are merged
    runs = []   # [first_row, last_row, singular text, plural text]
    for step in result.steps:
        if not isinstance(step, RowStep):
            continue
        problem = _row_problem(step)
        if problem is None:
            continue
        if runs and runs[-1][2] == problem and runs[-1][1] == step.number - 1:
            runs[-1][1] = step.number
            runs[-1][3] = _row_problem(step, many=True)
        else:
            runs.append([step.number, step.number, problem, problem])
    for first, last, single, many in runs:
        if first == last:
            text = f"Row {first} {single}."
        else:
            text = f"Rows {first}-{last} each {many}."
        issues.append(Issue(ERROR, text, (first, last)))

    # 2. Structure of the pattern as a whole.
    kinds = [type(s) for s in result.steps]
    if result.total_rows == 0:
        issues.append(Issue(WARNING, "The pattern has no rows."))
    if BindOffStep not in kinds:
        issues.append(Issue(
            WARNING,
            "The pattern never binds off, so the stitches stay on the needle."))
    else:
        bind_at = kinds.index(BindOffStep)
        later_rows = [s.number for s in result.steps[bind_at + 1:]
                      if isinstance(s, RowStep)]
        if later_rows:
            issues.append(Issue(
                WARNING,
                f"{_row_text(later_rows[0], later_rows[-1])} come after the "
                f"bind off, but the stitches have already been bound off.",
                (later_rows[0], later_rows[-1])))

    # 3. Measurements the interpreter had to adjust. Not a mistake, but the
    #    designer should know the finished size differs from what they asked.
    for message in result.messages:
        issues.append(Issue(NOTE, message))

    return ValidationReport(issues)


def format_report(report):
    # Plain-text report. An empty report says so explicitly
    lines = []
    labels = ((ERROR, "Errors"), (WARNING, "Warnings"), (NOTE, "Notes"))
    for severity, title in labels:
        group = [i for i in report.issues if i.severity == severity]
        if not group:
            continue
        lines.append(f"{title}:")
        lines.extend(f"  - {i.message}" for i in group)
        lines.append("")
    if report.ok:
        lines.append("Pattern checks passed." if not report.issues
                     else "No errors found: the pattern can be knitted as written.")
    else:
        lines.append(f"Found {_plural(len(report.errors), 'error')}: "
                     f"the pattern can't be knitted as written.")
    return "\n".join(lines)