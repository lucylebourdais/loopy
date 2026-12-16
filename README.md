# Loopy

Loopy is a small **external domain-specific language (DSL)** for writing hand-knitting patterns. It has its own syntax, and it is built in Python with the [Lark](https://github.com/lark-parser/lark) parsing library.

Two ideas set it apart from earlier knitting languages:

1. **Repeated sections are first-class.** Knitting patterns are organized into groups of repeated sections, and Loopy lets you write them that way instead of spelling out every row.
2. **It is gauge-aware.** You can bind a loop to a physical length (`for 8 in:`) or to a count (`for 15 times:`). Loopy uses your gauge (stitches and rows per unit of length) to work out how many repeats fit, and it tells you when it adjusts a length so the loop ends on a full repeat.

A pattern written in Loopy is parsed, checked, expanded into rows, and printed as a written pattern. A validator then checks that every row can actually be knitted with the stitches on the needle.

## How it works

```
.loopy text  ->  Lark parse tree  ->  AST  ->  interpreter  ->  RunResult  ->  written pattern  ->  validator
```

| Stage | What it does | File |
|---|---|---|
| 1. Parser | Reads `.loopy` text with a Lark grammar and builds a parse tree | `loopy_parser.py` |
| 2. Transformer / AST | Turns the parse tree into Python dataclasses (cast on, rows, loops, gauge) | transformer + AST modules |
| 3. Interpreter | Expands loops using gauge math, counts rows and stitches | `interpreter.py` |
| 4. Output generator | Prints the expanded pattern as readable written instructions | `output.py` |
| 5. Validator | Flags rows that leave stitches unworked, missing bind off, rows after bind off | `validator.py` |

Gauge math uses Python's `fractions.Fraction`, rounds half up, and always keeps at least one repeat.

## Dataset

The dataset is the set of example patterns included in this repo.

- `reference_patterns/` holds working patterns that should pass with no errors:
  - `dishcloth.loopy`: a simple dishcloth (24 rows, 40 stitches, 8 in)
  - `handtowel.loopy`: a hand towel with garter and stockinette bands (66 rows, 25 cm wide by 20.63 cm long)
  - `scarf.loopy`: a long scarf (462 rows, 88 stitches, 71.08 in)
  - `waffle.loopy`: a waffle-stitch pattern (117 rows, 43 stitches, 9 in)
- `bad_patterns/` holds patterns that are broken on purpose, to show the validator working:
  - `bad_rib.loopy`: rows that don't fit the stitch count (3 errors, 1 warning)
  - `bad_structure.loopy`: a row after the bind off (1 warning, 1 note)

The tests expect `reference_patterns/` to contain only valid patterns, so keep the broken ones in `bad_patterns/`.

## Requirements

- Python 3.10 or newer (developed on 3.12)
- `lark`
- `pytest` (for the tests)

## Installation

```bash
# 1. Download the code
git clone https://github.com/YOUR-USERNAME/loopy.git
cd loopy

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate          # on Windows: venv\Scripts\activate

# 3. Install dependencies
pip install lark pytest
```

If you would rather not use git, click **Code > Download ZIP** on the GitHub page, unzip it, and start from step 2 inside the unzipped folder.

## Running Loopy

Each stage has a small script so you can see what it produces. Run them from the project folder with the virtual environment active.

```bash
python try_parse.py                                          # stage 1: parse tree
python try_ast.py                                            # stage 2: AST
python try_run.py                                            # stage 3: interpreter result
python try_output.py reference_patterns/dishcloth.loopy      # stage 4: written pattern
python try_validator.py reference_patterns/dishcloth.loopy   # stage 5: validation report
```

The scripts for stages 2 to 5 take an optional path to a `.loopy` file. The first four default to the dishcloth if you give no path.

### Try the other patterns

```bash
python try_output.py reference_patterns/handtowel.loopy
python try_output.py reference_patterns/scarf.loopy
python try_output.py reference_patterns/waffle.loopy
```

### See the validator catch mistakes

```bash
python try_validator.py bad_patterns/bad_rib.loopy
python try_validator.py bad_patterns/bad_structure.loopy
```

The validator reports three kinds of messages:

- **Error:** a row leaves stitches unworked or tries to work stitches that are not there. The pattern can't be knitted as written.
- **Warning:** the pattern has no rows, has no bind off, or has rows after the bind off.
- **Note:** the interpreter adjusted a length so a loop ends on a full repeat.

### Change a pattern and rerun

Open any `.loopy` file in `reference_patterns/`, change a value such as `for 8 in:` to `for 12 in:`, and rerun `try_output.py`. The row count and length update to match the gauge. Change it back afterward, or the tests will fail.

## Running the tests

```bash
pytest -v                         # every test
pytest -v test_validator.py       # one stage at a time
```

There are test files for the grammar, transformer, interpreter, output generator and validator. All tests should pass on a fresh clone.

Test files are run through `pytest`. Typing a test file name on its own will give "command not found".

## Project layout

```
loopy/
├── README.md
├── loopy_parser.py          # Lark grammar loading and parse_file / parse_pattern
├── interpreter.py           # run_pattern: loop expansion and gauge math
├── output.py                # written-pattern generator
├── validator.py             # validate and format_report
├── try_parse.py             # demo scripts, one per stage
├── try_ast.py
├── try_run.py
├── try_output.py
├── try_validator.py
├── test_grammar.py          # tests, one file per stage
├── test_transformer.py
├── test_interpreter.py
├── test_output.py
├── test_validator.py
├── reference_patterns/      # dataset: valid example patterns
└── bad_patterns/            # dataset: patterns that trigger validator messages
```

## Troubleshooting

- **`command not found: pytest`**: activate the virtual environment (`source venv/bin/activate`) or run `python -m pytest`.
- **`No such file or directory` for a `.loopy` file**: check the path with `ls reference_patterns`. Pasted commands can carry an invisible character, so type the path by hand or use Tab completion.
- **Two tests fail after editing a pattern**: the tests expect the original reference patterns. Undo your edit.

## Related work

- **KnitScript** is an internal DSL, a Python library, so patterns are written as Python code.
- **Knotty** is a knitting language whose syntax is unlike written knitting conventions, and it outputs charts, not written patterns.
- **Knitout** is a machine-knitting format, aimed at knitting machines rather than hand knitters.

Loopy differs in that it is an external DSL, its syntax follows written patterns, it makes repeated sections first-class, and it is gauge-aware.

## Author

Lucy, senior capstone project.
