### BEGIN LICENSE
# Copyright (c) 2026, Variety for Windows contributors
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License version 3, as published
# by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranties of
# MERCHANTABILITY, SATISFACTORY QUALITY, or FITNESS FOR A PARTICULAR
# PURPOSE.  See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with this program.  If not, see <http://www.gnu.org/licenses/>.
### END LICENSE

r"""NTC-01: the notices map `scripts/checks/notices_map.py` and `packaging/windows/notices_map.csv`.
Every binary of the frozen bundle maps to a component, its license and its notice files.

Interface under test:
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
  The bootloader and ImageMagick rows match these binaries.
- Failure lines: `unmapped: <path>` and `notice missing: <component>: <entry>`; exit 1 and
  `--out` not written. Exit 0: `--out` written, UTF-8: one section per row (rows that
  share a component share one section, in first-row order), opened by the
  line `=== <component> ===`, holding the license expression and the text of each notice
  file; the section of each row whose component starts with `Qt` holds `FC27_STATEMENT`;
  last, the section `=== Source code ===` with the source text, the release URL and one
  line `<component>: <source>` per row whose license expression holds `GPL` (LGPL included).
- `notices_map.FC27_STATEMENT`: the replaceability statement (the Qt DLLs are separate,
  unmodified files the user may replace).
- `notices_map.row_conflicts(rows) -> [str]`: for each component with several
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
# The tag or commit sits in the URL path: after `/` or `=`, before `/`, the end,
# `.tar` or `.zip`; a license file name such as `lgpl-3.0.txt` does not count.
TAG_OR_COMMIT = re.compile(r"(/|=)(v?\d+(\.\d+)+(-\d+)?|[0-9a-f]{7,40})(/|$|\.tar|\.zip)")
# A catch-all pattern: after an optional `_internal/`, it opens with `*` and holds no `/`.
CATCH_ALL = re.compile(r"^(_internal/)?\*[^/]*$")
# The fixture list is a 315-file bundle: 82 binaries under `_internal`, no Universal CRT.
LIST_LINES = 82

# Components the frozen bundle carries (SQLite: no `_sqlite3.pyd` and no `sqlite3.dll` in the
# list, so no row is required). The `Universal CRT` row matches no binary of the 315-file
# bundle.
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
# Component regex → regexes over the notice file names its rows carry, and → license tokens
# its rows hold.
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


def _has_tag(source):
    """True when a URL in `source` holds a tag or commit in its path."""
    return any(TAG_OR_COMMIT.search(url) for url in SOURCE_REF.findall(source))


def _catch_all(rows):
    """Patterns of `rows` that are catch-alls."""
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
    """[components] the real map: a row for each component of `REQUIRED`, one per pin of
    `requirements-windows.txt`, the bootloader row on both exes; every line of the fixture list
    (82) mapped; every non-bundle notice file present; no catch-all pattern (known-bad in
    the node: a planted final `*` or `_internal/*.dll` row is caught, a pattern
    holding `/` after `*` is not). The rows of each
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


SOURCE_TEXT = (
    "Each component above that is licensed under the GNU General Public License (GPL) or the "
    "GNU Lesser General Public License (LGPL) is offered with its Corresponding Source. The "
    "Corresponding Source of each one is available for copying at no charge from the locations "
    "below, for as long as this release is offered. Each file named as a \"release asset\" is "
    "attached to the GitHub release that offers this installer, at the \"Source archives\" "
    "address. The ImageMagick line also names the source archives of all its delegate "
    "libraries and of its Windows build tools. The exiv2 and lxml lines also name the source "
    "archives of the libraries built into them. The certifi and httplib2 certificate "
    "lines name where to obtain the source of the components under the Mozilla Public License "
    "2.0.")
RELEASE_URL = "https://github.com/Shootquinn/variety/releases/tag/phase4-gate"
VARIETY_LINE = "Variety (this program): https://github.com/Shootquinn/variety/tree/phase4-gate"
VARIETY_TREE = re.compile(r"/tree/phase\d+-gate$")
ASSET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(tar\.gz|tar\.xz|tar\.bz2|zip)$")
RELEASE_ASSETS = re.compile(r"release assets?: ([^;]+)$")
LIBICONV_NAME = re.compile(r"libiconv-\d+(\.\d+)+\.tar\.gz")
MARKER = re.compile(r"\[Q-\d+[a-z]?\]")
PLANTED = "[Q-%d]" % 30


def _asset_names(source):
    """The names after `release asset:` or `release assets:` at the end of a source field."""
    m = RELEASE_ASSETS.search(source)
    return [] if m is None else [n.strip() for n in m.group(1).split(", ")]


def _source_problem(row):
    """None when a GPL or LGPL map row's source field meets the source rule, else a reason.
    The Variety row names the fork tree at a `phase<n>-gate` tag and no release asset; every
    other row names a URL with a tag or commit in its path and one or more release assets."""
    urls = [u.rstrip(";,") for u in SOURCE_REF.findall(row["source"])]
    names = _asset_names(row["source"])
    if row["component"].startswith("Variety"):
        if not any(VARIETY_TREE.search(u) for u in urls):
            return "no phase gate tree URL"
        return "names a release asset" if names else None
    if not any(TAG_OR_COMMIT.search(u) for u in urls):
        return "no tag or commit"
    if not names:
        return "no release asset"
    bad = [n for n in names if not ASSET_NAME.match(n)]
    return "asset name %s" % bad if bad else None


def _written_problems(text):
    """Reasons the written notices file breaks the source-section rules; [] when none."""
    problems = []
    marker = MARKER.search(text)
    if marker:
        problems.append("holds %s" % marker.group(0))
    if "written offer" in text.lower():
        problems.append("holds a written offer")
    if "=== Source offer ===" in text:
        problems.append("holds a Source offer section")
    if "=== Source code ===" not in text:
        problems.append("no Source code section")
    return problems


def test_ntc01_source_offer(rig):
    """[source_offer] each GPL or LGPL row of the real map meets the source rule (the Variety
    row: the fork tree at a `phase<n>-gate` tag, no release asset; every other row: a tag or
    commit in the URL path and release asset names of archive form). With the real Variety
    and lxml rows added to the fixture map, the written file holds no former marker, no
    written offer and no `Source offer` section; its `Source code` section opens with
    `SOURCE_TEXT` and the release URL, lists the lxml row with a versioned libiconv archive,
    lists each fixture row exactly when its license holds `GPL`, and ends with the Variety
    line. Known-bads in the node: the tag regex refuses `tree/phase4-gate`; that URL passes
    only for the Variety row; a row with no release asset fails; a planted marker fails."""
    nm, p, run = rig
    problems = []
    real = nm.read_map(REAL_MAP)
    problems += ["map %s: %s: %s" % (r["component"], _source_problem(r), r["source"])
                 for r in real if "GPL" in r["license"] and _source_problem(r)]
    # known-bads of the rule
    assert not _has_tag("https://github.com/Shootquinn/variety/tree/phase4-gate")
    gate = "https://github.com/Shootquinn/variety/tree/phase4-gate"
    assert _source_problem({"component": "Variety (this program)", "source": gate}) is None
    assert _source_problem({"component": "Other 1.0",
                            "source": gate + "; release asset: other-1.0.tar.gz"})
    assert _source_problem({"component": "exiv2 0.28.9",
                            "source": "https://github.com/Exiv2/exiv2/tree/v0.28.9"}) \
        == "no release asset"
    assert _source_problem({"component": "exiv2 0.28.9",
                            "source": "https://github.com/Exiv2/exiv2/tree/v0.28.9; "
                                      "release asset: exiv2-0.28.9-Source.tar.gz"}) is None
    variety = next(r for r in real if r["component"].startswith("Variety"))
    lxml = next(r for r in real if r["component"].startswith("lxml"))
    certifi = next(r for r in real if r["component"].startswith("certifi"))
    with open(p["map"], "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["_internal/lxml/*", lxml["component"], lxml["license"],
                         "notices/psf.txt", lxml["source"]])
        writer.writerow(["_internal/certifi/*", certifi["component"], certifi["license"],
                         "notices/psf.txt", certifi["source"]])
        writer.writerow(["_internal/variety/*", variety["component"], variety["license"],
                         "notices/psf.txt", variety["source"]])
    rc, out = run()
    assert rc == 0, out
    text = p["out"].read_text(encoding="utf-8")
    problems += _written_problems(text)
    assert _written_problems(text + "\n" + PLANTED + "\n")
    section = _sections(text).get("Source code")
    if section is not None:
        head = "%s\n\nSource archives: %s\n\n" % (getattr(nm, "SOURCE_TEXT", None), RELEASE_URL)
        if getattr(nm, "SOURCE_TEXT", None) != SOURCE_TEXT:
            problems.append("SOURCE_TEXT differs from the notices wording")
        if not section.lstrip("\n").startswith(head):
            problems.append("section does not open with SOURCE_TEXT and the release URL")
        if "%s: %s" % (lxml["component"], lxml["source"]) not in section:
            problems.append("no lxml line")
        if not LIBICONV_NAME.search(section):
            problems.append("no versioned libiconv archive")
        if "%s: %s" % (certifi["component"], certifi["source"]) not in section:
            problems.append("no MPL-2.0 certifi line")
        for row in FIX_ROWS:
            line = "%s: %s" % (row[1], row[4])
            if (line in section) != ("GPL" in row[2]):
                problems.append("fixture line: %s" % line)
        lines = [ln for ln in section.splitlines() if ln.strip()]
        if not lines or lines[-1] != VARIETY_LINE:
            problems.append("last line is not the Variety line: %r" % (lines[-1:],))
    assert problems == [], "\n".join(problems)


def test_ntc01_row_conflict(rig):
    """[row_conflict] a second row of `Qt 6.12.1` whose `notices` differ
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
