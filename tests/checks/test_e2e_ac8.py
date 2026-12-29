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

r"""The Wallhaven download mode of `scripts/win/e2e_installed.py` (`--ac8
[--ac8-source unsplash]`) with the clock and the files replaced. No network, no install, no
process.

Interface (the docstring of `tests/checks/test_e2e_installed.py` holds the rest):
- `ac8_folder(run_id)` = `LOG_ROOT / <run_id> / "ac8_downloaded"`, `LOG_ROOT` by default
  `<clone>\build\e2e` (`--log-root` moves it; a log root inside OneDrive keeps the held-file
  case of A-03).
- `ac8_profile(profile, run_id, *, source="wallhaven") -> Path`: `seed_profile(profile)`, then
  the conf gets `download_folder = <ac8_folder(run_id)>`, the folder source disabled, and one
  enabled downloader source: `True|wallhaven|nature` (`Options.parse_source`
  splits `enabled|type|location`, `variety/Options.py:633-637`; type `wallhaven`,
  `variety/plugins/builtin/downloaders/WallhavenSource.py:45-46`), or with
  `source="unsplash"` the line `True|unsplash|<description>` (type `unsplash`,
  `variety/plugins/builtin/downloaders/UnsplashDownloader.py:50-51`) and no enabled Wallhaven
  source. `internet_enabled = True` in this profile only (the seeded e2e profile has it
  False; the downloader runs only with it on,
  `variety/core/engine.py:1005-1006`). No key twice.
- `wait_download(folder, *, now=time.monotonic, sleep=time.sleep, limit_s=180, poll_s=5)` →
  entry A-01: PASS naming the first file under `folder` (the downloader writes into a
  subfolder named by its source, `variety/plugins/downloaders/Downloader.py:52-55`) for which
  `Util.is_image(path, check_contents=True)` is true; FAIL at the limit.
- `scan_log(text)` → entry A-03: FAIL when a line holds `PermissionError`, `WinError 5` or
  `WinError 32`, with `held-file lines` and the first such line in `found`; else PASS.
- `ac8_net(lines)` → entry `NET`: the host of every URL in the log's fetch
  lines (`network_lines`); PASS when each host is in `AC8_HOSTS` (`wallhaven.cc`,
  `w.wallhaven.cc`) or is `SERVER_OPTIONS_HOST` (`raw.githubusercontent.com`, the
  server-options GET with internet on, recorded); FAIL naming any other host (a stop).
"""

import importlib.util
import shutil
from pathlib import Path

import pytest
from configobj import ConfigObj

CLONE = Path(__file__).resolve().parents[2]
SCRIPT = CLONE / "scripts" / "win" / "e2e_installed.py"
FIXTURES = CLONE / "tests" / "fixtures"


def _load():
    spec = importlib.util.spec_from_file_location("e2e_ac8_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def e2e(monkeypatch):
    module = _load()
    monkeypatch.setattr(module, "write_source_name", lambda path, name: None)
    return module


def _sources(profile):
    cfg = ConfigObj(str(profile / "variety.conf"), encoding="utf8", raise_errors=True)
    return cfg, [v.split("|", 2) for v in cfg["sources"].values()]


def test_profile_wallhaven(e2e, tmp_path):
    """[profile_wallhaven] one enabled source, `wallhaven|nature`; the folder source off;
    `download_folder` = `<LOG_ROOT>\\<run id>\\ac8_downloaded`, `LOG_ROOT` by default
    `build\\e2e` in the clone; `internet_enabled = True` once (`raise_errors` refuses a key
    twice)."""
    folder = CLONE / "build" / "e2e" / "R99" / "ac8_downloaded"
    assert e2e.LOG_ROOT == CLONE / "build" / "e2e"
    assert e2e.ac8_folder("R99") == folder
    profile = e2e.ac8_profile(tmp_path / "p", "R99")
    cfg, sources = _sources(profile)
    assert cfg["download_folder"] == str(folder)
    assert cfg["internet_enabled"] == "True"
    assert [s for s in sources if s[0] == "True"] == [["True", "wallhaven", "nature"]]
    assert [s for s in sources if s[1] == "folder"] == [
        ["False", "folder", str(profile / "images")]]
    assert not folder.exists()


def test_wait_download(e2e, tmp_path):
    """[wait_download] fake clock: nothing, or only a non-image `.jpg`, in 180 s → A-01 FAIL
    at the limit; a real image → PASS naming it."""
    folder = tmp_path / "dl"
    folder.mkdir()
    clock = {"t": 0.0}

    def sleep(s):
        clock["t"] += s

    found = e2e.wait_download(folder, now=lambda: clock["t"], sleep=sleep)
    assert found["id"] == "A-01" and found["verdict"] == "FAIL" and clock["t"] >= 180
    (folder / "junk.jpg").write_bytes(b"not an image")
    clock["t"] = 0.0
    found = e2e.wait_download(folder, now=lambda: clock["t"], sleep=sleep)
    assert found["verdict"] == "FAIL"
    shutil.copyfile(FIXTURES / "wp_a.jpg", folder / "wallhaven-x.jpg")
    clock["t"] = 0.0
    found = e2e.wait_download(folder, now=lambda: clock["t"], sleep=sleep)
    assert found["verdict"] == "PASS" and "wallhaven-x.jpg" in found["found"]
    assert clock["t"] < 180


def test_log_scan(e2e):
    """[log_scan] a `PermissionError: [WinError 32]` at an `os.rename`, or a `WinError 5`
    line → A-03 FAIL naming the held-file lines; a clean log → PASS."""
    held = ("ERROR: 2026-12-27 10:00:00,000: download_one() 'Could not download'\n"
            "Traceback (most recent call last):\n"
            "  File \"DefaultDownloader.py\", line 268, in save_locally\n"
            "    os.rename(local_filepath_partial, local_filepath)\n"
            "PermissionError: [WinError 32] The process cannot access the file because it is "
            "being used by another process\n")
    found = e2e.scan_log(held)
    assert found["id"] == "A-03" and found["verdict"] == "FAIL"
    assert "held-file lines" in found["found"] and "WinError 32" in found["found"]
    found = e2e.scan_log("INFO: x\nOSError: [WinError 5] Access is denied\n")
    assert found["verdict"] == "FAIL" and "held-file lines" in found["found"]
    clean = "INFO: 2026-12-27 10:00:00,000: _run_host() 'headless: profile p'\n"
    assert e2e.scan_log(clean)["verdict"] == "PASS"


def test_fallback(e2e, tmp_path):
    """[fallback] `source="unsplash"` writes one enabled `unsplash` source and no enabled
    Wallhaven source (`--ac8-source unsplash`)."""
    profile = e2e.ac8_profile(tmp_path / "p", "R99", source="unsplash")
    _cfg, sources = _sources(profile)
    enabled = [s for s in sources if s[0] == "True"]
    assert len(enabled) == 1 and enabled[0][1] == "unsplash", enabled
    assert not [s for s in enabled if s[1] == "wallhaven"]


def test_net_hosts(e2e):
    """[net_hosts] fetch lines naming `raw.githubusercontent.com`, `wallhaven.cc` and
    `w.wallhaven.cc` → NET PASS with the server-options host recorded; one more line naming
    another host → NET FAIL naming that host; a plugin-info URL of a `load()` line is not a
    fetch line and names no host."""
    assert e2e.AC8_HOSTS == ("wallhaven.cc", "w.wallhaven.cc")
    assert e2e.SERVER_OPTIONS_HOST == "raw.githubusercontent.com"
    lines = [
        "INFO: 2026-12-27 10:00:20,000: server_options_thread() 'Fetching server options from "
        "https://raw.githubusercontent.com/varietywalls/variety/refs/heads/master/serverside/"
        "variety_server_options.json'",
        "INFO: 2026-12-27 10:00:01,000: fill_queue() 'Filling Wallhaven queue from "
        "https://wallhaven.cc/api/v1/search?q=nature'",
        "INFO: 2026-12-27 10:00:03,000: save_locally() 'Downloading "
        "https://w.wallhaven.cc/full/ab/wallhaven-abcdef.jpg'",
        "INFO: 2026-12-27 10:00:00,000: load() 'Loaded plugin https://example.net/info'",
    ]
    found = e2e.ac8_net(lines)
    assert found["id"] == "NET" and found["verdict"] == "PASS", found
    assert "raw.githubusercontent.com" in found["found"]
    assert "example.net" not in found["found"]
    found = e2e.ac8_net(lines + ["INFO: x: fetch() 'Fetching https://example.org/a.jpg'"])
    assert found["verdict"] == "FAIL" and "example.org" in found["found"], found
