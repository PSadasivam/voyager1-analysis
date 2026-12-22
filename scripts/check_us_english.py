"""ADR-007 check: flag UK English spellings and day-month-year dates in prose.

Usage:
    python scripts/check_us_english.py [paths...]     # default: templates, docs, README.md, app.py, scripts, tests

Exits 1 when it finds anything, listing file:line, the word found and the US form.
Exceptions (ADR-007: docs/us-english-adr.md in deep-space-portal): quotations, proper names, cited titles, identifiers and
dated research records. Python files are checked in comments, docstrings and strings only.
Add the marker ``us-english: ignore`` to a line to accept it deliberately, add a proper name to
ALLOWED_PHRASES, or exempt a record in EXEMPT_PATHS.
"""
import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORE_MARKER = 'us-english: ignore'

# --- Per-repository settings (each repository keeps its own copy of this script) ---
DEFAULT_PATHS = ['.']
# Files and folders that list UK forms on purpose, or are dated research records (ADR-007, section 5).
EXEMPT_PATHS = [
    'scripts/check_us_english.py',
]
# ---

EXTENSIONS = {'.html', '.md', '.py', '.js', '.txt', '.ipynb'}
SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.pytest_cache', '.ipynb_checkpoints'}
EXEMPT_FILES = {(ROOT / p).resolve() for p in EXEMPT_PATHS}

# Proper names and cited titles that keep their own spelling.
ALLOWED_PHRASES = [
    'Monthly Notices of the Royal Astronomical Society',
    'Royal Astronomical Society',
    'European Space Operations Centre',
    'European Space Research and Technology Centre',
    'Centre National',
    'Space Situational Awareness Centre',
    'UK Space Agency',
    'Ministry of Defence',
    'Cosmic Vision programme',
]

# (UK pattern, US form). Patterns are matched as whole words, case-insensitively.
SPELLINGS = [
    (r'colour(s|ed|ing|ful)?', 'color'),
    (r'neighbour(s|hood|hoods|ing)?', 'neighbor'),
    (r'programme(s)?', 'program'),
    (r'organis(e|es|ed|ing|ation|ations|ational)', 'organiz-'),
    (r'(re|peri|apo)?centr(e|es|ed|ing)', 'center'),
    (r'catalogue(s|d)?', 'catalog'),
    (r'behaviour(s|al)?', 'behavior'),
    (r'favour(s|ed|ite|ites|able)?', 'favor'),
    (r'honour(s|ed)?', 'honor'),
    (r'labour', 'labor'),
    (r'analys(e|ed|ing)', 'analyz-'),  # "analyses" is also the US plural of "analysis"
    (r'(re)?cognis(e|es|ed|ing|able)', 'recogniz-'),
    (r'summaris(e|es|ed|ing)', 'summariz-'),
    (r'(de)?serialis(e|es|ed|ing|ation)', 'serializ-'),
    (r'normalis(e|es|ed|ing|ation)', 'normaliz-'),
    (r'optimis(e|es|ed|ing|ation)', 'optimiz-'),
    (r'realis(e|es|ed|ing)', 'realiz-'),
    (r'characteris(e|es|ed|ing|ation)', 'characteriz-'),
    (r'visualis(e|es|ed|ing|ation|ations)', 'visualiz-'),
    (r'emphasis(e|es|ed|ing)', 'emphasiz-'),
    (r'prioritis(e|es|ed|ing|ation)', 'prioritiz-'),
    (r'standardis(e|es|ed|ing|ation)', 'standardiz-'),
    (r'minimis(e|es|ed|ing)', 'minimiz-'),
    (r'maximis(e|es|ed|ing)', 'maximiz-'),
    (r'generalis(e|es|ed|ing|ation)', 'generaliz-'),
    (r'memoris(e|es|ed|ing)', 'memoriz-'),
    (r'apologis(e|es|ed|ing)', 'apologiz-'),
    (r'licence(s)?', 'license'),
    (r'defence(s)?', 'defense'),
    (r'offence(s)?', 'offense'),
    (r'travell(ed|er|ers|ing)', 'travel-'),
    (r'modell(ed|er|ers|ing)', 'model-'),
    (r'labell(ed|ing)', 'label-'),
    (r'cancell(ed|ing)', 'cancel-'),
    (r'signall(ed|ing)', 'signal-'),
    (r'fuell(ed|ing)', 'fuel-'),
    (r'metre(s)?', 'meter'),
    (r'kilometre(s)?', 'kilometer'),
    (r'litre(s)?', 'liter'),
    (r'grey(s|ed|ish)?', 'gray'),
    (r'towards', 'toward'),
    (r'whilst', 'while'),
    (r'amongst', 'among'),
    (r'learnt', 'learned'),
    (r'spelt', 'spelled'),
    (r'judgement(s)?', 'judgment'),
    (r'ageing', 'aging'),
    (r'manoeuvre(s|d)?', 'maneuver'),
    (r'aluminium', 'aluminum'),
    (r'sulphur', 'sulfur'),
    (r'artefact(s)?', 'artifact'),
    (r'enquir(y|ies)', 'inquir-'),
    (r'tonne(s)?', 'metric ton'),
    (r'sceptic(s|al|ally|ism)?', 'skeptic'),
    (r'(utilis|specialis|finalis|categoris|stabilis|localis|synchronis|authoris|criticis|hypothesis|'
     r'theoris|mobilis|familiaris|customis|capitalis|centralis|jeopardis|scrutinis|sanitis|materialis|'
     r'harmonis|digitis|modernis|initialis|parameteris|randomis|quantis|polaris|ionis|vaporis|crystallis|'
     r'publicis|personalis|operationalis)(e|es|ed|ing|ation|ations)', '-ize'),
    (r'(paraly|cataly|electroly)s(e|es|ed|ing)', '-yze'),
    (r'fulfil(s|ment)?', 'fulfill'),
    (r'enrol(s|ment)?', 'enroll'),
    (r'skilful(ly)?', 'skillful'),
    (r'practis(e|es|ed|ing)', 'practice'),
    (r'mould(s|ed|ing)?', 'mold'),
    (r'analogue(s)?', 'analog'),
    (r'oestrogen|anaemi(a|c)|encyclopaedi(a|as|c)|palaeo\w*|haemo\w*', 'US spelling'),
]
# Whole words in prose; hyphenated compounds ("first-pericentre") count, identifiers and file names
# (".pericentre", "_pericentre.png", "/catalogue/") do not.
SPELLING_RX = [(re.compile(r'(?<![\w./_])' + p + r'(?![\w/_])', re.IGNORECASE), us) for p, us in SPELLINGS]

MONTHS = ('January|February|March|April|May|June|July|August|September|October|November|December'
          '|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec')
# Day before month, with or without a year: "18 November 2026", "18 Nov", "on 18 November".
DAY_MONTH_YEAR = re.compile(r'\b(\d{1,2})(?:&nbsp;|\s)+(' + MONTHS + r')\b(?:(?:&nbsp;|\s)+(\d{4})\b)?')


def scan_text(text):
    """Yield (line_number, found, suggestion) for every ADR-007 issue in ``text``."""
    for lineno, line in enumerate(text.splitlines(), 1):
        if IGNORE_MARKER in line:
            continue
        for phrase in ALLOWED_PHRASES:
            line = line.replace(phrase, '')
        hits = []
        for rx, us in SPELLING_RX:
            hits.extend((m.start(), m.group(0), us) for m in rx.finditer(line))
        for m in DAY_MONTH_YEAR.finditer(line):
            day, month, year = m.group(1), m.group(2), m.group(3)
            hits.append((m.start(), m.group(0).replace('&nbsp;', ' '),
                         f'{month} {day}, {year}' if year else f'{month} {day}'))
        for _, word, us in sorted(hits):
            yield lineno, word, us


_PROSE_TOKENS = {tokenize.COMMENT, tokenize.STRING} | (
    {tokenize.FSTRING_MIDDLE} if hasattr(tokenize, 'FSTRING_MIDDLE') else set())


def scan_python(text):
    """Like scan_text, but only comments, docstrings and string literals: identifiers are left alone."""
    lines = text.splitlines()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        yield from scan_text(text)
        return
    for tok in tokens:
        if tok.type not in _PROSE_TOKENS:
            continue
        for offset, word, us in scan_text(tok.string):
            lineno = tok.start[0] + offset - 1
            if IGNORE_MARKER not in lines[lineno - 1]:
                yield lineno, word, us


def scan_notebook(text):
    """Check notebook cell sources (code as Python, markdown as prose); saved outputs are records."""
    for i, cell in enumerate(json.loads(text).get('cells', []), 1):
        source = ''.join(cell.get('source', []))
        scan = scan_python if cell.get('cell_type') == 'code' else scan_text
        for lineno, word, us in scan(source):
            yield f'cell {i} line {lineno}', word, us


def is_exempt(path):
    path = path.resolve()
    return any(path == e or e in path.parents for e in EXEMPT_FILES)


def iter_files(paths):
    for p in paths:
        path = (ROOT / p) if not Path(p).is_absolute() else Path(p)
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from (f for f in sorted(path.rglob('*'))
                        if f.suffix in EXTENSIONS and f.is_file() and not SKIP_DIRS & set(f.relative_to(path).parts))


def main(argv):
    issues = 0
    for f in iter_files(argv or DEFAULT_PATHS):
        if is_exempt(f):
            continue
        text = f.read_text(encoding='utf-8', errors='replace')
        scan = {'.py': scan_python, '.ipynb': scan_notebook}.get(f.suffix, scan_text)
        for lineno, found, us in scan(text):
            issues += 1
            print(f'{f.relative_to(ROOT) if f.is_relative_to(ROOT) else f}:{lineno}: "{found}" -> {us}')
    print(f'{issues} ADR-007 issue(s)')
    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
