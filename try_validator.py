# Runs one .loopy file through the pipeline and prints the validator's report.

import sys

from loopy_parser import parse_file
from interpreter import run_pattern
from validator import validate, format_report

path = sys.argv[1] if len(sys.argv) > 1 else "reference_patterns/dishcloth.loopy"

result = run_pattern(parse_file(path))
print(format_report(validate(result)))