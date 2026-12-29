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

r"""LCK-01: the license detector `scripts/checks/license_check.py`.

Interface:
- `license_check.classify(meta) -> (field, expression, verdict)` for one distribution's
  metadata (`importlib.metadata` `PackageMetadata` or an `email.message.Message`; read with
  `get`/`get_all`). `field` is the first non-empty of `License-Expression`, `License`,
  `Classifier` (a `License ::` classifier); `expression` the SPDX expression it maps to;
  `verdict` `free`, `non-free` or `unknown`.
- Accepted: SPDX expressions over MIT, MIT-CMU, BSD-2-Clause, BSD-3-Clause, Apache-2.0,
  PSF-2.0, MPL-2.0, LGPL-3.0-only, GPL-2.0-only, GPL-3.0-only, GPL-2.0-or-later,
  GPL-3.0-or-later joined with OR and AND; aliases `MIT License` → MIT, `GPLv3` →
  GPL-3.0-only; `License :: OSI Approved :: <name>` through a table in the script.
  `Proprietary` or `License :: Other/Proprietary License` → `non-free`; else `unknown`.
- `license_check.main(argv) -> int` for `[--all] [--site DIR]`. Scope: without `--site`, the
  17 pins of `requirements-windows.txt` read from the running interpreter; with `--site DIR`,
  every distribution under DIR (`importlib.metadata.distributions(path=[DIR])`); `--all`,
  every distribution, report only (exit 0). One line per distribution
  `<name> <version> | <field> | <expression> | <verdict>`; exit 1 when any verdict is
  `non-free` or `unknown`, with a line `FAIL: <name>: <verdict>`.
"""

import email
import importlib.util
import subprocess
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "checks" / "license_check.py"


def _load():
    spec = importlib.util.spec_from_file_location("license_check_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _meta(*lines):
    return email.message_from_string("Metadata-Version: 2.4\nName: fx\nVersion: 1.0\n"
                                     + "".join(ln + "\n" for ln in lines))


def _site(root, name, *lines):
    """A fixture site holding one `<name>-1.0.dist-info` with METADATA."""
    info = root / ("%s-1.0.dist-info" % name)
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.4\nName: %s\nVersion: 1.0\n%s"
                                   % (name, "".join(ln + "\n" for ln in lines)),
                                   encoding="utf-8")
    return root


def _dist_lines(out):
    return [ln for ln in out.splitlines() if ln.count(" | ") == 3]


def test_lck01_expr_first():
    """[expr_first] License-Expression wins over License and the classifier."""
    lc = _load()
    meta = _meta("License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only",
                 "License: Proprietary",
                 "Classifier: License :: Other/Proprietary License")
    assert lc.classify(meta) == ("License-Expression",
                                 "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only", "free")


def test_lck01_license_second():
    """[license_second] pyexiv2 shape: `License: GPLv3` and a GPL v3 classifier → License,
    GPL-3.0-only, free."""
    lc = _load()
    meta = _meta("License: GPLv3",
                 "Classifier: License :: OSI Approved :: GNU General Public License v3 (GPLv3)")
    assert lc.classify(meta) == ("License", "GPL-3.0-only", "free")


def test_lck01_classifier_third():
    """[classifier_third] setuptools-gettext shape: no License-Expression, no License, an OSI
    classifier → Classifier, mapped expression, free."""
    lc = _load()
    meta = _meta("Classifier: Programming Language :: Python :: 3",
                 "Classifier: License :: OSI Approved :: GNU General Public License v2 or later"
                 " (GPLv2+)")
    assert lc.classify(meta) == ("Classifier", "GPL-2.0-or-later", "free")


def test_lck01_mit_text():
    """[mit_text] beautifulsoup4 shape: `License: MIT License` → MIT, free."""
    lc = _load()
    assert lc.classify(_meta("License: MIT License")) == ("License", "MIT", "free")


def test_lck01_proprietary(tmp_path, capsys):
    """[proprietary] planted `License: Proprietary` dist-info in a fixture site → exit 1 naming
    the distribution (known-bad)."""
    lc = _load()
    site = _site(tmp_path / "site", "fx_closed", "License: Proprietary")
    _site(site, "fx_open", "License-Expression: MIT")
    rc = lc.main(["--site", str(site)])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert any(ln.startswith("FAIL: ") and "fx_closed" in ln and "non-free" in ln
               for ln in out.splitlines()), out
    assert len(_dist_lines(out)) == 2, out


def test_lck01_unknown(tmp_path, capsys):
    """[unknown] a License text outside the accepted set → exit 1, verdict unknown."""
    lc = _load()
    site = _site(tmp_path / "site", "fx_odd", "License: Do What You Like 0.1")
    rc = lc.main(["--site", str(site)])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert any(ln.startswith("FAIL: ") and "fx_odd" in ln and "unknown" in ln
               for ln in out.splitlines()), out


def test_lck01_venv(capsys):
    """[venv] the real interpreter, default scope → exit 0, 17 distribution lines, each free."""
    lc = _load()
    rc = lc.main([])
    out = capsys.readouterr().out
    lines = _dist_lines(out)
    assert rc == 0 and len(lines) == 17, out
    assert all(ln.endswith("| free") for ln in lines), lines


def test_lck01_no_subprocess(monkeypatch, capsys):
    """[no_subprocess] `subprocess.run` and `subprocess.Popen` replaced by raisers → exit 0. The
    script loads after the patch, so a module-level `from subprocess import run` binds the
    raiser."""

    def raiser(*a, **k):
        raise AssertionError("license_check started a process: %r" % (a,))

    monkeypatch.setattr(subprocess, "run", raiser)
    monkeypatch.setattr(subprocess, "Popen", raiser)
    lc = _load()
    rc = lc.main([])
    out = capsys.readouterr().out
    assert rc == 0 and len(_dist_lines(out)) == 17, out
