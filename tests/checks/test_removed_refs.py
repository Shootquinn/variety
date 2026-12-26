r"""RMR-01: packaging files and the modules removed at `a704c80` (TP-9.1a; pickup (3); review
S22r §9; ER-9 §P 9c).

Every line of `README.md`, `setup.py` and the files under `debian/` and `toolchain/` that names
the module stem of a path in `tests/checks/gtk_removal_list.txt` or of
`tests/core/test_sigquit.py` (word match) is listed in `tests/checks/removed_refs_allowed.txt`
as `<path>\t<stripped line text>\t<DD-1 note id>`. The control plants a line naming `gtk_main`
in a `tmp_path` copy of `README.md`.
"""

import re
import shutil
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
REMOVAL_LIST = CLONE / "tests" / "checks" / "gtk_removal_list.txt"
ALLOWED = CLONE / "tests" / "checks" / "removed_refs_allowed.txt"
EXTRA = "tests/core/test_sigquit.py"
TOP_FILES = ("README.md", "setup.py")
TREES = ("debian", "toolchain")


def _stems():
    paths = [ln.strip() for ln in REMOVAL_LIST.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    return sorted({Path(p).stem for p in paths + [EXTRA]})


def _allowed():
    out = set()
    for ln in ALLOWED.read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        parts = ln.split("\t")
        assert len(parts) == 3 and all(parts), "removed_refs_allowed.txt: bad line %r" % ln
        out.add((parts[0], parts[1]))
    return out


def _files(root):
    files = [root / n for n in TOP_FILES if (root / n).is_file()]
    for tree in TREES:
        if (root / tree).is_dir():
            files += sorted(p for p in (root / tree).rglob("*") if p.is_file())
    return files


def removed_ref_hits(root, stems, allowed):
    """(path, line number, stripped text) for each line naming a stem and not allowed."""
    pattern = re.compile(r"\b(%s)\b" % "|".join(re.escape(s) for s in stems))
    hits = []
    for path in _files(root):
        rel = path.relative_to(root).as_posix()
        text = path.read_bytes().decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line) and (rel, line.strip()) not in allowed:
                hits.append((rel, n, line.strip()))
    return hits


def test_rmr01_packaging_files(tmp_path):
    """RMR-01 [packaging_files]: 0 unlisted lines in the clone; the control (a README copy with
    a planted `gtk_main` line) gives 1 hit."""
    stems = _stems()
    assert len(stems) == 20 and "gtk_main" in stems, stems
    allowed = _allowed()
    hits = removed_ref_hits(CLONE, stems, allowed)
    assert hits == [], "%d unlisted lines, first: %r" % (len(hits), hits[:3])
    shutil.copyfile(CLONE / "README.md", tmp_path / "README.md")
    with open(tmp_path / "README.md", "a", encoding="utf-8") as f:
        f.write("\nRun variety/gtk_main.py to start.\n")
    control = removed_ref_hits(tmp_path, stems, allowed)
    assert len(control) == 1 and control[0][0] == "README.md", control
