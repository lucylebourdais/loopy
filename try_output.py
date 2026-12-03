# try_output.py
# Demo script: runs one .loopy file through the whole pipeline and prints the
# written instructions.

# python try_output.py
# python try_output.py reference_patterns/scarf.loopy

import sys

from loopy_parser import parse_file
from interpreter import run_pattern
from output import generate_instructions

path = sys.argv[1] if len(sys.argv) > 1 else "reference_patterns/dishcloth.loopy"

result = run_pattern(parse_file(path))
print(generate_instructions(result))
