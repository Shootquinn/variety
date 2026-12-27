r"""NTC-01: the notices map `scripts/checks/notices_map.py` and `packaging/windows/notices_map.csv`
(TP-9.2; C10, C18, C23; DD-4; D9-17; FC-27; FC1-3, FC1-4; S6r GP-S6r-2).

Interface fixed by this red stage (DECLARED, S7):
- `notices_map.main(argv) -> int` for `--list FILE --map CSV --bundle DIR --out FILE`.
- The map is CSV with the header `pattern,component,license,notices,source`. `pattern` is an
  `fnmatch.fnmatchcase` pattern over a path relative to the bundle, forward slashes. `notices`
  is a `;`-separated list: an entry `bundle:<rel>` names a file under `--bundle`, any other
  entry a file relative to the map file's folder (`notices/<file>` →
  `packaging\windows\notices\<file>`). `source` is free text holding the source location.
- `notices_map.read_map(path) -> [dict]` (one dict per row, the five keys).
- `notices_map.list_paths(list_file) -> [str]`: field 0 of each non-empty line of the
  freeze-output list (`<path under _internal>\t<size>\t<sha256>`, `freeze_output.py --list`),
  prefixed `_internal/`.
- `notices_map.map_binaries(paths, rows) -> (dict path → row, [unmapped path])`: each path
  goes to the first row in file order whose pattern matches it.
- Binaries mapped by `main`: the list paths, plus every `*.exe`, `*.dll`, `*.pyd` under
  `--bundle` outside `_internal` (the two exes, `imagemagick\`), relative to the bundle.
  (Addition to the plan text: the bootloader and ImageMagick rows have binaries to match.)
- Failure lines: `unmapped: <path>` and `notice missing: <component>: <entry>`; exit 1 and
  `--out` not written. Exit 0: `--out` written, UTF-8: one section per row (S11c: rows that
  share a component share one section, in first-row order), opened by the
  line `=== <component> ===`, holding the license expression and the text of each notice
  file; the section of each row whose component starts with `Qt` holds `FC27_STATEMENT`;
  last, the section `=== Source offer ===` with one line `<component>: <source>` per row
  whose license expression holds `GPL` (LGPL included), a written-offer paragraph, and the
  literal marker `[Q-30]` until Quinn answers.
- `notices_map.FC27_STATEMENT`: the replaceability statement (the Qt DLLs are separate,
  unmodified files the user may replace).
- S14 FIX-S14-2: `notices_map.row_conflicts(rows) -> [str]`: for each component with several
  rows, one line `row conflict: <component>: <field>` per field of `license`, `notices`,
  `source` in which a later row differs from the first; `main` prints them, exits 1 and does
  not write `--out`.
"""

import csv
import importlib.util
import re
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "checks" / "notices_map.py"
REAL_MAP = CLONE / "packaging" / "windows" / "notices_map.csv"
S6_LIST = Path(__file__).resolve().parent / "fixtures" / "notices" / "s6_binaries.txt"
PINS = CLONE / "requirements-windows.txt"
HEADER = ["pattern", "component", "license", "notices", "source"]
SOURCE_REF = re.compile(r"https?://\S+")
# S8 T-5: the tag or commit sits in the URL path: after `/` or `=`, before `/`, the end,
# `.tar` or `.zip`; a license file name such as `lgpl-3.0.txt` does not count.
TAG_OR_COMMIT = re.compile(r"(/|=)(v?\d+(\.\d+)+(-\d+)?|[0-9a-f]{7,40})(/|$|\.tar|\.zip)")
# S8 T-4: a catch-all pattern: after an optional `_internal/`, it opens with `*` and holds no `/`.
CATCH_ALL = re.compile(r"^(_internal/)?\*[^/]*$")
# P-S11-1: the fixture list is the 315-file bundle of `[9.1b1] fix 4` (82 binaries under
# `_internal`; no Universal CRT; MEASURED S11, S11c rebuild).
LIST_LINES = 82

# Plan TP-9.2 notices paragraph, as the freeze carries them (SQLite: no `_sqlite3.pyd` and
# no `sqlite3.dll` in the list, so no row is required). S8 T-4 adds Universal CRT, libmpdec and
# Zstandard; the `Universal CRT` row matches no binary of the 315-file bundle (P-S11-1).
REQUIRED = {
    "CPython": r"\bcpython\b", "OpenSSL": r"\bopenssl\b", "libffi": r"\blibffi\b",
    "bzip2": r"\bbzip2\b", "liblzma": r"\bliblzma\b", "expat": r"\bexpat\b",
    "zlib": r"\bzlib\b", "MSVC runtime": r"\bmsvc\b", "Qt": r"^qt\b", "PySide6": r"\bpyside6\b",
    "shiboken6": r"\bshiboken6\b", "Mesa": r"\bmesa\b", "Pillow": r"\bpillow\b",
    "libxml2": r"\blibxml2\b", "libxslt": r"\blibxslt\b", "certifi": r"\bcertifi\b",
    "charset_normalizer": r"\bcharset_normalizer\b", "pyexiv2": r"\bpyexiv2\b",
    "exiv2": r"(^|[^y])exiv2\b", "brotli": r"\bbrotli\b", "ImageMagick": r"\bimagemagick\b",
    "Inno Setup": r"\binno setup\b", "Variety": r"^variety\b", "cacerts": r"\bcacerts\.txt\b",
    "bootloader": r"\bbootloader\b", "Universal CRT": r"\bucrt\b|universal crt",
    "libmpdec": r"\blibmpdec\b", "Zstandard": r"\bzstandard\b",
}
# S14 REBIND (FIX-S14-3, `[9.2a] fix 2`; S13f FC9-1..FC9-5, FC9-8; P-S15-1): component regex →
# regexes over the notice file names its rows carry, and → license tokens its rows hold.
REQUIRED_NOTICES = {
    r"(^|[^y])exiv2\b": [r"zlib", r"xmp", r"inih"],
    r"\blxml\b": [r"elementtree", r"cpython_LICENSE"],
    r"\bmesa\b": [r"llvm"],
    r"^qt\b": [r"qt_third_party"],
}
REQUIRED_LICENSE = {
    r"(^|[^y])exiv2\b": ["Zlib"],
    r"\blxml\b": ["PSF-2.0"],
    r"\bmesa\b": ["NCSA"],
    r"\bbootloader\b": ["Apache-2.0"],
    r"\bimagemagick\b": ["LGPL-2.0", "MPL-1.1"],
}
NO_SUFFIX = (r"\bimagemagick\b", r"\blxml\b")  # license fields with no -or-later, no -only
LIBICONV_URL = re.compile(r"https?://\S*libiconv-\d+(\.\d+)+\.tar\.gz")


def _has_tag(source):
    """True when a URL in `source` holds a tag or commit in its path (S8 T-5)."""
    return any(TAG_OR_COMMIT.search(url) for url in SOURCE_REF.findall(source))


def _catch_all(rows):
    """Patterns of `rows` that are catch-alls (S8 T-4)."""
    return [r["pattern"] for r in rows if CATCH_ALL.match(r["pattern"])]

FIX_ROWS = [
    ["_internal/python3*.dll", "CPython 3.14.10", "PSF-2.0", "notices/psf.txt",
     "https://github.com/python/cpython/tree/v3.14.10"],
    ["_internal/PySide6/Qt6*.dll", "Qt 6.12.1", "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",
     "notices/lgpl.txt", "https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.12.1"],
    ["_internal/pyexiv2/lib/*", "exiv2 0.28.9", "GPL-2.0-or-later", "notices/exiv2.txt",
     "https://github.com/Exiv2/exiv2/tree/v0.28.9"],
    ["imagemagick/*", "ImageMagick 7.1.2-36", "ImageMagick",
     "bundle:imagemagick/LICENSE.txt;bundle:imagemagick/NOTICE.txt",
     "imagemagick/NOTICE.txt"],
    ["[Vv]ariety*.exe", "PyInstaller bootloader 6.22.3",
     "GPL-2.0-or-later WITH Bootloader-exception", "notices/bootloader.txt",
     "https://github.com/pyinstaller/pyinstaller/tree/v6.22.3/bootloader"],
]
NOTICE_TEXT = {"psf.txt": "PSF LICENSE AGREEMENT fixture", "lgpl.txt": "GNU LESSER fixture",
               "exiv2.txt": "exiv2 GPL fixture", "bootloader.txt": "bootloader exception fixture"}


def _load():
    spec = importlib.util.spec_from_file_location("notices_map_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


def _norm(name):
    return re.sub(r"[-_.]+", "_", name).lower()


@pytest.fixture
def rig(tmp_path, capsys):
    """(module, paths dict, run) with run() -> (rc, stdout); a fixture bundle, list and map."""
    nm = _load()
    bundle = tmp_path / "dist" / "Variety"
    for rel in ("Variety.exe", "variety-cli.exe", "_internal/python314.dll",
                "_internal/python3.dll", "_internal/PySide6/Qt6Core.dll",
                "_internal/PySide6/Qt6Gui.dll", "_internal/pyexiv2/lib/exiv2.dll",
                "_internal/pyexiv2/lib/exiv2api.pyd", "imagemagick/magick.exe",
                "imagemagick/CORE_RL_MagickCore_.dll"):
        _write(bundle / rel, "bin")
    _write(bundle / "imagemagick/LICENSE.txt", "ImageMagick License fixture")
    _write(bundle / "imagemagick/NOTICE.txt", "ImageMagick NOTICE fixture")
    lst = tmp_path / "binaries.txt"
    _write(lst, "".join("%s\t3\t%s\n" % (p, "0" * 64) for p in (
        "PySide6/Qt6Core.dll", "PySide6/Qt6Gui.dll", "pyexiv2/lib/exiv2.dll",
        "pyexiv2/lib/exiv2api.pyd", "python3.dll", "python314.dll")))
    mapdir = tmp_path / "map"
    for name, text in NOTICE_TEXT.items():
        _write(mapdir / "notices" / name, text)
    with open(mapdir / "notices_map.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(FIX_ROWS)
    out = bundle / "THIRD_PARTY_NOTICES.txt"
    paths = {"bundle": bundle, "list": lst, "map": mapdir / "notices_map.csv", "out": out,
             "mapdir": mapdir}

    def run():
        rc = nm.main(["--list", str(lst), "--map", str(paths["map"]), "--bundle", str(bundle),
                      "--out", str(out)])
        return rc, capsys.readouterr().out

    return nm, paths, run


def _sections(text):
    """{component: section text} from `=== <component> ===` headers."""
    parts = re.split(r"^=== (.+?) ===\s*$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def test_ntc01_zero(rig):
    """[zero] every binary mapped, every notice present → exit 0, the notices file written
    with one section per row and each notice text."""
    _nm, p, run = rig
    rc, out = run()
    assert rc == 0, out
    assert "unmapped:" not in out and "notice missing:" not in out, out
    text = p["out"].read_text(encoding="utf-8")
    sections = _sections(text)
    for row in FIX_ROWS:
        assert row[1] in sections, (row[1], list(sections))
        assert row[2] in sections[row[1]], row[1]
    for body in list(NOTICE_TEXT.values()) + ["ImageMagick License fixture",
                                               "ImageMagick NOTICE fixture"]:
        assert body in text, body


def test_ntc01_unmapped(rig):
    r"""[unmapped] planted `_internal\foo.dll` in the list → exit 1 naming it; no file written."""
    _nm, p, run = rig
    with open(p["list"], "a", encoding="utf-8") as f:
        f.write("foo.dll\t3\t%s\n" % ("0" * 64))
    rc, out = run()
    assert rc == 1, out
    assert "unmapped: _internal/foo.dll" in out, out
    assert not p["out"].exists()


def test_ntc01_notice_missing(rig):
    """[notice_missing] a row whose notice file is absent → exit 1 naming it."""
    _nm, p, run = rig
    (p["mapdir"] / "notices" / "exiv2.txt").unlink()
    rc, out = run()
    assert rc == 1, out
    assert re.search(r"^notice missing: exiv2 0\.28\.9: notices/exiv2\.txt$", out, re.M), out
    assert not p["out"].exists()


def test_ntc01_components():
    """[components] the real map: a row for each component of the plan list, one per pin of
    `requirements-windows.txt`, the bootloader row on both exes; every line of the fixture list
    (82, P-S11-1) mapped; every non-bundle notice file present; no catch-all pattern (S8 T-4;
    known-bad in the node: a planted final `*` or `_internal/*.dll` row is caught, a pattern
    holding `/` after `*` is not). REBIND S14 (FIX-S14-3; P-S15-1): the rows of each
    `REQUIRED_NOTICES` component carry a notice file per name regex, the rows of each
    `REQUIRED_LICENSE` component hold each token, and the ImageMagick and lxml license fields
    hold no `-or-later` and no `-only`."""
    nm = _load()
    rows = nm.read_map(REAL_MAP)
    comps = [r["component"] for r in rows]
    missing = [k for k, rx in REQUIRED.items()
               if not any(re.search(rx, c, re.I) for c in comps)]
    assert missing == [], missing
    pins = [line.split("==")[0].strip() for line in PINS.read_text(encoding="utf-8").splitlines()
            if "==" in line and not line.lstrip().startswith("#")]
    assert len(pins) == 17, pins
    unpinned = [pin for pin in pins if not any(_norm(pin) in _norm(c) for c in comps)]
    assert unpinned == [], unpinned
    mapping, unmapped = nm.map_binaries(nm.list_paths(S6_LIST), rows)
    assert unmapped == [], unmapped
    assert len(mapping) == LIST_LINES, len(mapping)
    assert _catch_all(rows) == [], _catch_all(rows)
    assert _catch_all(rows + [{"pattern": "*"}, {"pattern": "_internal/*.dll"}]) == [
        "*", "_internal/*.dll"]
    assert _catch_all([{"pattern": "_internal/*/MSVCP140*.dll"}]) == []
    exes, unmapped = nm.map_binaries(["Variety.exe", "variety-cli.exe"], rows)
    assert unmapped == [], unmapped
    for exe, row in exes.items():
        assert "bootloader" in row["component"].lower(), (exe, row)
        assert "GPL-2.0-or-later" in row["license"], (exe, row)
    absent = [(r["component"], e) for r in rows for e in r["notices"].split(";")
              if e and not e.startswith("bundle:") and not (REAL_MAP.parent / e).is_file()]
    assert absent == [], absent

    def rows_of(rx):
        found = [r for r in rows if re.search(rx, r["component"], re.I)]
        assert found, rx
        return found

    lacking = [(r["component"], n) for rx, names in REQUIRED_NOTICES.items()
               for r in rows_of(rx) for n in names
               if not any(re.search(n, e.rsplit("/", 1)[-1], re.I)
                          for e in r["notices"].split(";"))]
    assert lacking == [], lacking
    tokens = [(r["component"], t) for rx, want in REQUIRED_LICENSE.items()
              for r in rows_of(rx) for t in want
              if not re.search(r"(^|[\s(])%s($|[\s)])" % re.escape(t), r["license"])]
    assert tokens == [], tokens
    suffixed = [r["component"] for rx in NO_SUFFIX for r in rows_of(rx)
                if re.search(r"-only|-or-later", r["license"])]
    assert suffixed == [], suffixed


def test_ntc01_fc27(rig):
    """[fc27] the Qt section of the written file holds the replaceability statement."""
    nm, p, run = rig
    rc, out = run()
    assert rc == 0, out
    assert "replace" in nm.FC27_STATEMENT.lower(), nm.FC27_STATEMENT
    sections = _sections(p["out"].read_text(encoding="utf-8"))
    assert nm.FC27_STATEMENT in sections["Qt 6.12.1"]
    assert nm.FC27_STATEMENT not in sections["CPython 3.14.10"]


def test_ntc01_source_offer(rig):
    """[source_offer] each GPL or LGPL row of the real map has a source URL with a tag or a
    7-to-40-hex commit in the URL path (S8 T-5; known-bad in the node: the LGPL text URL
    `https://www.gnu.org/licenses/lgpl-3.0.txt` has no tag); the written section lists each GPL
    row's source and holds `[Q-30]`. REBIND S14 (FC9-6, FC9-11; P-S15-2): with the real lxml
    row added to the fixture map, the section lists that row, holds a versioned libiconv
    `.tar.gz` URL and holds no "exact tag or commit"."""
    nm, p, run = rig
    bad = [(r["component"], r["source"]) for r in nm.read_map(REAL_MAP) if "GPL" in r["license"]
           and not _has_tag(r["source"])]
    assert bad == [], bad
    assert not _has_tag("https://www.gnu.org/licenses/lgpl-3.0.txt")
    assert _has_tag("https://github.com/Exiv2/exiv2/tree/v0.28.9")
    # S14 REBIND (FC9-6, FC9-11; P-S15-2): the real lxml row joins the fixture map
    lxml = next(r for r in nm.read_map(REAL_MAP) if r["component"].startswith("lxml"))
    with open(p["map"], "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["_internal/lxml/*", lxml["component"], lxml["license"],
                                "notices/psf.txt", lxml["source"]])
    rc, out = run()
    assert rc == 0, out
    offer = _sections(p["out"].read_text(encoding="utf-8")).get("Source offer")
    assert offer is not None, "no Source offer section"
    assert "[Q-30]" in offer
    assert "exact tag or commit" not in offer, offer
    assert "%s: %s" % (lxml["component"], lxml["source"]) in offer
    assert LIBICONV_URL.search(offer), offer
    for row in FIX_ROWS:
        line = "%s: %s" % (row[1], row[4])
        assert (line in offer) == ("GPL" in row[2]), line


def test_ntc01_row_conflict(rig):
    """[row_conflict] (S14 FIX-S14-2, R-1) a second row of `Qt 6.12.1` whose `notices` differ
    from the first row's → exit 1, the line `row conflict: Qt 6.12.1: notices`, no line for
    `license` or `source` (equal), out file absent. The real map → `row_conflicts` empty.
    Known-bad: at `3de38f1` the map renders the first row and exits 0."""
    nm, p, run = rig
    _write(p["mapdir"] / "notices" / "other.txt", "other fixture")
    with open(p["map"], "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["_internal/PySide6/plugins/*", "Qt 6.12.1",
                                FIX_ROWS[1][2], "notices/other.txt", FIX_ROWS[1][4]])
    rc, out = run()
    assert rc == 1, out
    assert re.search(r"^row conflict: Qt 6\.12\.1: notices$", out, re.M), out
    assert "row conflict: Qt 6.12.1: license" not in out, out
    assert "row conflict: Qt 6.12.1: source" not in out, out
    assert not p["out"].exists()
    assert nm.row_conflicts(nm.read_map(REAL_MAP)) == []
