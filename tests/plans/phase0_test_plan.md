# Phase 0 test plan: environment, harness, characterization (Step 1)

## Header

**Thesis.** Phase 0 proves three things before any production line changes (PR-3): the host can build and test Variety on Windows 11 with Python 3.14 (1.1); a strict harness can import upstream under a gi stub without letting the stub fake a result or the network leak into a test (1.2); and the toolkit-free behavior that DR-2 will move is frozen as characterization tests that pass on unmodified upstream at `07dab4c` (1.3, 1.4).

**Scope.** Sub-tasks 1.1-1.4 of the gameplan Step 1 block. Out of scope: any edit under `variety/`, `jumble/`, `variety_lib/`; the flags `--run-network`, `--run-live`, `--run-irreversible`; the capture-and-restore wrapper (4.1).

**Paths.** Relative to the clone `variety/` unless they start with `cr_scratch/`. `py` = `.venv\Scripts\python.exe` once 1.1 has made the venv; before that, `py -3.14`.

**Test classes and markers.** Registered in `pytest.ini` under `--strict-markers`: `network`, `live_windows`, `live_irreversible`, `qt`, `characterization`, `gi_real`, `posix_path`, `legacy_gtk`. Every upstream test carries exactly one class from {`offline`, `network`, `gi_real`, `posix_path`, `legacy_gtk`}; `offline` carries no marker. `gi_real` and `posix_path` are strict xfail. Every test under `tests/characterization/` carries `characterization` (applied by `tests/characterization/conftest.py`, not per test).

**Upstream test universe.** 60 test methods in 18 files (`tests/Test*.py`, `tests/test_lint.py`). The "61" in the gameplan counts `tests/TestDownloader.py:39 def test_download_one_for(test_case, dl)`, a helper, not a test (MEASURED: `grep -cE "^\s+def test"` per file sums to 60; `grep -cE "^def test"` finds the helper). The harness must keep pytest from collecting it (H-13).

**CORE floor (Phase 0), as a formula.**

`FLOOR_P0 = P_1.2 + N_core + N_fix + N_1.3 + N_1.4a + N_1.4b`

- `P_1.2` = CORE passed count at the `[1.2]` commit (upstream `offline` passes + harness cases) = **61**, MEASURED at `[1.2]`, fixed at S7a (22 upstream + 39 harness). Not restated by later commits.
- `N_core` = cases in `tests/harness/test_adapter_core.py` = **4**: A-01 (2, the strict-subject pytester pair, moved from 1.4a by `[1.2] chore: adapter core`; S7a ruling) + A-02 (2, patch layering, S9b F-4; added by `[1.4] chore: shared helpers to adapter core`; orchestrator ruling, N_core 2 → 4).
- `N_1.3` = characterization cases collected and passing at `[1.3]` = **124** (M-04 added at S7a). **Fixed at S7b.**
- `N_1.4` = `N_1.4a + N_1.4b` (split ruled at S3) = **142** (70 + 72). `N_1.4a` = 70 **fixed at S9a**, `N_1.4b` = 72 **fixed at S9b**.
- `N_fix` = tests added by review-fix commits, added by the SWE at the review that accepts them = **5**: 2 at S7a (FIX-1: H-06 setup and teardown cases) + 3 (H-15, SE F-1/F-5 fix `f495f65`; SWE confirms at the integration review). The S7b, S9a and S9b fix commits add cases inside `N_1.3`/`N_1.4a`/`N_1.4b`, not here.
- `FLOOR_P0` = 61 + 4 + 5 + 124 + 70 + 72 = **336**.
- Floors in force: after `[1.2]` **61**; after `[1.2] fix: violation log checked at setup and teardown` (landed first) 61 + 2 = **63**; after `[1.2] chore: adapter core` 63 + 2 = **65**; after the SE F-1/F-5 fix 65 + 3 = **68**; after merging `[1.3]` 68 + 124 = **192**; after merging `[1.4a]` 192 + 70 = **262**; after merging `[1.4b]` 262 + 72 = **334**; after `[1.4] chore: shared helpers to adapter core` 334 + 2 = `FLOOR_P0` = **336**. The sum does not depend on commit order.

**Labels.**
- **RED-B**: code-stage test; fails on baseline before its harness or script exists. The red run must fail for the reason named in the row; a red for another reason is a suite-review FIX.
- **INV**: characterization test; green on unmodified upstream by design. Its evidence that it can fail is the named mutation in its section's known-bad diff.
- **INV-DEFECT**: an INV that records upstream behavior that is wrong on Windows (tagged with the survey item). It is expected to change from Step 4 on through a `DELTAS.md` row; until the Step 3 gate it is frozen like any INV.
- **Source**: VERIFIED (checked against the primary source at write time, 2026-12-02, by the SWE), MEASURED (by the command given), DERIVED (from a read; the named run measures it), UNVERIFIED (not checked; the named spawn settles it).

**Harness rules every Phase 0 test relies on** (specified in TP-1.2, stated here because 1.3-1.4 depend on them):
1. `GiStubCalled` and `NetworkBlocked` derive from `HarnessViolation(BaseException)`, not `Exception`. Reason: upstream catches `Exception` and bare `except:` around gi calls (`Util.read_metadata` :585 falls back to `test.jpg.metadata.json`; `Util.write_metadata` :517 writes that file; `Util.get_xdg_pictures_folder` :849 bare except; `ResizingDisplayModesPlugin._smart_fn` :49 bare except returns "zoom"; `VarietyWindow.process_command` :2565). An `Exception` subclass would be swallowed and the fallback recorded as upstream behavior.
2. Every violation (stub call, blocked connection, strict-subject field miss) is logged when raised. A call-phase wrapper fails any test whose log is non-empty at the end of its call, even if upstream swallowed the exception (bare `except:` catches `BaseException`). Tests that provoke a violation on purpose consume it with the fixture `expect_violation(kind)`.
3. Characterization tests never construct a subject or name a patch target directly; they go through `tests/characterization/_subject.py` (Design Notes, Characterization adapter). Randomness is fixed by `_subject.seed_random(n)` or by giving a single candidate. Paths are absolute; tests do not depend on the working directory.
4. No Phase 0 test writes outside `tmp_path` or modifies a tracked file. Gate check G-7 proves it.

---

## TP-1.1 Environment and Python decision

Script: `scripts/env/check_env.py`, stdlib only, so it runs on the bare host. It runs each check against a **target interpreter** in a subprocess with `-I`.

**Interface (ruling b).**
- `py -3.14 scripts\env\check_env.py --python <target python.exe> [--decisions <json>] [--magick-dir <dir>] [--probe-log <json>] [--json <out>]`
- `py -3.14 scripts\env\check_env.py --python <target> --probe` runs the wheel probe (network; S4 only) and writes the probe log. The checks themselves never touch the network.
- Defaults: `--decisions scripts\env\env_decisions.json`, `--magick-dir vendor\imagemagick`, `--probe-log vendor\_probe\probe.json`.
- Output: one line per check, `CHECK <n> <name>: OK|FAIL <reason>`; exit code = number of FAILs (0 = all OK).
- `scripts/env/env_decisions.json` holds `{"python_version": "3.14.x", "metadata_backend": null}`. It is the machine-readable echo of the DR-18 decision; ER-1 §1 is the canonical record. `metadata_backend` stays `null` until Quinn answers Q-3.

| ID | What is tested | Pass criterion | Evidence | Source | Bare host |
|---|---|---|---|---|---|
| E-1 | The target is the project venv on the recorded Python | target `sys.version_info[:3]` == `python_version` in the decisions file, **and** `sys.prefix != sys.base_prefix`, **and** `sys.prefix` resolves to `<clone>\.venv` | target's printed `sys.version`, `sys.prefix`, `sys.base_prefix` | DR-18; Open Question (a) | FAIL (not a venv) |
| E-2 | Installed distributions are consistent | `<target> -m pip check` exits 0 | pip output | P-2 | OK expected. Failure is proven by planted K2 |
| E-3 | Qt imports, and the meta-package is absent | `import PySide6.QtWidgets` succeeds **and** `importlib.metadata.distribution("PySide6_Addons")` raises `PackageNotFoundError` | import result; distribution lookup | P-5 (depend on Essentials, not the meta-package); survey C9 | FAIL (no PySide6) unless S2 finds it installed globally |
| E-4 | ImageMagick portable is usable and licensed | `<magick-dir>\magick.exe -version` exits 0 and stdout contains `Version: ImageMagick 7.`; `LICENSE` and `NOTICE` exist in `<magick-dir>`. The executable is called by explicit path, never through PATH | stdout first line; file listing | FC-12; imagemagick.org/license §4 (VERIFIED 2026-12-02: "Include a readable copy of attribution notices within a NOTICE text file"). That the archive itself ships files named LICENSE and NOTICE: UNVERIFIED until S4 extracts it | FAIL (dir absent) at S2. Interpreter-independent, so OK on the bare run after S4 |
| E-5 | Test runner present | `import pytest, pytest_timeout` succeeds; versions printed | versions | P-2 | FAIL unless both are installed globally |
| E-6 | Metadata backend works | `metadata_backend` is not null **and** the backend reads `Xmp.variety.sourceName` == `"a"` from `tests/test.jpg` (read-only). pyexiv2: import plus read. exiftool: `vendor\exiftool\exiftool.exe` by path. Pillow XMP: `Image.open(...).getxmp()` (needs `defusedxml`) | value read | Open Question (e); `tests/test.jpg` holds an XMP packet with `variety:sourceName` (MEASURED: `grep -ao "variety:[a-zA-Z]*" tests/test.jpg`) | FAIL ("backend undecided") until Q-3; afterwards FAIL on bare for a pip backend, OK for exiftool (interpreter-independent) |
| E-7 | Wheel probe recorded (ruling a) | the probe log exists and has one entry per package in the probe list with result ∈ {`wheel`, `no-wheel`} and, for `wheel`, the file name. Every **required** package has `wheel`. Required: pyinstaller, setuptools-gettext, winrt-runtime, winrt-Windows.System.UserProfile, winrt-Windows.Storage, and the chosen backend if it is a pip package. **Informational**: nuitka (expected `no-wheel`, FC-28) and the non-chosen backend candidates. A result that differs from the expected column prints `NOTE`, never `FAIL`. The probe records `no-wheel` only when pip says no matching distribution exists **and** `pip index versions pip` against the same index exits 0 with `Available versions:` (index reachable; measured on the first no-matching-distribution of a run and reused while it stays reachable). A no-matching-distribution message with the index unreachable, and any other pip failure (network, index, proxy, timeout), records `error` with pip's detail, which is outside the result set, so E-7 FAILs for that package, informational ones included (S3 FIX-3; S5 amendment: pip prints the same text for a dead index as for a missing wheel, `cr_scratch/step1_logs/s3_control_FIX3.log`, `s3_control_FIX3_r2.log`) | the probe log (`pip download --only-binary=:all: --no-deps --dest vendor\_probe <pkg>` with the target's pip, `--no-cache-dir`) | PyPI JSON, VERIFIED 2026-12-02: pyinstaller 6.22.3 `py3-none-win_amd64`; setuptools-gettext 0.1.20 `py3-none-any`; winrt-runtime 4.2.1 `cp314-cp314-win_amd64` (MIT); winrt-Windows.System.UserProfile and winrt-Windows.Storage 4!10.0.28000.2957 `py3-none-any` (MIT); pyexiv2 2.16.1 `cp314-none-win_amd64` (GPLv3, no sdist); nuitka 4.4.1 sdist only | FAIL (no log) at S2. Interpreter-independent, so OK on the bare run after S4 |

**Controls.**
- **Zero:** `--python .venv\Scripts\python.exe` after Q-3 → 7 OK, exit 0.
- **Known-bad (gameplan):** `--python <bare py -3.14 sys.executable>`. Expected red set (ruling c):
  - At S2 (nothing installed): FAIL {E-1, E-3, E-4, E-5, E-6, E-7}; OK {E-2}.
  - At S4c (after installs): FAIL {E-1, E-3, E-5, and E-6 if the backend is a pip package}; OK {E-2, E-4, E-7, and E-6 if exiftool}. E-4 and E-7 read files, not the interpreter, so the bare run cannot redden them.
  - If the S2 host snapshot shows PySide6, pytest or pytest_timeout installed globally, the matching check is OK on bare. Its known-bad is then the same check run against the venv with site-packages disabled (`--no-site`, which adds `-S`); it must FAIL.
- **Planted known-bads**, one for each check that the bare run cannot redden or reddens for a different reason:
  - K1: `--decisions scripts\env\fixtures\decisions_wrong_version.json` (python_version `3.13.0`) against the venv → E-1 FAIL.
  - K2: target the venv with `PYTHONPATH` set to `scripts\env\fixtures\broken_dist` (contains `broken_fixture-0.0.dist-info/METADATA` with `Requires-Dist: variety-checkenv-missing`) → E-2 FAIL. This check runs without `-I` so that PYTHONPATH applies; that is the only exception.
  - K3: a scratch venv (`py -3.14 -m venv --without-pip`, outside the clone) with `scripts\env\fixtures\addons_dist\PySide6_Addons-6.12.0.dist-info\METADATA` (`Name: PySide6_Addons`, `Version: 6.12.0`) copied into its `Lib\site-packages` → E-3 FAIL whose reason includes `PySide6_Addons 6.12.0 is installed`. Runs before any install (S3 FIX-1).
  - K4: `--magick-dir scripts\env\fixtures\empty` → E-4 FAIL.
  - K6: `--decisions scripts\env\fixtures\decisions_bad_backend.json` (backend `no_such_backend`) → E-6 FAIL.
  - K7: `--probe-log scripts\env\fixtures\probe_missing_one.json` (winrt-Windows.Storage entry removed) → E-7 FAIL.
- Each control's command, exit code and per-check line go next to the check in ER-1 §1.

**Check command:** `py -3.14 scripts\env\check_env.py --python .venv\Scripts\python.exe`
**Count:** 7 checks; 2 gameplan controls plus 6 planted known-bads (K1, K2, K3, K4, K6, K7) plus up to 3 `--no-site` controls.
**Fixed later:** `python_version` (S4c, MEASURED); `metadata_backend` (after Q-3, S4c); the expected-red row for E-6 at S4c (depends on Q-3).

---

## TP-1.2 Test harness and red-first baseline

**Files.** `tests/_stubs/gi_stub.py` (strict stub); `tests/_harness/plugin.py` (guard, flags, `--min-passed`, violation log and call wrapper, class-map application, cwd restore, helper exclusion; loaded from `tests/conftest.py` via `pytest_plugins`, so pytester inner runs can load it with `-p tests._harness.plugin`); `tests/conftest.py` (installs the stub before any upstream import, loads the plugin and `pytester`, sets `QT_QPA_PLATFORM=offscreen`); `tests/upstream_classes.csv` (canonical class map: `nodeid,class,evidence`); `pytest.ini`; `tests/harness/__init__.py`, `tests/characterization/__init__.py` (stop basename collisions).

**pytest.ini contents (beyond the gameplan list).** `testpaths = tests`; `python_files = Test*.py test_*.py`. Without the second line, pytest's default `test_*.py` misses all 17 upstream `Test*.py` files and CORE silently drops them. Also `addopts = --strict-markers`; `timeout = 60`; `filterwarnings = error::pytest.PytestUnhandledThreadExceptionWarning`, so an exception in an upstream thread fails the test instead of printing.

**Stub surface (P-1 soundness).** The allowlist is survey C2 **plus** the import-time uses C2 missed (DERIVED from `git grep`; the H-01 red/green run confirms each): `Gtk.AboutDialog` base (`variety_lib/AboutDialog.py:24`), `Gtk.Builder` base (`variety_lib/Builder.py:41`), and `Gtk.Widget` and `GObject.SIGNAL_RUN_FIRST` read in a class body (`variety/ThumbsWindow.py:31`). The stub also covers `dbus`, `dbus.service` (`Object`, `method`), `dbus.glib` and `cairo` (S5 ruling, Design Notes P-1): `variety/__init__.py:18` imports dbus before gi, `:91` subclasses `dbus.service.Object`, `:97` applies `dbus.service.method(...)` at class-body time, `QuoteWriter.py:19` imports cairo; neither dbus-python nor pycairo is in the venv. `dbus.service.method(...)` returns a decorator that returns the function unchanged. `GdkPixbuf.Pixbuf.get_formats()` returns `[]`, so `Util._PIXBUF_SUPPORTED_FORMATS == set()` (`Util.py:61`). `gi.require_version` returns `None` for a namespace in the `gi.repository` allowlist (any version) and raises `ValueError` for any other; `from gi.repository import <name not in the allowlist>` raises `ImportError`. Neither logs a violation: both are how real gi reports a missing typelib, and `indicator.py:33-46` catches them. Every other non-allowlisted attribute raises `GiStubCalled`. The stub provides no AppIndicator modules. Base classes are subclassable, but calling their `__init__` raises `GiStubCalled`, because instantiation is runtime. The adapter builds subjects with `__new__`. Any addition to the allowlist after S5 needs file:line evidence and an SWE ruling.

**Plugin interface (ER-1 §2, accepted at S5 with these terms).** `tests/_harness/violations.py` (`HarnessViolation(BaseException)`, `GiStubCalled`, `NetworkBlocked`, the log); `tests/_stubs/gi_stub.py` (`ALLOWLIST`, `install(allowlist=None)`, `installed()`); `tests/_harness/netguard.py` (`guard_installed()`); `tests/_harness/plugin.py` (`skip_reason(markers, flags) -> None | str`, `--min-passed`, call wrapper, class-map application, cwd restore, helper exclusion); `tests/_harness/class_map.py` (`check_class_map(rows, collected_ids) -> list[str]`). `expect_violation(kind)` consumes only the entries of `kind` logged inside its block and fails if there are none; entries of other kinds stay in the log for the call wrapper. An item is "upstream" when its file's parent is `<rootpath>/tests` and its name matches `Test*.py` case-sensitively (`fnmatch.fnmatchcase`; plain `fnmatch` is case-insensitive on Windows) or equals `test_lint.py`. The class map is read from `<rootpath>/tests/upstream_classes.csv`.

**Violation log.** Process-wide. Entries: `(kind, detail)` with kind ∈ {`gi`, `network`, `subject`}. Wrappers on `pytest_runtest_setup`, `pytest_runtest_call` and `pytest_runtest_teardown` raise `HarnessViolation` listing the entries if the log is non-empty at the end of that phase, then clear it. The log is never cleared at the start of a phase. A violation swallowed in a fixture or `setUpClass` therefore errors the test at setup, and one swallowed in a fixture finalizer errors it at teardown (S7a FIX-1; MEASURED at `3db471d`: a fixture and a `setup_class` that each swallow `Gtk.Label()` both passed). A violation raised in a thread after a phase has ended, or logged during collection, fails the next phase checked; this is a residual attribution risk, and 1.4's `sync_timers()` removes it for the subject.

**Network guard (P-3, Step Details).** Blocks `socket.socket.connect`, `connect_ex` and `sendto`, and `socket.getaddrinfo` for non-loopback hosts, raising `NetworkBlocked`. DNS lookups are traffic too; blocking only `connect` would let `getaddrinfo("example.com")` out. Loopback (127.0.0.0/8, ::1, `localhost`) is allowed. The guard is installed at configure for every run. Under `--run-network` it is lifted only for the call phase of an item marked `network` and reinstalled after it; every other item in the same run stays guarded (SE F-5). The plugin also sets `PIP_NO_INDEX=1` in `os.environ` at configure, so pip in a test's subprocess cannot reach an index; it is unset only while the guard is lifted for a `network` item. Other subprocesses (`magick`, PowerShell) are outside any in-process guard. Step 1 never passes `--run-network` to an outer run; H-15 passes it to pytester inner runs whose tests open no socket.

**Opt-in flags.** `network` skips without `--run-network`; `live_windows` skips without `--run-live`; `live_irreversible` skips unless both `--run-live` and `--run-irreversible` are given. The decision is one pure function `skip_reason(markers, flags)`, so it can be tested without passing a flag (ruling k).

**Class map application (ruling g).** In `pytest_collection_modifyitems`: for each item from an upstream file, look up `nodeid` in `tests/upstream_classes.csv`. `network` → marker `network`. `gi_real` → marker plus `xfail(strict=True, raises=HarnessViolation)`, so a gi_real test failing for any other reason shows as a failure, not an xfail. `posix_path` → marker plus `xfail(strict=True)`. `legacy_gtk` → marker. `offline` → nothing. An upstream item missing from the map is a `pytest.UsageError` at collection (fail loud). Upstream test files are not edited: 0 lines of diff in `tests/Test*.py` and `tests/test_lint.py` (NR-6).

**Helper exclusion.** A `pytest_pycollect_makeitem` hook returns no item for the function object `tests.TestDownloader.test_download_one_for`. Otherwise pytest collects it in `TestDownloader.py` and in the 9 modules that import it, and each copy errors with "fixture 'test_case' not found". That pytest collects imported module-level `test_*` functions is DERIVED from pytest's collection rules; the H-13 red run confirms it.

**cwd restore.** `TestUtil.setUpClass` chdirs into `tests/` and never restores it (`tests/TestUtil.py:27-32`). Pytest sorts directory entries case-sensitively, so `characterization/` and `harness/` are collected after `TestUtil.py`, and any relative path they use would break (e.g. `Jumble(["variety/plugins/builtin"])`). A module-scoped autouse fixture records the cwd at module start and restores it at module teardown. Function scope would break TestUtil's own tests, which rely on the chdir.

### Harness tests (`tests/harness/`)

All are **RED-B**: before the stub and plugin exist they fail with the red reason given.

| ID | File::test | What | Pass criterion | Cases | Red reason at baseline | Source |
|---|---|---|---|---|---|---|
| H-01 | `test_stub.py::test_import_surface` | Zero control (gameplan): upstream imports under the stub | `gi_stub.installed()`; then `import variety`; `import variety.VarietyWindow`; `class X(VarietyWindow): pass` raise nothing | 3 | `No module named 'tests._stubs'` (stub missing). Unstubbed upstream fails first on `No module named 'dbus'` (`variety/__init__.py:18`), never reaching gi (S5) | survey C1, C2 (+ additions above) |
| H-02 | `test_stub.py::test_surface_is_allowlist` | The stub is strict: only the allowlist works | for each stub module, a non-allowlisted attribute (e.g. `Gtk.Label`, `GLib.get_user_special_dir`, `Gdk.Display`) raises `GiStubCalled`; the allowlisted names resolve. Instantiating each allowlisted base (`Gtk.AboutDialog`, `Builder`, `Dialog`, `Widget`, `Window`, `GExiv2.Metadata`, `dbus.service.Object`) raises `GiStubCalled`; `GdkPixbuf.Pixbuf.get_formats() == []` and the fixture consumer's `SUPPORTED_FORMATS == set()` (`tests/harness/fixtures/gi_consumer.py`, read as `Util.py:61` reads it; SE F-1); `gi.require_version("AppIndicator3", "0.1")` raises `ValueError` and `from gi.repository import AppIndicator3` raises `ImportError`, neither logged (S5). The allowlist is a literal in the test, so widening the stub is a reviewed diff | 1 | stub missing | P-1 soundness |
| H-03 | `test_stub.py::test_runtime_call_raises` | Known-bad (b): the stub cannot fake a result | under `expect_violation("gi")`, the fixture consumer's `get_size(<abs>/tests/test.jpg)` (calls `GdkPixbuf.Pixbuf.get_file_info` as `Util.get_size` does) raises `GiStubCalled` naming `GdkPixbuf.Pixbuf.get_file_info` (SE F-1) | 1 | fixture `expect_violation` not found (harness missing) | gameplan 1.2 known-bad (b); `Util.py:631` |
| H-04 | `test_stub.py::test_missing_base_breaks_import` | Known-bad (a) | `py -I` subprocess, `install(<ALLOWLIST deep copy>)` then `import tests.harness.fixtures.gi_consumer` (subclasses `Gtk.Window` at import; SE F-1). Zero: full allowlist → exit 0. Known-bad: `Window` removed from `gi.repository.Gtk` → exit ≠ 0 and stderr matches `GiStubCalled.*Gtk\.Window\b` (a bare `Window` also matches `VarietyWindow` in any traceback) (S5) | 2 | stub missing | gameplan 1.2 known-bad (a) |
| H-05 | `test_violation.py::test_escapes_except_exception` | Violations are not `Exception`s | `issubclass(GiStubCalled, Exception)` and `issubclass(NetworkBlocked, Exception)` are False; `try: Gtk.Label() except Exception: pass` propagates | 1 | harness missing | rule 1 above |
| H-06 | `test_violation.py::test_swallowed_violation_fails` | The call wrapper catches what upstream swallows | pytester subprocess: an inner test whose code does `try: Gtk.Label() except: pass` is reported **failed** with `HarnessViolation`; an inner test that touches no stub is **passed** (zero); an inner test whose function fixture swallows `Gtk.Label()` before `yield` is reported **error** at setup with `HarnessViolation`; one whose fixture swallows it after `yield` is reported **error** at teardown (S7a FIX-1) | 4 | pytester plugin / harness missing. The two S7a cases: inner tests **passed** (call-only wrapper at `3db471d`) | rule 2; `Util.py:849` pattern |
| H-07 | `test_network_guard.py::test_guard` | Known-bad (c) and zero | `socket.getaddrinfo("example.com", 80)` raises `NetworkBlocked` (DNS blocked on its own; S5: `create_connection` alone passes against a connect-only guard after a real DNS query); `socket.create_connection(("example.com", 80))` raises `NetworkBlocked`; connect to `192.0.2.1:80` (TEST-NET-1, RFC 5737) raises `NetworkBlocked`; connect to a listener on 127.0.0.1 succeeds | 4 | guard missing. Each case first asserts `guard_installed()`, so at baseline it fails before any socket call and no real connection is made | Step Details, Network guard; RFC 5737 |
| H-08 | `test_flags.py::test_skip_reason` | Opt-in flag logic (pure function) | `skip_reason` gives: network/no flags → skip; network/run_network → run; live_windows/none → skip; live_windows/run_live → run; live_irreversible/run_live only → skip; live_irreversible/run_irreversible only → skip (S5: a rule that ignores `run_live` passes the other 6); live_irreversible/run_live+run_irreversible → run | 7 | function missing | Standing commands (LIVE, IRREV, NET) |
| H-08b | `test_flags.py::test_no_flag_end_to_end` | Without flags, a network-marked inner test is skipped and its body does not run | pytester subprocess, no flags: inner outcome `skipped`; a side-effect file the body would write is absent | 1 | plugin missing | P-3 |
| H-09 | `test_min_passed.py::test_floor` | `--min-passed` can fail | pytester: two passing inner tests and one skipped; `--min-passed 3` → exit ≠ 0 and one output line matches `min-passed.*\b3\b` and the passed count 2; `--min-passed 2` → exit 0 (zero). The skipped test makes a floor that counts collected items pass `3` and fail the case (S5) | 2 | option unknown | SWE F-6 (Step 0) |
| H-10 | `test_config.py::test_config` | pytest.ini and conftest settings | unknown marker → collection error; the `markers` key of `pytest.ini`, read with `configparser`, names exactly the set derived from `class_map.CLASSES` minus `offline`, plus `live_windows`, `live_irreversible`, `qt`, `characterization` (8 at `[1.2]`; 2.4's `gi_real` removal is one edit to `CLASSES`; SE F-1; case id `marker_set`), and every one is registered (plugins such as pytester and pytest-timeout register their own markers, so the registered set cannot be compared for equality) (S5); `timeout` == 60; `os.environ["QT_QPA_PLATFORM"] == "offscreen"`; `python_files` includes `Test*.py` | 5 | pytest.ini missing | gameplan 1.2 |
| H-11 | `test_config.py::test_strict_xfail_unittest` | Strict xfail works on `unittest.TestCase` items (every upstream test is one) | pytester with `--rootdir <pytester.path>` (without it the rootdir is the common ancestor `tests/` and node ids lose the `tests/` prefix) (S5): a mapped-`gi_real` TestCase method that passes → run fails (XPASS strict); one that raises `GiStubCalled` → `xfailed`; one that raises `AssertionError` → `failed`, not `xfailed` (`raises=HarnessViolation` cannot hide an unrelated failure) | 3 | plugin missing | UNVERIFIED that pytest applies strict xfail to unittest items; this test settles it |
| H-12 | `test_class_map.py::test_class_map` | Ruling f: every upstream test has exactly one class | zero: `check_class_map(rows, collected_ids)` on the real map and the real collected upstream ids (`--collect-only -q` subprocess) → no errors. Known-bads on copies: a row with two classes; a collected id missing from the map; a map id not collected; an unknown class name → each reported | 5 | map / checker missing | Step 1 gate |
| H-13 | `test_collection.py::test_helper_not_collected` | `test_download_one_for` is not a test | `--collect-only -q` over `tests/Test*.py` lists no id ending in `::test_download_one_for` | 1 | At baseline: collection errors, `No module named 'dbus'` (no stub). The planned red is shown at the intermediate stage: stub + conftest + plugin written, exclusion hook not yet added → exactly 10 ids ending `::test_download_one_for` (TestDownloader + 9 importers), logged to `cr_scratch\step1_logs\`; then the hook is added (S5) | `tests/TestDownloader.py:39` |
| H-14 | `test_collection.py::test_cwd_restored` | A module's chdir does not leak | pytester: module A chdirs in `setUpClass`; module B (collected after) asserts cwd == rootdir | 1 | fixture missing | `tests/TestUtil.py:27-32` |
| H-15 | `test_network_guard.py::test_network_opt_in` | `--run-network` is a per-item opt-in (SE F-5) | pytester subprocess, inner tests read guard and env state and open no socket: `--run-network`, unmarked test → guard installed, `PIP_NO_INDEX=1` in `os.environ` and in a child process; `--run-network`, unmarked / `network`-marked / unmarked in that order → the marked one sees the guard off and `PIP_NO_INDEX` unset (child too), the one after sees both back; no flag, unmarked → `PIP_NO_INDEX=1` in a child | 3 | At `483efe3`: `--run-network` never installs the guard and nothing sets `PIP_NO_INDEX` (P8/P9 plants reproduce it) | SE F-5 |

**Harness count:** 16 H test functions (H-15 added by `f495f65`) plus 2 adapter-core functions (A-01, A-02), **39 cases at `[1.2]`** (gameplan said 10; 35 at S1, +4 at S5: H-04 zero, H-07 DNS, H-08 irreversible-only, H-11 unrelated failure); **41 after S7a FIX-1** (H-06 setup and teardown swallow; the 2 count in `N_fix`, not `P_1.2`); 43 in `tests/harness/` after `[1.2] chore: adapter core` (A-01 pair, `N_core`); **46 after the SE F-1/F-5 fix** (H-15, 3 cases, in `N_fix`; the SWE confirms at the integration review); **48 after `[1.4] chore: shared helpers to adapter core`** (A-02, 2 cases, `N_core`). F-1 repoints H-02, H-03, H-04 and H-10 `marker_set` without changing their case counts; H-01 stays the one upstream smoke (frozen to 3.2). Added because of what the source showed: H-05/H-06 (upstream's broad excepts would swallow the stub), H-11 (all upstream tests are unittest), H-13 (helper collection), H-14 (cwd leak), and H-02 (stops the stub drifting toward permissive).

### Baseline classification (60 upstream tests)

**Procedure (measured, not guessed).**
1. **No-run set:** tests whose bodies write under `/tmp/variety` before any network call (that path is `C:\tmp\variety` on this host). They are the 9 `test_download_one` methods (via `test_download_one_for`, `TestDownloader.py:40-41`), `TestImageFetcher.test_fetch` (:29-31) and `TestUnsplashDownloader.test_fill_queue` (:32). They are classed `network` from static evidence (file:line) and **never executed** in Step 1.
2. **Classify run:** `py -m pytest <every other upstream id> --classify`, with the stub and guard on, markers not applied, and the violation log written per test to `cr_scratch\step1_logs\classify_violations.json`. `--classify` is a plugin option that suspends marker application and skips; it never disables the guard.
3. **Rule** (first match wins; exactly one class):
   1. a `network` violation logged, or in the no-run set → `network`
   2. else a `gi` violation logged → `gi_real`
   3. else the failure traceback shows a POSIX path assumption (`/etc`, `/`, `/home`, `~/`-regex) → `posix_path`
   4. else `tests/test_lint.py::TestPylint::test_project_errors_only` → `legacy_gtk` (ruling g)
   5. else passed → `offline`
   6. anything else (e.g. a timing flake) → stop and report to the SWE; no class is assigned by default.
4. Write `tests/upstream_classes.csv` (canonical; `nodeid,class,evidence`). Then the CORE run with the map applied, and `scripts/checks/write_baseline_csv.py`, which joins the map with that run's JUnit XML into `cr_scratch/step1_baseline.csv` (`test id, outcome, class`).

**Expected (DERIVED from reading the 18 files and `Util.py`; the run decides):**

| Class | Count | Ids |
|---|---|---|
| offline | 22 | TestAttrDict.test_attr_dict; TestJumble.test_load; TestVarietyWindow.test_replace_clock_filter_offsets; TestImageFetcher.test_extract_from_cd, test_url_ok; TestRedditDownloader.test_build_json_url; TestUtil: sanitize_filename, get_local_name, split, file_in, same_file_paths, compare_versions, md5, md5file, random_hash, safe_map, convert_url, is_animated_gif, debounce, throttle_no_trailing, throttle_with_trailing, cache |
| network | 27 | 9 × test_download_one; fill_queue in Bing, Unsplash, UnsplashConfigurable, Wallhaven; Wallhaven.test_legacy_fallback_download_one; ImageFetcher.test_fetch; Goodreads 1; QuotationsPage 3; MediaRss validate × 3; Reddit.test_validate; ArtStation.test_validate (calls `fill_queue`, `ArtStationSource.py:83-84`); UnsplashConfigurable.test_validate (`fetch_json`, `UnsplashConfigurableSource.py:95`); TestUtil.test_fetch, test_is_dead_or_not_image |
| gi_real | **7** | TestUtil: metadata, read_write_rating, gtk_to_fcmatch_font, get_file_icon_name, get_xdg_pictures_folder, get_size, **is_image**. The gameplan says 6; `test_is_image` calls `Util.is_image("test.jpg", check_contents=True)`, which calls `GdkPixbuf.Pixbuf.get_file_info` (`Util.py:407`). `test_get_xdg_pictures_folder` is caught only by rule 2: upstream's bare `except:` (`Util.py:849`) returns `expanduser("~/Pictures")`, so without the call wrapper the test passes, XPASSes strict, and CORE fails at baseline |
| posix_path | 3 | TestUtil: find_unique_name, folderpath, collapseuser (collapseuser fails with `re.error: bad escape \U` on a `C:\Users\…` home, M5, not with an assertion) |
| legacy_gtk | 1 | test_lint.TestPylint.test_project_errors_only |

Total 60. Expected upstream `offline` passes = 22, so expected `P_1.2` = 22 + 39 = 61.

**Check command:** `py -m pytest tests\harness`, then CORE: `py -m pytest -m "not qt and not legacy_gtk" --min-passed <P_1.2>`.
**Zero:** H-01 green; CORE green with the guard on (offline upstream tests pass with the guard on).
**Known-bad:** (a) H-04; (b) H-03; (c) H-07; plus H-06, H-09, H-11 and H-12's planted cases. Each result goes next to its check in ER-1 §2.
**Count:** 39 harness cases; 60 upstream tests classified.
**Fixed at S7a:** `P_1.2` = **61** (MEASURED, `S6_core.log`; re-run at S7a: 61 passed, 27 skipped, 10 xfailed, 1 deselected; `--min-passed 62` exit 1). Class counts above = the CSV (offline 22, network 27, gi_real 7, posix_path 3, legacy_gtk 1; same ids). The 11 no-run tests stay `network` (S7a ruling 2a). No stub allowlist addition was needed.

---

## TP-1.3 Characterization A

All rows **INV** unless marked INV-DEFECT. Every subject and patch goes through `_subject.py`; pure functions in `Util`, `Options`, `VarietyOptionParser`, `profile`, `QuotesEngine`, `ImageFetcher`, `AttrDict`, `Jumble` may be imported directly (the 1.4 boundary forbids only `variety.VarietyWindow`, `variety.core.*`, `variety.platform.*` and direct patch targets).

**Adapter functions introduced in 1.3.** Each row names the seam it rebinds to later; the SWE reviews every adapter edit (Process Learning row).

| Function | Patches / builds | Rebinds in |
|---|---|---|
| `patch_display_size(w, h, total=(w, h))` | `Util.get_primary_display_size`, `get_multimonitor_display_size` | 2.4 → `FakePlatform.display_geometry` |
| `patch_image_size(fn_or_map)` | `Util.get_size` | 2.4 → Pillow-backed `get_size` |
| `patch_pixbuf_formats(set)` | `Util._PIXBUF_SUPPORTED_FORMATS` | 2.4 |
| `set_home(path)` (adapter core) | `USERPROFILE`/`HOME` for `os.path.expanduser` | 5.4 (profile paths) |
| `profile_state()` | saves and restores `variety.profile.__profile_path` | 5.4 |
| `make_options(conf_text=None)` (adapter core) | `Options` with `configfile` in `tmp_path` | 3.1 |
| `make_quotes_engine(options, sources)` | `QuotesEngine` with a fake parent (options, jumble of fake `IQuoteSource`s, `show_notification` recorder); threads never started | 3.1 |
| `display_modes()` | the 11 modes from the 3 builtin plugins via `Jumble` | 3.2 |
| `seed_random(n)` | `random.seed(n)` | — |
| `FakeQuoteSource(name, quotes, *, needs_internet, supports_search, keyword, author, raises)` (DECLARED at `[1.3]`) | the fake `IQuoteSource` `make_quotes_engine` takes; logs every call in `.calls` | 3.1 |
| `isolate_option_registries()` (DECLARED at `[1.3]`) | `Options.SIMPLE_DOWNLOADERS`, `IMAGE_SOURCES`, `CONFIGURABLE_IMAGE_SOURCES(_MAP)` → empty for the test (`read()` appends a source per simple downloader, :354) | 3.1 |

Tests do not re-test what an upstream test classed `offline` in the 1.2 baseline already covers. The lists below exclude upstream TestUtil/TestImageFetcher/TestAttrDict/TestJumble assertions on that assumption; **S7 confirms the exclusion against `cr_scratch/step1_baseline.csv`** (ruling d).

### `test_util.py` (24)

| ID | Behavior | Cases | Source |
|---|---|---|---|
| U-01 | `compute_trimmed_offsets`: wider image → h offset; taller → v offset; equal ratio → (0, 0) | 3 | `Util.py:735-759` |
| U-02 | `get_scaled_size` with patched image and display size: taller / wider | 2 | :761-772 |
| U-03 | `is_image` without contents: listed extension set → True (one table, includes upper case); unlisted → False; `.webp`/`.avif` with formats ∅ → False; with {webp, avif} → True | 4 | :389-405 |
| U-04 | `get_local_name`: name > 200 chars → first 190 + last 10; `ensure_image=False` adds no `.jpg` | 2 | :351-371 |
| U-05 | `find_unique_name` in `tmp_path`: existing → `_1`; `_1` existing → `_2` | 2 | :656-668 |
| U-06 | `list_files`: `files` filtered by `filter_func` and readability; folder walk with `randomize=False`; `max_files` cap stops the walk | 3 | :423-475 |
| U-07 | `collapseuser` with forward-slash home: home prefix → `~/`; non-home unchanged. **INV-DEFECT (M5):** home `C:\Users\charuser` → raises `re.error` | 3 | :790-793; survey §12 |
| U-08 | `folderpath("C:\\a\\b")` → `"C:\\a\\b/"` (normpath, then `/` appended) | 1 | :728-733 |
| U-09 | **INV-DEFECT (survey §12, S7b FIX-4):** `file_in` is case-sensitive on Windows paths (no normcase; NTFS is case-insensitive). INV: `same_file_paths` equal across `/` and `\` | 2 | :782-788 |
| U-10 | `copy_with_replace`: every key replaced; no `.partial` left | 1 | :943-952 |
| U-11 | `safe_unlink` on a missing file does not raise | 1 | :936-941 |

### `test_options.py` (13)

| ID | Behavior | Cases | Source |
|---|---|---|---|
| O-01 | `read()` of the shipped `variety/data/config/variety.conf` (copied to the tmp profile, `set_home`) → attribute snapshot equals `fixtures/options_snapshot.json` (home shown as a placeholder) | 1 | `Options.py:77-557` |
| O-02 | `write()` then `read()` → same attributes | 1 | :760-873 |
| O-03 | key set written by `write()` equals the expected literal list (top level plus `[sources]` and `[filters]`) | 1 | :766-871 |
| O-04 | missing config file → `set_defaults()` values | 1 | :645-758 |
| O-05 | `change_interval` < 5 clamped to 5 | 1 | :96-99 |
| O-06 | non-integer `change_interval` → default kept | 1 | :95-101 |
| O-07 | `favorites_operations` "a:copy;b:move" → `[["a","copy"],["b","move"]]` | 1 | :164-167 |
| O-08 | **INV-DEFECT (M4):** `"C:\\x:copy"` splits on the drive colon into 3 fields | 1 | :164-167; survey §12 |
| O-09 | `parse_source` / `parse_filter` (`True|type|loc`); `parse_autosources` skips a type already present | 2 | :573-619 |
| O-10 | `fix_outdated` deletes a value whose md5 is in `OUTDATED_HASHES` | 1 | :559-571 |
| O-11 | `set_options([(k, v)])` writes k and keeps other keys | 1 | :875-880 |
| O-12 | **INV-DEFECT (M5):** `write()` under a native `C:\Users\…` home writes nothing (`collapseuser` raises `re.error` inside the `try` at :766; the `except` at :872 logs it). File unchanged | 1 | :766, :872-873 |

Source check: the gameplan says "72 config keys". MEASURED: 74 top-level keys in `variety.conf` before `[sources]`; `quotes_tags =` and `quotes_authors =` (:201-202) have empty values, and the survey's `grep "^[a-z_]* = "` missed them. One round-trip covers all keys, so the test count does not change.

### `test_option_parser.py` (37)

| ID | Behavior | Cases | Source |
|---|---|---|---|
| P-01 | each of the 26 dests, set by its primary long flag (`--profile x`, `-v`, `--quit`, `--get`, `--meta`, `--set f`, `--next`, `--previous`, `--fast-forward`, `--trash`, `--favorite`, `--move-to-favorites`, `--pause`, `--resume`, `--toggle-pause`, `--toggle-no-effects`, `--quotes-next`, `--quotes-previous`, `--quotes-fast-forward`, `--quotes-toggle-pause`, `--quotes-save-favorite`, `--history`, `--downloads`, `--preferences`, `--selector`, `--set-option k v`) → the dest holds the expected value | 26 | VERIFIED: `grep -oE 'dest="[a-z_]+"' VarietyOptionParser.py \| sort -u \| wc -l` → 26 (FC-15) |
| P-02 | the 12 aliases map to the same dest as their primary: `--get-wallpaper`, `--current`, `--show-current`, `--set-wallpaper`, `-n`, `-p`, `-t`, `-f`, `-q`, `--show-preferences`, `--show-selector`, `-vv` (count 2) | 1 | VERIFIED (read :47-262); survey §7 omits `-t` and `-f` |
| P-03 | `parse_options([])` defaults: store_true dests None, `verbose` 0, `profile` None, `set_options` None | 1 | :47-262 |
| P-04 | `--set-option a b --set-option c d` → two pairs, in order | 1 | :248-262 |
| P-05 | free arguments are returned in order | 1 | :264 |
| P-06 | `report_errors=True`: the 4 mutual-exclusion rules → `SystemExit` (code 2) | 4 | :266-284 |
| P-07 | `report_errors=False`: unknown option → `ValueError`; a mutually exclusive pair → no error | 2 | :25-29, :266 |
| P-08 | the parser registers exactly 26 dests | 1 | FC-15 |

### `test_profile.py` (12)

Each test wraps in `profile_state()`.

| ID | Behavior | Cases | Source |
|---|---|---|---|
| PR-01 | `set_profile_path(None)` → default `~/.config/variety/` | 1 | `profile.py:10-23` |
| PR-02 | bare name → `~/.config/variety-profiles/<name>/` | 1 | :15-16 |
| PR-03 | path containing `/` kept; trailing `/` added | 1 | :19-20 |
| PR-04 | **INV-DEFECT** (survey §12, profile.py:14-20): `C:\p\q` (no `/`) is treated as a name | 1 | :15 |
| PR-05 | `get_profile_path` expanded vs not | 1 | :26-28 |
| PR-06 | `get_profile_short_name` | 1 | :31-32 |
| PR-07 | `is_default_profile` true / false | 2 | :39-45 |
| PR-08 | `get_profile_id` == `md5(normpath(path))[:10]` (literal value under `set_home`) | 1 | :48-52 |
| PR-09 | `get_desktop_file_name` default / custom | 2 | :55-59 |
| PR-10 | `get_profile_wm_class` for a custom profile | 1 | :35-36 |

### `test_display_modes.py` (16)

Display patched to 1920×1080 (total 1920×1080 unless stated).

| ID | Behavior | Cases | Source |
|---|---|---|---|
| D-01 | each of the 11 display-mode IDs: `mode.fn(image)` → `(set_wallpaper_param, imagemagick_cmd)` with `%W`/`%H` substituted. IDs: `os`; `smart` (1920×1080 image → zoom, no cmd); `zoom`; `fill-with-black`; `fill-with-blur`; `gnome-centered`, `gnome-scaled`, `gnome-stretched`, `gnome-zoom`, `gnome-spanned`, `gnome-wallpaper` | 11 | VERIFIED: Legacy :20 (1), Resizing :64-109 (4), Gnome :19-31 (6) = 11 |
| D-02 | `_smart_fn` remaining branches: tiny image → tile cmd; image ratio near total (total 3840×1080, image 3840×1080) → `spanned`; far ratio → blur cmd; patched `get_size` raising `OSError` → `zoom` | 4 | `ResizingDisplayModesPlugin.py:21-50` |
| D-03 | mode list order: Legacy (1000) < Resizing (2000) < Gnome (3000) | 1 | `order()` in each plugin |

`variety/display_modes.py` gets **0 tests**: no module imports it (MEASURED: `grep -rn "display_modes import\|DISPLAY_MODES"` finds only its own definition). It is dead code on every path DR-2 touches. Departure from the gameplan text, flagged.

### `test_quotes_engine.py` (13)

| ID | Behavior | Cases | Source |
|---|---|---|---|
| Q-01 | `change_quote`: quote inserted at front and position reset; `used` capped at 200 | 2 | `QuotesEngine.py:140-152` |
| Q-02 | `prev_quote`: steps back through `used`; past the end picks via `choose_some_quote` and appends | 2 | :97-106 |
| Q-03 | `next_quote`: position > 0 steps forward; `bypass_history` → `change_quote` | 2 | :111-121 |
| Q-04 | `choose_some_quote` prefers `prepared` over `used`, excluding the current quote | 1 | :123-138 |
| Q-05 | `get_one_quote`: no plugins → notification and raise; internet disabled drops `needs_internet` plugins; tags/authors → only `supports_search` plugins and the search category; quotes ≥ `quotes_max_length` filtered; a raising plugin is dropped and the next is used | 5 | :226-315 |
| Q-06 | `update_plugins`: disabled sources deactivated, others activated | 1 | :36-50 |

### `test_misc.py` (9)

| ID | Behavior | Cases | Source |
|---|---|---|---|
| M-01 | `ImageFetcher.url_ok` beyond the upstream test: `.JPG` upper case → True; whitelist host matched case-insensitively as a substring; `ftp://` → False | 3 | `ImageFetcher.py:30-44` |
| M-02 | `AttrDict.asdict` round trip; `merge` | 2 | `AttrDict.py:34-43` |
| M-03 | `Jumble.get_plugins` filters by `typename`/`name` and by `active`, on a 2-plugin fixture folder `fixtures/plugins/` | 2 | `jumble/Jumble.py:96-117` |
| M-04 | **INV-DEFECT** (S7a ruling 2c). Builtin quote plugins on this host: (a) `Jumble(["<abs>/variety/plugins/builtin"]).load()` → the set of loaded `IQuoteSource` class names equals the literal set measured at red (the builtin quote set minus the three below); (b) importing each of `CustomUnixCommand`, `FortuneSource`, `UrbanDictionarySource` raises `ImportError` whose message names `gettext` and `locale` | 2 | MEASURED at S6 (CB-8): `from locale import gettext as _` at `quotes/CustomUnixCommand.py:5`, `FortuneSource.py:24`, `UrbanDictionarySource.py:18`; `locale.gettext` is POSIX-only |

**1.3 count: 124** (24 + 13 + 37 + 12 + 16 + 13 + 9). M-04 added at S7a. The gameplan said ~92. The difference comes from enumerating surfaces the gameplan sized loosely: 26 parser dests alone are 26 cases, 11 display IDs are 11, and 6 INV-DEFECT cases now record M4/M5 and profile-path behavior on this host. `display_modes.py` is dropped (dead).

**Check command (gameplan):** `py -m pytest tests\characterization\test_util.py tests\characterization\test_options.py tests\characterization\test_option_parser.py tests\characterization\test_profile.py tests\characterization\test_display_modes.py tests\characterization\test_quotes_engine.py tests\characterization\test_misc.py`, then CORE at the floor in force after `[1.3]` (header).
**Zero:** upstream at `07dab4c` → 124 passed (all INV or INV-DEFECT).
**Known-bad:** `tests\mutations\phase0\step1_3.diff`, one hunk per test file. The gameplan named 3; a test file with no firing mutation has no evidence it can fail.

| Hunk | Production change | Tests that must fail |
|---|---|---|
| 1 | `Options.write`: swap `;` and `:` in the `favorites_operations` join | O-02 |
| 2 | `VarietyOptionParser`: delete the `--toggle-no-effects` option | P-01[toggle_no_effects], P-08 |
| 3 | `_smart_fn`: swap the `zoom` and `spanned` returns | D-01[smart], D-02[spanned] |
| 4 | `compute_trimmed_offsets`: return `(voffset, hoffset)` | U-01[wider], U-01[taller] |
| 5 | `set_profile_path`: drop the trailing-`/` append | PR-03 |
| 6 | `change_quote`: cap 200 → 201 | Q-01[cap] |
| 7 | `url_ok`: drop `.lower()` on `netloc` | M-01[case] |
| 8 | `FortuneSource.py:24`: `from locale import gettext as _` → `from gettext import gettext as _` (the 1-line Windows fix) | M-04[a], M-04[b] |

**Mutation protocol (ruling i).** `git -C variety apply --check tests\mutations\phase0\step1_3.diff`; `git apply`; run the 1.3 check (log to `cr_scratch\step1_logs\`); every named test must fail (other failures are recorded, not required); `git apply -R`; `git -C variety diff --exit-code 07dab4c -- variety jumble variety_lib` must exit 0; rerun the check green. Never commit with a mutation applied. Note: `core.autocrlf=true` means working-tree files are CRLF. Create the diff with `git diff` from real edits and verify `git apply --check -R` at once; mark `tests/mutations/phase0/*.diff -text` in `.gitattributes` if apply fails on line endings (S6: not needed, CB-7). **Location (SE F-3):** known-bad diffs live in `tests/mutations/phase0/` (Phase 0) and `tests/mutations/phase1/` (retargets), outside `tests/characterization/`, which CHAR freezes.
**Fixed later (S7):** `N_1.3`; the exclusion of upstream-covered behaviors against the baseline CSV; any case merged or split at suite review.

---

## TP-1.4 Characterization B (split: 1.4a / 1.4b, ruled S3)

Subject: `_subject.make_engine_subject(**fields)` returns an instance of `_Subject(VarietyWindow)` built with `__new__`. Default fields are those `start()`/`reload_config` would set (options from `make_options()`, `used=[]`, `position=0`, `prepared=[]`, `prepared_lock`, `banned=set()`, `albums=[]`, `downloaders=[]`, `image_colors_cache={}`, `quotes_engine=None`, `current=None`, folders in `tmp_path`). **Strict subject:** `_Subject.__getattr__` logs a `subject` violation and raises `SubjectFieldMissing` (a `HarnessViolation`; SE F-2), so a field read inside upstream's `except Exception` cannot silently produce a fallback that the test then freezes, and the missing-field signal stays kind `subject` when 3.1 rebinds the subject. Allowlist of expected misses: `display_modes_cache` (`hasattr` at :1427).

**Adapter core (`[1.2] chore: adapter core`, ER-1 §2 "Adapter core").** In the shared header of `_subject.py`, before the worktrees branch: `set_home`, `patch_pictures_folder`, `make_options`, `_Subject`, `make_engine_subject`, `Recorder`, `ui`, `sync_timers`, `patch_metadata`. The sections hold only functions used by one sub-task. `patch_pictures_folder(path=None)` is an addition (DECLARED): `Options.set_defaults` (:735) calls `Util.get_xdg_pictures_folder`, whose `GLib` call the stub blocks and upstream's bare `except:` swallows, so every `Options.read()` logged a `gi` violation; `make_options` applies it with upstream's own fallback value `~/Pictures`; I-08 passes an explicit path. Test: A-01 in `tests/harness/test_adapter_core.py` (counted in `N_core`). **`[1.4] chore: shared helpers to adapter core`** (post-merge; S7b, S9a, S9b rulings): `patch_display_size(w, h, total=None)`, `patch_image_size(fn_or_map) -> list` (unmapped map path → `subject` violation; returns the paths read) and `patch_time(t)` move to the shared header; `patch_get_size` (1.4a), `patch_display_size_14b`, `patch_image_size_14b`, `patch_localtime_14b` (1.4b) deleted and their callers repointed (`patch_localtime_14b(CLOCK_TIME)` → `patch_time(time.mktime(CLOCK_TIME))`); `set_display_modes_14b` → `set_display_modes` (1.3 defines no `set_display_modes`; its `display_modes()` returns the real modes). `seed_random` (1.3), `seed_engine_random`, `record_engine` (1.4a) stay in their sections. Layering rule (S9b F-4): a helper that replaces a module object in the VarietyWindow module wraps the current object (real or proxy). Test: A-02 (`test_patch_layering`, 2 cases, counted in `N_core`); known-bad: the `._real`-unwrapping versions of `patch_executable`, `patch_magick`, `patch_time` → both cases fail.

**Adapter functions added in 1.4.**

| Function | Patches / builds | Rebinds in |
|---|---|---|
| `make_engine_subject(**fields)` (adapter core) | `_Subject(VarietyWindow).__new__` plus fields | 3.1 → `VarietyEngine` |
| `ui(subject)` (adapter core) | recorders for `update_indicator`, `show_notification`, `refresh_thumbs_history`, `refresh_thumbs_downloads`, `set_wp_throttled`, `show_hide_*`, `on_mnu_preferences_activate`, `on_quit`, `reload_config`, `process_urls` | 2.1 → `UIPort` fake |
| `sync_timers()` (adapter core) | `threading.Timer` and `GObject.timeout_add` in the VarietyWindow module → recorded, then run synchronously; delay recorded | 2.2 → `ManualScheduler` |
| `patch_subprocess(rc=0, output=b"", raises=None)` | `subprocess.run`/`check_call`/`check_output` in the VarietyWindow module → argv recorder | 3.2 → `FakePlatform`/tool runner |
| `patch_executable(paths)` | `os.access(…, os.X_OK)` truth for the given scripts (on Windows `X_OK` is true for any existing file) | 4.1 hooks |
| `patch_magick(path_or_none)` | `shutil.which("magick")` plus `get_magick_cmd.cache_clear()` | 3.2 |
| `patch_fonts(map)` | `Util.gtk_to_fcmatch_font` plus `resolve_font_path` with `cache_clear()` (`fc-match` is absent here) | 2.4 / 6.2 fontspec |
| `patch_metadata(map)` (adapter core), `patch_rating(map)` | `Util.read_metadata`, `Util.get_rating` | 2.4 metadata backend |
| `patch_colors(map)` | `DominantColors` in the VarietyWindow module | 3.2 |
| `patch_time(t)` (adapter core since `[1.4] chore`) | `time.time`/`time.localtime` for the clock and `last_change_time` | — |
| `dispatch(argv, initial_run=False)` | `process_command` on a subject with every target recorded and `sync_timers()` on; returns `(return_value, calls)` with `calls` ordered | 3.2 → `commands` |

### TP-1.4a Behavior groups (`test_window_queues.py`, `test_adapter_boundary.py`)

`test_window_queues.py`:

| ID | Behavior | Cases | Source (`VarietyWindow.py`) |
|---|---|---|---|
| W-01 | `next_wallpaper` at position > 0: position − 1, `set_wp_throttled(used[pos])`, quote advanced | 1 | :1649-1661 |
| W-02 | `next_wallpaper` at 0 → `change_wallpaper` | 1 | :1649-1661 |
| W-03 | `next_wallpaper(bypass_history=True)` → position 0, quotes `bypass_history`, `change_wallpaper` | 1 | :1657-1661 |
| W-04 | `prev_wallpaper`: position + 1; at the end of history no-op | 2 | :1639-1647 |
| W-05 | `move_to_history_position` valid / out of range | 2 | :1670-1679 |
| W-06 | `next_image_same_quote` at position > 0 / at 0 (`keep_quote=True`) | 2 | :1663-1668 |
| W-07 | `set_wallpaper`: inserts at front and truncates forward history; image already at front not duplicated; `used` capped at 1000; unreadable image → no change; current and not refreshable → early return; removed from unseen | 6 | :1784-1816 |
| W-08 | `change_wallpaper`: next image in album; first readable prepared ≠ current; unseen chosen when the seeded draw < `download_preference_ratio`; fallback random images; no image and manual → notification; `keep_quote` leaves the quote | 6 | :1704-1760 |
| W-09 | `remove_from_queues` adjusts position; `remove_folder_from_queues` | 2 | :2128-2143 |
| W-10 | `ban_url` appends to `banned.txt` and the set; `load_banned` reads it | 2 | :2120-2126, :648-656 |
| W-11 | `clear_prepared_queue` | 1 | :540-547 |
| W-12 | `should_clear_prepared`: no previous options → falsy; enabled-source set changed → true; each filter group changed (size, safe mode, color, lightness, rating, regex) → true | 8 | :549-590 |
| W-13 | `size_ok`: min size with fuzziness; landscape (includes a square image); both off → True | 3 | :1932-1942 |
| W-14 | `image_ok`: animated gif → False; min rating; name regex; size from cache vs `get_size`; lightness dark and light thresholds with fuzziness (one boundary case at exactly 75 + 6f); desired color; safe mode `sfwRating` < 100 and a blacklisted keyword; exception → False | 10 | :1859-1930 |
| W-15 | `determine_favorites_operation`: in favorites → "favorite"; not writable → "copy"; folder match → its op; `downloaded`/`fetched` keywords; unknown op → "copy"; **INV-DEFECT:** `others` → `"/"` → `folderpath` gives `\/` on Windows. **E14a correction (MEASURED, ruled S9a):** on Windows `Util.folderpath` appends `/` to every `ntpath.normpath` result and `normpath(file)` never contains `/`, so no pair matches: folder match, `downloaded`, `fetched` and `others` all fall through to the final `return "copy"`; the in-loop unknown-op default is unreachable. Split (S9a F-1): `test_w15_determine_favorites_operation` [favorite, not_writable, unknown] INV; `test_w15_folder_match_defect` [folder_match, keywords, others] **INV-DEFECT** (survey §12, `Util.py:731-732`, `VarietyWindow.py:2218`; DELTAS D-14a-1..4) | 6 | :2197-2226 |
| W-16 | `copy_to_favorites` (tmp files; `update_indicator` recorded); `move_to_favorites` rewrites `used`/`prepared`/`current` | 2 | :2145-2184 |
| W-17 | `get_folder_of_source` for IMAGE (None), local path types, FAVORITES, FETCHED | 4 | :607-622 |
| W-18 | `save_last_change_time`/`load_last_change_time` round trip; `save_history` writes the file | 2 | :2849-2897 |
| W-19 | `current_quote_to_text`; `toggle_no_effects` sets the flag and refreshes | 2 | :2983-2990, :3059-3061 |

`test_adapter_boundary.py` (SE B-1):

| ID | Behavior | Cases |
|---|---|---|
| B-01 | AST scan of `tests/characterization/*.py` except `_subject.py` and `fixtures/`: forbids importing `variety.VarietyWindow` (any form, including `from variety import VarietyWindow`), `variety.core.*`, `variety.platform.*`; forbids string constants naming an importable module or attribute under `variety`/`jumble` used as patch targets (resolved with `importlib.util.find_spec` on the module prefix, so `"variety.desktop"` is not a hit); forbids `monkeypatch.setattr`/`patch.object` on objects imported from `variety`/`jumble` or rooted in `_subject` (S9a); forbids `expect_violation("gi")` (rule 4, SE F-2, S9a). Zero: real suite → 0 findings | 1 |
| B-02 | Known-bad fixtures in `fixtures/boundary/` (not named `test_*`): `import variety.VarietyWindow`; `from variety import VarietyWindow`; `import variety.core.engine`; `patch("variety.VarietyWindow.subprocess")`; `bad_patch_object.py` (`monkeypatch.setattr(Util, …)`, `mock.patch.object(Util, …)`, `monkeypatch.setattr(_subject.Util, …)`, exact finding list); `bad_expect_gi.py` → each flagged | 6 |

**1.4a count: 70** (63 + 7: B-01 1, B-02 6), fixed at S9a. A-01 (2) moved to the adapter core (`N_core`, S7a).
**Check (1.4a):** `py -m pytest tests\characterization\test_window_queues.py tests\characterization\test_adapter_boundary.py`, then CORE at the floor in force after `[1.4a]` (header).
**Known-bad `tests\mutations\phase0\step1_4a.diff`:**

| Hunk | Change | Must fail |
|---|---|---|
| 1 | `set_wallpaper`: delete `self.used = self.used[self.position :]` | W-07[truncate] |
| 2 | `size_ok`: `width > height` → `>=` | W-13[landscape] |
| 3 | `image_ok`: dark threshold 75 → 76 | W-14[dark-boundary] |
| 4 | `determine_favorites_operation`: final fall-through `return "copy"` → `"move"` (E14a correction, ruled S9a: the in-loop unknown-op default is dead on Windows; mutating it fires nothing, MEASURED `E14a_mut_h4_asplanned.log`). Diff hunks are in file order: set_wallpaper, image_ok, size_ok, favorites | `test_w15_determine_favorites_operation[unknown]` (also fires `test_w15_folder_match_defect[folder_match]`, `[keywords]`, `[others]`) |

### TP-1.4b Dispatch, imaging builders, wallpaper contract

`test_window_commands.py`:

| ID | Behavior | Cases | Source |
|---|---|---|---|
| C-01 | each of the 24 dispatched dests, `initial_run=False` → the expected handler recorded with expected args (`quit` → `on_quit`, returns None; `set_options` → `Options.set_options` + `reload_config`; `show_meta` → JSON of patched metadata; `show_current` → `current`; the rest as in survey §7) | 24 | VERIFIED: `sed -n '/def process_command/,/def update_indicator_icon/p' VarietyWindow.py \| grep -oE "options\.[a-z_]+" \| sort -u \| wc -l` → 24 |
| C-02 | free args: `process_urls(args)` when not initial; on initial run scheduled with delay 5000 | 2 | :2487-2496 |
| C-03 | precedence chains: set_wallpaper > fast_forward > next > previous; trash > favorite > movefavorite; pause > resume > toggle_pause; quotes_fast_forward > quotes_next > quotes_previous | 4 | :2506-2552 |
| C-04 | initial run: trash/favorite/movefavorite ignored; command delay 3000 vs 1 | 2 | :2507, :2554 |
| C-05 | `--quit` returns early; no other handler called | 1 | :2483-2485 |
| C-06 | `--meta` with metadata read raising → `""`; no flags → `""` | 2 | :2556-2563 |
| C-07 | unknown flag → returns None, no handler (ValueError swallowed at :2564) | 1 | :2481, :2564 |

`test_window_imaging.py`:

| ID | Behavior | Cases | Source |
|---|---|---|---|
| I-01 | `build_imagemagick_filter_cmd`: no filters → None; blank filter → None; argv = `[magick, file, "-scale", "WxH^", *shlex(filter with %FILEPATH%/%FILENAME% replaced), target]`; **INV-DEFECT** (ruled S9b, D-14b-4) I-01[unquoted]: unquoted `%FILEPATH%` with `C:\img\pic.jpg` → argv element `C:imgpic.jpg` (substituted before POSIX `shlex.split`) | 4 | :1260-1280 |
| I-02 | `build_imagemagick_clock_cmd`: disabled → None; argv with offsets, fonts and `strftime` at the patched time | 2 | :1282-1302 |
| I-03 | `replace_clock_filter_fonts` with patched fonts | 1 | :1319-1328 |
| I-04 | `get_magick_cmd`: `which` finds magick → its path; else `"convert"` (**INV-DEFECT**: on Windows `convert` resolves to `C:\Windows\System32\convert.exe`, the FAT-to-NTFS converter; compared as a string, never executed) | 2 | :1252-1258 |
| I-05 | `apply_display_mode`: unknown id → `(to_set, "os")`; static, no cmd → `(to_set, param)`; with cmd and rc 0 → `(target, "os")` (upstream returns the local `mode`, not the mode's param; INV); magick failure → `(to_set, "os")`; `fixed_image_path`; **INV-DEFECT:** exception → returns `to_set` alone, not a tuple | 6 | :1436-1465 |
| I-06 | `apply_auto_rotate` on → argv `[magick, f, "-auto-orient", target]`; rc ≠ 0 → original | 2 | :1404-1424 |
| I-07 | `apply_filters`: CLOCK_ONLY reuses `post_filter_filename`; ALL runs the cmd | 2 | :1367-1402 |
| I-08 | `get_actual_copyto_folder`: **INV-DEFECT** "Default" → `"/usr/share/backgrounds"` on Windows, the patched pictures folder is not reached (`Util.is_home_encrypted` :839 tests `isdir(home)` when home has no `/home/`; MEASURED at 1.4b; INV-DEFECT, ruled S9b); explicit → normpath. `apply_copyto_operation` copies with the `variety-copied-wallpaper-` prefix | 3 | :1506-1538 |
| I-09 | `apply_clock` on → cmd run, target returned | 1 | :1486-1504 |

`test_window_wallpaper.py`:

| ID | Behavior | Cases | Source |
|---|---|---|---|
| WP-01 | `set_desktop_wallpaper` argv = `[script, wallpaper, auto, original_file, display_mode]`: `auto_changed` False → `"manual"`; auto + RefreshLevel.ALL → `"auto"`; auto + other → `"refresh"` | 3 | :2784-2810 |
| WP-02 | `display_mode` passed through unchanged (one case; the 7 params are one code path here, and their mapping is 4.1's surface) | 1 | :2798 |
| WP-03 | `lock_screen=True` uses `set_lock_screen_script` | 1 | :2785 |
| WP-04 | script not executable → no subprocess; `gsettings` None → no-op | 1 | :2805-2810 |
| WP-05 | `TimeoutExpired` and `CalledProcessError` swallowed | 2 | :2799-2804 |
| WP-06 | `get_desktop_wallpaper`: script stdout → path; quoted output stripped; **INV-DEFECT** (ruled S9b, D-14b-5) `file://` substring removed, URI not parsed: `file:///C:/x` → `/C:/x` (`test_wp06_file_uri`); empty and no gsettings → None; not executable → None | 5 | :2733-2765 |

**1.4b count: 72** (36 + 23 + 13), fixed at S9b (I-01[unquoted] added, F-2).

**1.4b section-local adapter functions (merge items, built in parallel).** At `17a94d3` (deleted at `[1.4] chore`, `0475ca7`): `patch_display_size_14b` (1.3 owns `patch_display_size`), `patch_image_size_14b` (1.3 `patch_image_size`), `set_display_modes_14b` (1.3 `display_modes`), `patch_localtime_14b` (1.4a `patch_time`); `set_display_modes_14b` was renamed `set_display_modes`. Also `REFRESH_LEVEL` (`VarietyWindow.RefreshLevel`, rebinds in 3.1), `DISPATCH_TARGETS`. `patch_magick` gives `get_magick_cmd` a fresh `functools.cache` of the upstream function for the test (equivalent to `cache_clear` before and after). `patch_subprocess` also records `Popen` and `call` (no-spawn guard).
**Check (1.4b):** `py -m pytest tests\characterization\test_window_imaging.py tests\characterization\test_window_commands.py tests\characterization\test_window_wallpaper.py`, then CORE at `FLOOR_P0`.
**Known-bad `tests\mutations\phase0\step1_4b.diff`:**

| Hunk | Change | Must fail |
|---|---|---|
| 1 | `process_command`: swap the `next` and `previous` handlers | C-01[next], C-01[previous] |
| 2 | `set_desktop_wallpaper`: swap `original_file` and `display_mode` in argv | WP-01 (all 3) |
| 3 | `build_imagemagick_filter_cmd`: drop `"-scale"` | I-01[argv] |
| 4 | `get_desktop_wallpaper`: drop the `file://` strip | WP-06[file] (`test_wp06_file_uri`) |

**Boundary known-bad (both halves):** B-02.

**Split ruling (S3).** ER-1 §4 estimate: 1,939 diff lines (range 1,811-2,386), over the 1,500-line rule; halves 1.4a 1,049 and 1.4b 890. Two commits `[1.4a]` and `[1.4b]`, two known-bad diffs `tests\mutations\phase0\step1_4a.diff` and `tests\mutations\phase0\step1_4b.diff`, a suite review before each half. No `step1_4.diff`. The only `[1.4]` commit is the post-merge `[1.4] chore: shared helpers to adapter core` (S9a ruling 3), which moves helpers and adds A-02 (`N_core`), no characterization case.
**1.4 count: 142** (70 + 72; S9a F-5, S9b F-2). The gameplan said ~62. Here too the surface sets the count: 24 dispatched dests, 4 precedence chains, and the branch counts of `image_ok`, `change_wallpaper` and `set_wallpaper` read from the source. Size: see the split ruling above.
**Zero:** upstream → all green; boundary over the real suite → 0 findings.
**Fixed:** `N_1.4a` = 70 (S9a), `N_1.4b` = 72 (S9b).

---

## Step 1 gate (Phase 0 GATE + extras)

| # | Command | Pass |
|---|---|---|
| G-1 | `py -3.14 scripts\env\check_env.py --python .venv\Scripts\python.exe` | exit 0, 7 OK |
| G-2 | `py -m pytest tests\harness` | all pass |
| G-3 | the 1.3 check; the 1.4a check; the 1.4b check | all pass |
| G-4 | CORE: `py -m pytest -m "not qt and not legacy_gtk" --min-passed <FLOOR_P0>` | exit 0 |
| G-5 | exactly one class per upstream test: H-12 (inside G-2), plus `py scripts\checks\write_baseline_csv.py --verify cr_scratch\step1_baseline.csv` (the CSV's id/class columns equal `tests/upstream_classes.csv`; known-bad: a copy with one class changed → exit ≠ 0) | exit 0 |
| G-6 | `git -C variety diff --exit-code 07dab4c -- variety jumble variety_lib` | exit 0 |
| G-7 | after G-2..G-4: `git -C variety status --porcelain --untracked-files=no` | empty (no test modified a tracked file; guards against the `write_metadata` JSON fallback overwriting `tests/test.jpg.metadata.json`) |
| G-8 | `host_after.txt` vs `host_before.txt` | no difference (recommend adding `Test-Path C:\tmp\variety` to both captures) |

No gate command passes `--run-network`, `--run-live` or `--run-irreversible`.
