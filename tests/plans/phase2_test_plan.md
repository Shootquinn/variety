# Phase 2 test plan: Windows platform behaviors (Steps 4-6)

Written at Step 4 open (2026-12-09) by the SWE (S1) from `cr_scratch/step4_manager_open.md` §2-§7, §11 (Manager rulings) and ER-4 §0 (`cr_scratch/step4_engineer_report.md`, S2 probes 3a-3e, MEASURED). TP-4.0..TP-4.3 are the Step 4 contract (PR-1). Steps 5 and 6 sections are written at their opens. Source tags are against `characterization-dr2` (`a31608b`), the branch base `master` `ce1fff1` (same CHAR tree) and upstream `07dab4c`. S1 rulings with reasons: `cr_scratch/step4_software_engineer_review.md` §"S1 open: rulings".

## Header

**Thesis.** Phase 2 proves the Windows backend behind the frozen Platform seam does what upstream's Linux paths did, on this host, without touching the user's desktop outside an opt-in live run that restores it. Step 4 proves five things: a bare `pytest` cannot write the registry, set the wallpaper or start PowerShell/reg/rundll32/convert (`[4.0]` desktop guard and its backstop); every CHAR body change after `characterization-dr2` has a `DELTAS.md` row (`[4.0]` `char_deltas.py`); profile identity has one root shared by `variety.profile` and `known_folders()` (4.1a); wallpaper set/get maps the seven display modes to `WallpaperStyle`/`TileWallpaper` REG_SZ and SPI, mocked and live (4.1b, 4.1c); and the lock screen is hidden with the hook precedence intact (4.3).

**Scope.** Step 4: `[4.0]`, 4.1a, 4.1b (one commit, S8), 4.1c, 4.3. 4.2 is not run (TP-4.2). Out of scope: any lock-screen API or `ContentDeliveryManager` write; `--run-irreversible`; `--run-network`; the host move (5.1, HG-1); `tool_path`, `subprocess_kwargs`, `find_font_file` bodies (6.1); `variety.conf` placeholders, sanitizer, M4, M6, M7 (5.4); push, tag, merge (R-7).

**Paths.** As Phase 1: relative to the clone `variety/` unless they start with `cr_scratch/`. `py` = `.venv\Scripts\python.exe`. Commands run from `variety\` in PowerShell.

**Markers.** As Phase 1; no new marker. `pytest.ini:15` text from `[4.0]`: `legacy_gtk: registered with 0 users through Phase 5 (O-10); excluded from CORE`. The CORE command does not change.

**Labels.** As Phase 1 (RED-B, INV, INV-DEFECT, REBIND; Source VERIFIED / MEASURED / DERIVED / UNVERIFIED). The label **invariant** marks a row that passes at its first run (principle 10); its known-bad control is its evidence.

**Harness rules.** Phase 0 rules 1-4 and Phase 1 rules 5-8 stand. Added:

9. **Desktop guard** (`tests/_harness/desktopguard.py`, from `[4.0]`). Installed at `pytest_configure` for every run, beside the network guard. Three layers, each raising `LiveBlocked(HarnessViolation)` after logging violation kind `live` (`tests/_harness/violations.py` gains both):
   - **registry:** module patches on `winreg.SetValueEx`, `SetValue`, `CreateKey`, `CreateKeyEx`, `DeleteValue`, `DeleteKey`, `DeleteKeyEx` (gameplan Open precondition).
   - **subprocess:** `subprocess.Popen` replaced by a subclass whose `__init__` checks the first token of `args` (list item 0, or the first quoted or bare token of a string) before `super().__init__`. Blocked basenames, case-insensitive, with or without `.exe`: `powershell`, `pwsh`, `reg`, `rundll32`, `convert` (S1 ruling C-convert: System32 `convert.exe` is the FAT-to-NTFS volume converter, reached by `imaging.py:43`'s bare fallback; ER-4 §0 correction 3, MEASURED). `magick` is not guarded.
   - **SPI:** one in-process `sys.addaudithook` hook on `ctypes.call_function` (S1 ruling P-5 = option (a), on ER-4 §0 probe 3a, MEASURED: the event carries the function pointer and the argument list with the SPI action first; the pointer is the same integer under `ctypes.windll.user32` and `ctypes.WinDLL("user32", use_last_error=True)`; a raise in the hook stops the call). The guard resolves the address of `user32!SystemParametersInfoW` once at install (`ctypes.cast(fn, ctypes.c_void_p).value`) and blocks every call to that address whose action is not in the allowlist `{0x0073}` (SPI_GETDESKWALLPAPER). Python offers no way to remove an audit hook: the hook stays registered for the session and reads a module flag `lifted`.
   - **Lift:** only for an item marked `live_windows` in a run given `--run-live`, across its setup, call and teardown phases (the wrapper restores in teardown; the network guard lifts the call phase only). Lift = registry and subprocess patches removed and `lifted = True`; both restored at the item's teardown end. `desktop_allowed(markers, flags)` is the pure decision function.
   - A mocked test that monkeypatches `winreg` or `variety.platform.windows._win32` replaces the guard's patch for its duration and never reaches the audit layer; monkeypatch restores the guard.
10. **Backstop for guard-weakening controls** (`tests/_harness/desktop_backstop.py`, the `net_backstop.py` pattern). Every control that weakens the desktop guard or the network guard runs in a subprocess (fixture script under `tests/harness/fixtures/`) that installs the guard (or its weakened copy) first and then `desktop_backstop.install()`: audit hooks run in registration order, so the backstop fires only on an event the guard let through. It blocks the audit events `winreg.CreateKey`, `winreg.SetValue`, `winreg.DeleteKey`, `winreg.DeleteValue` (the seven registry calls fire these four, ER-4 §0 correction 5, MEASURED), `subprocess.Popen` whose first command-line token has a blocked basename (the event's `args` is the `list2cmdline` string on Windows, ER-4 §0 correction 4, MEASURED), and `ctypes.call_function` at the SPI address with an action outside the allowlist. On a block it writes `desktop backstop: <event> <detail>` to stderr and raises `BackstopBlocked(OSError)`. The basename list, the first-token parser and the SPI address function live once, in `desktop_backstop.py`; `desktopguard.py` imports them. Interface (S4, ER-4 §P correction 1): `desktop_backstop.install()`, `installed()`, `blocked_command(args)` (list, PathLike argv[0], or command-line string), `spi_address()`, `BackstopBlocked`; `desktopguard.install()`, `uninstall()`, `installed()` (False while lifted), `desktop_allowed(markers, flags)`, `desktopguard.blocked_command is desktop_backstop.blocked_command`. Both fixture scripts exit 3 before any foreign call unless `spi_address()` equals the cast address of `ctypes.windll.user32.SystemParametersInfoW`. Host-driving children (the HL-01 driver, `tests/core/fixtures/run_guarded.py`, the 4.1b MR-01 driver) install the backstop after their network hook (S4 FIX-5).
11. **Windows bindings.** Modules under `variety/platform/windows/` reach `winreg` and `subprocess` by attribute access at call time (`winreg.SetValueEx(...)`; no `from winreg import …`, no `from subprocess import …`) and reach Win32 through one accessor module, `variety/platform/windows/_win32.py` (lazily created `ctypes.WinDLL(name, use_last_error=True)` objects with `argtypes`/`restype`, read at call time as `_win32.user32()`). `ctypes.WinDLL`, `ctypes.windll`, `ctypes.OleDLL`, `ctypes.CDLL` appear only in `_win32.py`. The accessor is the mock seam; the audit hook is the guard. Literals (`APPDATA`, `LOCALAPPDATA`, `WINDIR`, folder GUIDs, SPI and registry constants) live only under `variety/platform/windows/` (NL-01 unchanged). Checked by BW-01.
12. **Live tests** construct `WindowsPlatform()` directly; `VARIETY_PLATFORM` stays `fake` and the session check already exempts `live_windows` items (`tests/conftest.py`). Every live test runs inside `preserved_desktop_state` (TP-4.1c).

**DELTAS rule and CHAR command.** From `characterization-dr2` CHAR is a regression suite. Every test-function difference under `tests/characterization/` since the tag (body, decorators, docstring, expected value, added, deleted, renamed) and every module-level or support-file difference needs a row in `tests/characterization/DELTAS.md` in the same commit. `char_deltas.py` skips `_subject.py` (REBIND governs it) and `DELTAS.md`. A renamed test needs one row naming both ids. CHAR command before `[4.0]`: `py -m pytest -m characterization` then `git diff --exit-code characterization-dr2 -- tests/characterization`. From `[4.0]`: `py -m pytest -m characterization` (266 passed, 0 failed/skipped/xfailed) then `py scripts\checks\char_deltas.py characterization-dr2` (exit 0).

**`DELTAS.md` format.** One Markdown table with outer pipes, header exactly: `| ID | Test id(s) | Old invariant | New invariant | DR or M-item | Sub-task | Commit subject |` (S4, ER-4 §P correction 4). Test ids are backticked, comma-separated, relative to `tests/characterization/`: `<file>::<function>` or `<file>::<Class>::<method>`, optional `[param]` suffix (matches its function); `none` when the row explains behavior no CHAR case freezes. IDs `DL-1`, `DL-2`, … in order.

**Mutation protocol (Phase 2).** Phase 1's five steps with `cr_scratch\step4_logs\` for the snapshots and sets; new and regenerated diffs in `tests/mutations/phase2/`. Never commit with a mutation applied. A control diff targets tracked files only; the snapshot hashes of untracked files are taken after CRLF → LF (`git apply` under `core.autocrlf=true` rewrites an untracked file with CRLF, ER-4 §P S5 correction 2); a difference left after that stops the run (S6).

**Mutation parity.** After every commit that edits a CHAR-covered production module (4.1a: `Util.py`, `profile.py`; 4.1b: `core/commands.py`), apply each live copy to HEAD over all of CHAR. Live copies at open (ER-4 §0, MEASURED): `tests/mutations/phase0/step1_3.diff` **49**, `tests/mutations/phase1/step3_1b.diff` **8**, `tests/mutations/phase1/step3_2b2.diff` **13**. `[4.1a] D-13-5` rewrote the `set_profile_path` lines `step1_3.diff`'s last hunk deletes, so `[4.1a] Profile roots` carries `tests/mutations/phase2/step4_1a_step1_3.diff` (that hunk retargeted, the other seven unchanged; fired 49, the set differing from the reference only by the PR-04 rename, DL-9; ER-4 §1a S7, MEASURED); it is the live copy from then on. `[4.1b]` changes `commands.py`'s `file://` line, which `step3_2b2.diff` hunk 2 deletes (`@@ -127,7 +127,6 @@`; Phase 1 H34 named the same hunk in `step3_2b1.diff`, the copy `step3_2b2.diff` replaced): the whole diff is copied to `tests/mutations/phase2/step4_1b_2b2.diff` with hunk 2 retargeted to delete the new `file:` URI parse; the copy fires its set (MEASURED, saved) and is the live copy from then on. A reference count changes only where a flipped INV-DEFECT case changes a fired set; each change is MEASURED and logged with the case's `DELTAS.md` row.

**REBIND.** Unchanged from Phase 1: every `_subject.py` edit is the edit, its retargeted hunk in `tests/mutations/phase2/` applied and fired (set MEASURED, saved to `cr_scratch\step4_logs\<id>_set.txt`), reversed, and a Process Learning row in ER-4. None planned in Step 4 (TP-4.1a "REBIND").

**CORE floor (Phase 2).**

`FLOOR_P2 = FLOOR_P1 + N_4.0 + N_4.1a + N_4.1b + N_4.1c + N_4.3 + N_5 + N_6 (+ N_fix)`

| Term | Meaning | Value | Fixed at |
|---|---|---|---|
| `FLOOR_P1` | Phase 1 final | **601** (MEASURED on `win/phase2-platform` at `ce1fff1`, S2: 601 passed, 602 exits 1) | fixed |
| `N_4.0` | `[4.0]` (`[4.0a]` + `[4.0b]` if split) | **23** (S4; MEASURED at `[4.0]` `2fb609a`: CORE 624, 625 exits 1) = DG-01..DG-09 9 + BW-01 2 + CD-01..CD-07 12; one commit, no split (S4) | fixed (S6) |
| `N_4.1a` | `[4.1a] M5` + `[4.1a] D-13-5` + `[4.1a] Profile roots` | **20** = 5 + 2 + 13 (S6 added PF-02 [no_keywords], KF-02 [lookup_raises]; MEASURED at `d718101` / `87eddcb` / `89551f6`) | fixed (S8) |
| `N_up` | upstream cases that change class in Phase 2 | **1**: `TestUtil::test_collapseuser` passes after M5 (XPASS(strict) under `posix_path`), reclassified `offline` in `tests/upstream_classes.csv` in `[4.1a] M5` (ER-4 §1a S7 correction 1, MEASURED: CORE 630, xfailed 3 → 2) | fixed (S8) |
| `N_4.1b` | `[4.1b]` (one commit; S8 confirmed the no-split call on the MEASURED red stage: 703 test lines, ≈ 1,150 once-counted) | **25** planned = b1 rows 17 + b2 rows 8 | S10 review |
| `N_4.1c` | `[4.1c]` CORE (mocked wrapper, restore script, read-back) | **10** planned | S10 suite review |
| `L_4.1c` | `live_windows`, not in CORE | **8** (WL-01 7 + WL-02 1) | S10 suite review |
| `N_4.3` | `[4.3]` | **3** planned | S12 suite review |
| `N_5`, `N_6` | Steps 5-6 CORE | **153** planned (DERIVED: gameplan check lines 5.1 ~42 + 5.2 ~18 + 5.3 ~24 + 5.4 ~44 + 6.1 ~16 − 3 (`display_geometry` body rows moved to 4.1b) + 6.2 ~12; 6.3, 6.4 are `qt`) | Steps 5, 6 open |
| `N_fix` | review-fix additions | 0 | each review |

**Step 4 new CORE cases 81** (23 + 20 + 25 + 10 + 3; S4 added CD-02 [decorator]; S6 added PF-02 [no_keywords], KF-02 [lookup_raises]; planned at open, Manager 59; the forecast 70-74 plus GE-01..GE-03 for `display_geometry`, ER-4 §0 correction 1). CHAR stays 266 (four bodies flip, none added). **Step 4 floor = 601 + 81 + `N_up` 1 = 683** (planned; S8). **`FLOOR_P2` = 683 + 153 = 836** (planned; the Step 0 "~174 CORE" covered all of Phase 2, Step 4's ~20 included). Floors in force after each commit (planned, DERIVED):

| Commit | Adds | Floor |
|---|---|---|
| `[4.0]` (one commit, S4) | 23 | **624** |
| `[4.1a] M5: …` | 5 + `N_up` 1 | **630** (MEASURED) |
| `[4.1a] D-13-5: …` | 2 | **632** (MEASURED) |
| `[4.1a] Profile roots and known_folders` | 13 | **645** (MEASURED) |
| `[4.1b] Wallpaper backend: …` (one commit, S8) | 25 | **670** |
| `[4.1c] …` | 10 | **680** |
| `[4.1c] Q-6: …` (if run) | 0 | 680 |
| `[4.3] …` | 3 | **683** |

Each floor run also runs `<floor>+1` and expects exit 1. A review fix that adds cases raises every later floor by the same amount. Forecast: Step 3 grew 20 % over its open contract; a measured Step 4 near 85-90 is not chased.

**Sizes (O-1 once-counted, DERIVED at 33.5 test-side lines per case; red-stage calls on MEASURED test lines over 1,500).** `[4.0]` 22 × 33.5 ≈ 740 + production ≈ 430 → **≈ 1,170**: at or over 960, so the split point is pre-declared: `[4.0a]` guard, backstop, violation kind, plugin lift, `pytest.ini` text, BW-01 (≈ 600) / `[4.0b]` `char_deltas.py`, `DELTAS.md` DL-1..DL-6 (≈ 570); S4 on the MEASURED red stage: ≈ 1,290, no split. 4.1a ≈ 600 + 200 ≈ **800** (three commits already). 4.1b ≈ 840 + 500 ≈ **1,340**: pre-declared `[4.1b1]` (≈ 870) / `[4.1b2]` (≈ 470). 4.1c (10 CORE + 8 live) ≈ 600 + 280 ≈ **880**. 4.3 ≈ **110**. Step 4 ≈ 4,300. S2's baseline (ER-4 §0 §5) used the Manager's counts; these use the rows below.

---

## TP-4.0 Open precondition: desktop guard, backstop, `char_deltas.py`, `DELTAS.md` (commit `[4.0]`)

**Files.** `tests/_harness/desktopguard.py`; `tests/_harness/desktop_backstop.py`; `tests/_harness/violations.py` (kind `live`, `LiveBlocked`); `tests/_harness/plugin.py` (install at configure, lift per rule 9, uninstall at unconfigure); `pytest.ini:15`; `tests/harness/test_desktop_guard.py`; `tests/harness/fixtures/desktop_spi_probe.py`, `desktop_weakened_probe.py`; `scripts/checks/windows_bindings.py`, `tests/checks/test_windows_bindings.py`; `scripts/checks/char_deltas.py`, `tests/checks/test_char_deltas.py`; `tests/characterization/DELTAS.md`. Lands before any 4.1 test or production code.

**Desktop guard and backstop rows** (`[4.0a]`; `tests/harness/test_desktop_guard.py` unless named).

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| DG-01 | unmarked registry write | In-process, unmarked: each of the 7 patched `winreg` names called against `HKEY_LOCAL_MACHINE\SOFTWARE\variety-probe-nonexistent` raises `LiveBlocked`; `expect_violation("live")` consumes one entry per call; the case first asserts `IsUserAnAdmin() == 0` and fails if not (a guard miss then meets an OS access-denied, a third layer). One case iterating the 7 names; the failure message lists every name that did not raise | 1 | node | gameplan Open precondition; probe 3a | RED-B |
| DG-02 | unmarked PowerShell spawn | `subprocess.Popen(["powershell", "-c", "exit 0"])` and `subprocess.run(["pwsh.exe", "-c", "exit 0"])` → `LiveBlocked`, kind `live`, no process started (a miss runs `exit 0`, harmless) | 1 | node | gameplan known-bad | RED-B |
| DG-03 | first-token matcher (pure) | Table: blocked `powershell`, `POWERSHELL.EXE`, `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`, `pwsh`, `reg.exe`, `rundll32`, `convert`, `C:\Windows\System32\convert.exe`, string `"powershell -c \"exit 0\""` (probe 3a form), string `"\"C:\Program Files\PowerShell\7\pwsh.exe\" -c x"`; allowed `magick`, `magick.exe`, `python.exe`, `cmd.exe`, `regedit`, `regsvr32`, `register.exe`, `converter.exe`, `""` | 1 | node | ER-4 §0 corrections 3, 4 | RED-B |
| DG-04 | SPI set blocked, both loaders | Subprocess `desktop_spi_probe.py --set`: installs the guard as the plugin does, then the backstop; calls `SystemParametersInfoW(0x0014, 0, "<tmp>\\nonexistent.jpg", 0)` through `ctypes.windll.user32` and through `ctypes.WinDLL("user32", use_last_error=True)` → stdout `spi set blocked: LiveBlocked` twice; stderr holds no `desktop backstop:`; exit 0. fWinIni 0 and a nonexistent file: Learn says the set fails for a missing file (FC §3.1), a third layer | 1 | subprocess | P-5 (a); probe 3a; FC §3.1 | RED-B |
| DG-05 | SPI read allowed (zero) | Same script `--get`: SPI_GETDESKWALLPAPER (0x0073, MAX_PATH buffer) returns 1 and a string; `GetSystemMetrics(0)` returns > 0; nothing logged | 1 | subprocess | probe 3a/3b | INV (invariant once DG-04 exists; DG-04 is its known-bad) |
| DG-06 | lift decision (pure) | `desktop_allowed(markers, flags)`: `{live_windows}` + `run_live` → True; `{live_windows}` alone → False; `{}` + `run_live` → False; `{network}` + `run_network` → False; `{live_windows, live_irreversible}` + `run_live` → True (the plugin skips it earlier without `--run-irreversible`) | 1 | node | gameplan Open precondition | RED-B |
| DG-07 | lift scope | pytester inner run with `--run-live`, two items: a `live_windows` item whose fixture and body record `desktopguard.installed()` in setup, call and teardown → False ×3; an unmarked item → True; after the inner session `installed()` is True. No OS call | 1 | pytester | rule 9 | RED-B |
| DG-08 | weakened guard behind the backstop (known-bad, G-48) | Subprocess `desktop_weakened_probe.py`: guard not installed, backstop installed; calls `winreg.SetValueEx` on the HKLM nonexistent key, `Popen(["powershell", "-c", "exit 0"])`, SPI set as DG-04 → each prints `<op> blocked: BackstopBlocked`; stderr holds `desktop backstop: winreg.SetValue`, `desktop backstop: subprocess.Popen`, `desktop backstop: ctypes.call_function`; exit 0 | 1 | subprocess | Manager §4 item 6; Step 3 C-61 | RED-B |
| DG-09 | swallowed violation still fails | pytester inner unmarked test: `try: winreg.SetValueEx(...)` with a bare `except: pass` → inner test fails with "violation(s) logged during the call" naming kind `live` | 1 | pytester | Phase 0 rule 2 (H-05/H-06 pattern) | RED-B |
| BW-01 | Windows-binding rule (rule 11) | `scripts/checks/windows_bindings.py` over `variety/platform/windows/**`, output `binding: <path>:<line>: <finding>`: [zero] 0 findings at HEAD; [planted] a `tmp_path` module with `from winreg import SetValueEx`, `from subprocess import Popen` and `ctypes.WinDLL("user32")` outside `_win32.py` (lines 2-4), plus an allowed `winreg.SetValueEx(...)` attribute call and a sibling `_win32.py` holding `ctypes.WinDLL("user32")`, both files passed → exactly 3 findings (S4) | 2 | checker output | Manager §4 item 6; rule 11 | [zero] **invariant** at `[4.0]` (only `backend.py` exists); [planted] RED-B |

**Controls recorded in ER-4 §P (not cases), mutation protocol on the guard:** blocked basename list without `powershell` → DG-02 and DG-03 fail, log holds `desktop backstop: subprocess.Popen`; audit layer gated off (`lifted = True` at install) → DG-04 fails, its stderr holds `desktop backstop: ctypes.call_function`; the 7-name patch list without `DeleteKeyEx` → DG-01 fails naming `DeleteKeyEx: BackstopBlocked`, log holds `desktop backstop: winreg.DeleteKey`. Every control runs in a pytest child that installs the backstop before pytest starts (S4 FIX-1); command from `variety\`: `py -I -c "import sys; sys.path.insert(0, '.'); from tests._harness import desktop_backstop as b; b.install(); import pytest; sys.exit(pytest.main(['-p', 'no:cacheprovider', '-rA', *sys.argv[1:]]))" <node ids> *> <log>`. `desktop_weakened_probe.py` skips every operation after one that did not stop with `BackstopBlocked` and exits 4 (S4 FIX-2).

**Existing suites under the guard.** `[4.0]` adds `convert` to the blocked list. Any CORE or CHAR case that reaches a real `subprocess.Popen` of `convert` (the `imaging.py:43` fallback with `tool_path("magick")` None) now fails on `LiveBlocked`. The `[4.0]` red run reports each such case in ER-4 §P with its stack; the SWE rules each at S4 (expected: none, since CHAR patches subprocess and core imaging tests set a `magick` tool).

**`char_deltas.py` rows** (`[4.0b]`; `tests/checks/test_char_deltas.py`).

`py scripts\checks\char_deltas.py <tag> [--repo PATH]`. Compares `<tag>` with the working tree (staged and unstaged edits and untracked files count, so it gates before the commit). Unit: each test function or method in `tests/characterization/test_*.py`, compared as the AST of the whole `def` (decorators and docstring included); module-level names in those files (assignments, other `def`s, `import` block as `<imports>`); every other file under `tests/characterization/` by content. Excluded: `_subject.py` (prints `REBIND: tests/characterization/_subject.py changed since <tag>`), `DELTAS.md`, `__pycache__`. Exit 0: every difference matched by a row and every row's test ids name something present at the tag or in the tree; prints `rows: <n>`, one `matched:` line per difference. Exit 1: names each unmatched difference (`unmatched: <id> (body|added|deleted|module|file)`) and each orphan row (`orphan row: <ID> <test id>`). Exit 2: unknown tag, or `DELTAS.md` missing or not the one 7-column table (message names the line). **Orphan row → exit 1** (S1 ruling): a row naming nothing is a typo or a stale row, cheap to fix, and a warning would be read once and ignored.

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| CD-01 | real clone (zero) | `char_deltas.py characterization-dr2` on the clone → exit 0, `rows: 6` at `[4.0]` (the count asserted is the number of rows in the tree's `DELTAS.md`) | 1 | subprocess | gameplan Standing commands CHAR | RED-B (script absent) |
| CD-02 | body change | `tmp_path` git repo with a tag and a two-file CHAR tree: [clean] → 0; [body_no_row] one expected value edited → 1, `unmatched: test_a.py::test_x (body)`; [body_row] same edit plus a row whose test id carries a `[param]` suffix → 0; [decorator] `test_b.py` `parametrize` `[1, 2]` → `[1, 3]`, no row → 1, `unmatched: test_b.py::test_b1 (body)` (S4: the CHAR count misses it) | 4 | subprocess | §4 item 7 | RED-B |
| CD-03 | added or deleted test | [added] new `test_y` no row → 1 `(added)`; [deleted] `test_x` removed no row → 1 `(deleted)` | 2 | subprocess | §4 item 7 | RED-B |
| CD-04 | non-test difference | [module_name] module constant edited (the `PROFILE_ID_WORK` pattern) → 1 `unmatched: test_a.py::PROFILE_ID_WORK (module)`; [support_file] `fixtures/f.txt` edited → 1 `unmatched: fixtures/f.txt (file)` | 2 | subprocess | §4 item 7 | RED-B |
| CD-05 | exclusions | `_subject.py` and `DELTAS.md` edited, nothing else → 0, stdout holds the `REBIND:` line | 1 | subprocess | S1 ruling `_subject.py` | RED-B |
| CD-06 | orphan row | row naming `test_a.py::test_missing` → 1, `orphan row: DL-1 test_a.py::test_missing` | 1 | subprocess | S1 ruling | RED-B |
| CD-07 | usage errors | `DELTAS.md` with a 6-column header → 2 naming the line; tag `no-such-tag` → 2 | 1 | subprocess | — | RED-B |

**`DELTAS.md` rows at `[4.0b]`** (texts from the phase 1 plan Open DL-1..DL-5 and the gameplan DELTAS backlog GD-42; commit subject column `[4.0] Open precondition: desktop guard, DELTAS.md, char_deltas.py`, or `[4.0b] …` if split).

| ID | Test id(s) | Old invariant | New invariant | DR or M-item | Sub-task |
|---|---|---|---|---|---|
| DL-1 | none | A `--profile` run writes a per-profile `.desktop` launcher and notifies "New desktop entry" (`create_desktop_entry`) | No launcher and no notification; `create_desktop_entry` deleted at `[3.1a1]` | NR-1 | 3.1a |
| DL-2 | none | `reload_config` `min_width`/`min_height` from `Gdk.Screen` width/height (logical pixels under HiDPI) | From `Platform.display_geometry().virtual` in physical pixels; equal at scale 1.0 | DR-13 | 3.1a (S5) |
| DL-3 | none | A clock font with no file: `""` substituted, magick draws the clock with its default font | No clock drawn; WARNING logged (`find_font_file` None) | DR-13 | 3.2a (C-24) |
| DL-4 | `test_window_wallpaper.py::test_wp06_get_desktop_wallpaper`, `test_window_wallpaper.py::test_wp02_display_mode_passthrough` | `get_wallpaper` script unbounded; a mode outside the seven applied by the gsettings fallback | `get_wallpaper` hook bounded at 10 s (the timeout is outside WP-06's record, CHAR ruling S10); a mode outside `MODES` reaches the hook, then the backend refuses it with `ValueError`, nothing applied, logged (PM-1) | DR-12, DR-4 | 3.2b1 |
| DL-5 | none | Slideshow "all" monitors: one `variety-slideshow` per Gdk monitor with `--monitor` | One process without `--monitor`; unreachable while `capabilities().slideshow` is False; 5.2 may replace it with a monitor count (SS-1) | DR-10 | 3.2b1 |
| DL-6 | none | Metadata read: a non-UTF-8 tag lost only that tag (GExiv2) | `core.metadata` (pyexiv2): one non-UTF-8 tag empties its whole Exif/IPTC/XMP section | DR-2 (Q-3 pyexiv2) | 2.4a (GD-42) |

DL-6 is a standing delta for DD-1 with no fix owner: no AC check and no 9.3 e2e check reads a file with a non-UTF-8 tag (DERIVED from the gameplan AC traceability table).

**C-66 ruling: leave.** `tests/core/fixtures/` holds subprocess entry points run as scripts (`run_guarded.py`, `hl03_net_probe.py`); LINT-1 covers `variety/core` and `variety/platform` only; S16 C-56 deleted an unused fixtures `__init__.py` on the same reasoning. The Engineer adds no file; the phase 1 plan Open stays closed.

**Check:** `[4.0a]` `py -m pytest tests\harness\test_desktop_guard.py tests\checks\test_windows_bindings.py tests\harness`; `[4.0b]` `py -m pytest tests\checks\test_char_deltas.py`; `py -m pytest --markers` shows the new `legacy_gtk` text; then CORE at the floor in force, CHAR (from `[4.0]` with `char_deltas.py`).
**Zero:** DG-05; BW-01 [zero]; CD-01; CD-02 [clean].
**Known-bad:** DG-01..DG-04, DG-08 (behind the backstop), DG-09; BW-01 [planted]; CD-02..CD-07; the three guard controls above.
**CHAR:** no body change; 266; `char_deltas.py` exit 0 with `rows: 6`.
**REBIND:** none. **Parity:** not required (no CHAR-covered production module edited); run once at `[4.0]` with the guard installed to show the guard leaves the fired sets at 49 / 8 / 13.
**Count:** **23** (S4). **Size:** red stage MEASURED 701 test lines, ≈ 1,290 once-counted estimated (S4); commit MEASURED 1,510 added / 5 deleted once-counted with 52 control-diff lines, plan outside O-1 (ER-4 §P). The split trigger is the red-stage figure; the 15-line overrun is an estimating miss (`char_deltas.py` 303 against ≈ 220), recorded, no rework (S6).
**Fixed:** `N_4.0` 23 at S6.

---

## TP-4.1a Profile roots and `known_folders` (three commits)

**Commit plan.** (1) `[4.1a] M5: collapseuser escapes the home and matches either separator` (only `Util.collapseuser`, CU-01, CHAR U-07[backslash] and O-12 bodies, rows DL-7, DL-8). (2) `[4.1a] D-13-5: a native or separator-bearing profile path is a path` (only `profile.py`'s path test, `_profile_arg` deleted from `variety/core/headless.py`, PF-01, HP-01 [native_abs], CHAR PR-04 body, row DL-9). (3) `[4.1a] Profile roots and known_folders` (keywords, host roots, `windows/folders.py`, `known_folders()`, the rest). Each commit stages only its own cases: commit 2 adds `test_profile_roots.py` holding PF-01 alone and HP-01 parametrized `["native_abs"]`; commit 3 adds PF-02, PF-03, HP-01 [name], [default], the KF rows and the identity-needle change. No case lands marked xfail, skip or deselected to get a commit through its floor (S6).

**Behavior.**
- **M5.** `Util.collapseuser(path)`: `home = os.path.expanduser("~")`; the pattern is `^` + the home split on `/` and `\`, each part `re.escape`d, joined by `[\\/]`, then `([\\/])`; replaced by `~` + the matched separator. `collapseuser` returns a path equal to the home, or one whose prefix only resembles it, unchanged (upstream requires the separator).
- **D-13-5.** `set_profile_path(p, *, default=None, profiles=None)`: falsy `p` → `default` (None → upstream `~/.config/variety/`). `p` is a path when `os.path.isabs(p)` or it holds `/` or `os.sep`; otherwise a name → `profiles.rstrip("/\\") + "/" + p` (`profiles` None → upstream `~/.config/variety-profiles`). `set_profile_path` appends a trailing `/` unless the value ends in `/` or `\` (upstream rule; native separators inside the value are kept, so `C:\p\q` → `C:\p\q/`; DD-1 records the mixed form). `is_default_profile()` compares `normpath` against the `default` of the last call (upstream comparison, stored root). Every call sets all three module values, so a call with no keywords restores upstream roots. `profile.py` imports nothing from `variety.platform`.
- **Host.** `variety/core/headless.py`: `platform = get_platform()` → `folders = platform.known_folders()` → `set_profile_path(options.profile, default=folders["config"], profiles=folders["profiles"])` → `set_current(s)` → `VarietyEngine(None, s, ui, platform)`. The identity line becomes `profile_key(engine.config_folder) == profile_key(get_profile_path())` and the host logs `headless: profile <path>` with the resolved path. `test_headless.py` holds the identity text once, as the module constant `IDENTITY_NEEDLE`, matched as an exact substring by HL-01 and HP-01: `headless: profile_key(engine.config_folder) == profile_key(--profile) True` through commit 2, `headless: profile_key(engine.config_folder) == profile_key(get_profile_path()) True` from commit 3 (S6; a wildcard needle accepts a tautology). `_profile_arg` deleted (PP-1).
- **`known_folders()`** (`variety/platform/windows/folders.py`, called by `WindowsPlatform.known_folders`). Roaming = `%APPDATA%`, else `SHGetKnownFolderPath(FOLDERID_RoamingAppData)`, else `~\AppData\Roaming`; Local = `%LOCALAPPDATA%`, else `FOLDERID_LocalAppData`, else `~\AppData\Local`; Pictures = `SHGetKnownFolderPath(FOLDERID_Pictures)`, else `~\Pictures`; Windows = `%WINDIR%`, else `%SystemRoot%`, else `C:\Windows`. Keys: `config` = Roaming`\variety`, `cache` = Local`\variety`, `profiles` = Roaming`\variety-profiles`, `pictures`, `system_wallpapers` = Windows`\Web\Wallpaper`. Each fallback taken logs a WARNING naming the source that failed. Never raises (`Options.set_defaults` reads `pictures` on every options load; the `Util` delegate has no fallback from `[2.4b]`). `SHGetKnownFolderPath(rfid, 0, None, &ppszPath)` with `CoTaskMemFree` on the returned buffer; nonzero HRESULT → fallback. GUIDs: `FOLDERID_Pictures` `{33E28130-4E1E-4676-835A-98395C3BC3BB}`, `FOLDERID_RoamingAppData` `{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}`, `FOLDERID_LocalAppData` `{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}` (MEASURED: each returned HRESULT 0 and the expected path on this host, ER-4 §0 probe 3c; source to cite: Microsoft Learn "KNOWNFOLDERID", `KnownFolders.h`; FC-4 verifies the page).

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| CU-01 | M5 `collapseuser` (`tests/core/test_collapseuser_windows.py`; commit 1) | Home via `_subject.set_home`-style env: [native_home] home `C:\Users\u`, `C:\Users\u\.config\variety` → `~\.config\variety`; [mixed_sep] home `C:\Users\u`, `C:/Users/u/x` → `~/x`; [regex_chars] home `C:\Users\a.b+c(1)`: `C:\Users\aXb+c(1)\x` unchanged, `C:\Users\a.b+c(1)\x` → `~\x`; [prefix_only] home `C:\Users\u`, `C:\Users\u2\x` unchanged; [home_itself] `C:\Users\u` unchanged | 5 | node | M5; D-13-1/2; W2-SE2 N-6 | RED-B ([native_home], [mixed_sep], [regex_chars] raise `re.error`; [prefix_only], [home_itself] raise too with a native home) |
| PF-01 | D-13-5 relative separator path (`tests/core/test_profile_roots.py`; commit 2) | `set_profile_path("p\\q")` → `get_profile_path(expanded=False) == "p\\q/"` (a path; upstream read it as a name) | 1 | node | D-13-5 | RED-B |
| HP-01 | host profile roots (`tests/core/test_headless.py`, HL-01 driver; the driver sets FakePlatform `config` and `profiles` under `tmp_path` before `run_module`) | `--quit` run exits 0 ≤ 20 s; log `headless: profile <expected>`, identity line True, the profile directory exists: [native_abs] `--profile <tmp>\p` (backslashes) → `<tmp>\p/` (commit 2); [name] `--profile work` → `<profiles>/work/`; [default] no `--profile` → `<config>/` (commit 3) | 3 | subprocess | W2-SE2 F-3; PP-1 | RED-B ([native_abs] passes today through `_profile_arg`; it is the evidence the deletion keeps the behavior; [name], [default] fail: upstream roots) |
| PF-02 | keywords (commit 3) | [name_profiles] `set_profile_path("work", default=D, profiles=P)` → `P/work/`; [none_default] `set_profile_path(None, default=D, profiles=P)` → `D/`; [is_default] after [none_default] `is_default_profile()` True, after `set_profile_path("work", default=D, profiles=P)` False. [no_keywords] after a call with `default=D, profiles=P`, `set_profile_path("work")` → `~/.config/variety-profiles/work/` and `set_profile_path(None)` → `~/.config/variety/` with `is_default_profile()` True (keywords do not stick; the frozen GTK shell and CHAR call without them, S6). A fixture restores the three module values | 4 | node | W2-SE2 F-3 | RED-B (`TypeError`) |
| PF-03 | `profile.py` stays Platform-free | AST: no import of `variety.platform` or any submodule in `variety/profile.py` | 1 | node | W2-SE2 F-3 | **invariant** (known-bad: a planted `from variety.platform import get_platform` line in a scratch copy → fails; control in ER-4) |
| KF-01 | keys and values, mocked | `folders.py` with `os.environ` APPDATA `X:\Roaming`, LOCALAPPDATA `X:\Local`, WINDIR `X:\Windows` and `_win32` `SHGetKnownFolderPath` faked to return `X:\Pics` → exactly `{config: X:\Roaming\variety, cache: X:\Local\variety, profiles: X:\Roaming\variety-profiles, pictures: X:\Pics, system_wallpapers: X:\Windows\Web\Wallpaper}`; key set equals `variety.platform.fake.FOLDER_KEYS`; `CoTaskMemFree` called once, on the Pictures buffer (S6) | 1 | node | gameplan 5.4 roots; W2-SE2 F-3; U-2 | RED-B |
| KF-02 | never raises, mocked; every fallback named in Behavior has a case (S6) | [pictures_fail] HRESULT `0x80070002` → `pictures` = `<home>\Pictures`, one WARNING; [env_unset] APPDATA, LOCALAPPDATA and WINDIR absent, SystemRoot `Z:\Win` → Roaming and Local from the faked `FOLDERID_RoamingAppData` and `FOLDERID_LocalAppData`, `system_wallpapers` `Z:\Win\Web\Wallpaper`; [all_fail] every env var absent and every call failing (and `CoTaskMemFree` never called on a NULL buffer) → five home-based or `C:\Windows`-based values, no exception, WARNING records naming each of Roaming, Local, Pictures and Windows; [lookup_raises] every env name absent and the faked `SHGetKnownFolderPath` raising `OSError` → the [all_fail] values, no exception, each WARNING naming the error | 4 | node | S19; W2-SE F-5 | RED-B |
| KF-03 | real lookup on this host (read-only; constructs `WindowsPlatform()` directly) | `folders._known_folder(guid)` returns a non-None absolute path for each of the three GUIDs (a wrong GUID fails here instead of falling back); `WindowsPlatform().known_folders()["pictures"]` equals the Pictures result; values logged to the test output | 1 | node | ER-4 §0 probe 3c (MEASURED: Pictures `C:\Users\Quinn Morley\OneDrive\Pictures`, not `~\Pictures`) | RED-B |

**CHAR flips and `DELTAS.md` rows** (each in the commit named; a test whose name states the old behavior gets a new name, and the row names both ids).

| ID | Test id(s) | Old invariant | New invariant | DR or M-item | Sub-task | Commit |
|---|---|---|---|---|---|---|
| DL-7 | `test_util.py::test_u07_collapseuser_backslash_home_raises`, `test_util.py::test_u07_collapseuser_backslash_home` | Native home `C:\Users\charuser` raises `re.error` "incomplete escape \U at position 3" | `collapseuser("C:\\Users\\charuser\\.config\\variety") == "~\\.config\\variety"` | M5 (D-13-1/2) | 4.1a | `[4.1a] M5: …` |
| DL-8 | `test_options.py::test_o12_write_with_native_home_writes_nothing`, `test_options.py::test_o12_write_with_native_home_writes` | `Options.write` with a native home writes nothing and logs `Could not write configuration:` with `re.error` | The file is rewritten: lines `change_interval = 900`, `icon = Dark` and `download_folder = ~/.config/variety/Downloaded` present (the collapsed home); neither the native home nor its `/` form appears in the file; no ERROR record from `variety` (S6: the whole-file hash froze 86 lines M5 does not own) | M5 (D-13-1/2) | 4.1a | `[4.1a] M5: …` |
| DL-9 | `test_profile.py::test_pr04_backslash_path_treated_as_name`, `test_profile.py::test_pr04_backslash_path_is_path` | `set_profile_path("C:\\p\\q")` → `~/.config/variety-profiles/C:\p\q/` (a name) | → `C:\p\q/` (a path) | D-13-5 | 4.1a | `[4.1a] D-13-5: …` |

**Check:** commit 1 `py -m pytest tests\core\test_collapseuser_windows.py`; commit 2 adds `tests\core\test_profile_roots.py tests\core\test_headless.py` and `git grep -n _profile_arg -- variety` → no output; commit 3 adds `tests\platform\windows\test_known_folders.py`; each then CORE at its floor, CHAR with `char_deltas.py`, parity.
**Zero:** CU-01 [prefix_only], [home_itself]; PF-03; CHAR PR-01..PR-03, PR-05..PR-10, U-07[home_prefix], [non_home] unchanged (no keywords → upstream roots).
**Known-bad:** CU-01 red run; PF-03 planted import; PF-02 [no_keywords] against a scratch `profile.py` whose roots stick (control, ER-4); KF-02; a scratch `folders.py` with a mistyped Pictures GUID → KF-03 fails (control, ER-4).
**CHAR:** three bodies change (U-07[backslash], O-12, PR-04) with rows DL-7..DL-9; 266.
**REBIND:** none planned. `_subject.profile_state` saves and restores `__profile_path` only; CHAR calls `set_profile_path` without keywords, which resets the roots. If the red run shows a CHAR case reading a root left by another test, `profile_state` gains the two roots as a REBIND (adapter table row `profile_state`, rebinding 5.4 → 4.1a) with its hunk and Process Learning row.
**Parity:** after each of the three commits (Util.py; profile.py), all of CHAR, live copies 49 / 8 / 13. The DERIVED claim that the three live copies leave `profile.py` alone was wrong: `step1_3.diff`'s last hunk stopped applying after D-13-5; the retargeted copy `tests/mutations/phase2/step4_1a_step1_3.diff` fires 49 (ER-4 §1a S7, MEASURED; header "Mutation parity").
**Count:** **20** = commit 1 5 + commit 2 2 + commit 3 13 (S6). **Size:** ≈ 800 once-counted planned; red stage ≈ 605 (ER-4 §1a); no split point.
**Fixed later:** `N_4.1a` at S8 (review of 4.1a).

---

## TP-4.1b Wallpaper backend (mocked), precedence overrides, `capabilities`, `display_geometry`, member record (`[4.1b]`, one commit)

**Split ruling (S8).** No split: the red stage MEASURED 703 test lines, ≈ 1,150 once-counted, under 1,500 (ER-4 §1b). One commit `[4.1b] Wallpaper backend: SPI, style mapping, precedence overrides`; the b1 / b2 labels below name row groups only. If S9's MEASURED size passes 1,500 the seam below applies and S9 stops after `[4.1b1]`. **Pre-declared split point** (Manager §4 item 8): `[4.1b1]` SPI set/get, style mapping and `win_style_values.json`, precedence overrides, skeleton `resolve_hook` deleted, `file:` URI parse (D-14b-5) / `[4.1b2]` `capabilities`, `display_geometry`, member record, `live_variety.conf`, live profile helper. Trigger for a further split: the red-stage estimate over 1,500 on MEASURED test lines.

**Owner table** (W2-SE2 F-4 (a), amended by ER-4 §0 corrections 1-2 and the S1 rulings; 20 members + protected hooks):

| Owner | Members |
|---|---|
| 4.1a | `known_folders` |
| 4.1b | `set_wallpaper`, `get_wallpaper`, `set_lock_screen` (each `return super().<name>(...)`); `resolve_hook` (skeleton override deleted, base body runs); `_apply_wallpaper`, `_read_wallpaper`; `capabilities` (every field False); `display_geometry` (moved from 6.1: every set reaches it through `IDisplayModesPlugin.py:74`, ER-4 §0 correction 1, MEASURED) |
| 4.3 | `_apply_lock_screen`: never defined (hide path) |
| 5.1 | `acquire_instance`, `ipc_serve`, `ipc_send` |
| 5.2 | `get_autostart`, `set_autostart`, `open_path`, `open_url`, `edit_file`, `trash` |
| 5.3 | `run_hook` (and any `resolve_hook` override calls `super()`) |
| 6.1 | `tool_path`, `subprocess_kwargs`, `find_font_file`. `tool_path` keeps raising until 6.1, and 6.1 lands its body in the same commit as the D-14b-1 fail-closed fix to `imaging.py:43` (no bare `convert` fallback); while it raises, `apply_auto_rotate`'s `except` catches the error on `WindowsPlatform` and nothing spawns |

**Behavior (`variety/platform/windows/wallpaper.py`, `_win32.py`, `backend.py`).**
- `_apply_wallpaper(path, mode)`: `p = os.path.normpath(os.path.abspath(path))`. Mode `os`: no registry write. Other modes: open `HKEY_CURRENT_USER\Control Panel\Desktop` with `KEY_SET_VALUE`, write `WallpaperStyle` then `TileWallpaper` with `winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)` from the module's mapping table. Then `SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, p, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)`. A return of 0 raises `OSError` carrying `ctypes.get_last_error()` and naming `p`; style values already written stay (logged by the core's `do_set_wp`; DD-1 note).
- `_read_wallpaper()`: `SystemParametersInfoW(SPI_GETDESKWALLPAPER, 260, buf, 0)` with a `MAX_PATH` (260) wide buffer; returns the string, `None` when empty or when the call returns 0 (WARNING logged; never raises: the start path reads it).
- Constants (in `wallpaper.py`/`_win32.py`, cited there): `SPI_SETDESKWALLPAPER = 0x0014`, `SPI_GETDESKWALLPAPER = 0x0073` (Learn SystemParametersInfoW, FC §3.1 CONFIRMED); `SPIF_UPDATEINIFILE = 0x01`, `SPIF_SENDCHANGE = 0x02` (`WinUser.h`, FC-29; UNVERIFIED until FC-4 reads the header); `MAX_PATH = 260` (Learn, maximum path length).
- Mapping (survey §6 DECLARED; Learn Theme File Format CONFIRMED for 5 of 6, FC §3.1; type REG_SZ MEASURED, FC-2 and probe 3b): `zoom` 10/0 Fill, `scaled` 6/0 Fit, `stretched` 2/0 Stretch, `centered` 0/0 Center, `wallpaper` 0/1 Tile, `spanned` **22**/0 Span (**UNVERIFIED**, FC-1; Q-6 settles), `os` unchanged. `tests/fixtures/win_style_values.json` holds each entry as `{"style": "10", "tile": "0", "type": "REG_SZ", "name": "Fill", "source": "…"}`; `spanned` also `"status": "UNVERIFIED"` until Q-6.
- `variety/core/commands.py` `get_desktop_wallpaper`: after the quote strip, a value starting with `file:` → `urllib.request.url2pathname(file, require_scheme=True)` (Python 3.14; ER-4 §0 probe 3d MEASURED `file:///C:/wp/current.jpg` → `C:\wp\current.jpg`); the `file://` substring removal goes.
- `capabilities()` → `Capabilities(lock_screen=False, slideshow=False, fortune=False, trash=False)`.
- `display_geometry()` per Design Notes, Display geometry: on a thread switched to `DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2` (`SetThreadDpiAwarenessContext`, previous context restored in `finally`), `EnumDisplayMonitors` + `GetMonitorInfoW` → `primary` = the size of the monitor with `MONITORINFOF_PRIMARY`, `virtual` = the size of the union of monitor rectangles, `scale` = `GetDpiForMonitor(primary, MDT_EFFECTIVE_DPI) / 96`. Any API failure raises `OSError` (callers: `IDisplayModesPlugin.fn` inside `apply_display_mode`'s `try`, and `reload_config` only when `min_size_enabled`). Constants `DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4`, `MONITORINFOF_PRIMARY = 1`, `MDT_EFFECTIVE_DPI = 0`: cite Learn pages (`windef.h`, `WinUser.h`, `ShellScalingApi.h`); UNVERIFIED until FC-4.

**`[4.1b1]` rows.**

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| WM-01 | mapping per mode (`tests/platform/windows/test_wallpaper_mapping.py`) | `winreg.OpenKey`/`SetValueEx` and `_win32` SPI faked with a recorder; `_apply_wallpaper("C:/wp/a.jpg", mode)` records, in order, `SetValueEx(…, "WallpaperStyle", 0, REG_SZ, <json style>)`, `SetValueEx(…, "TileWallpaper", 0, REG_SZ, <json tile>)`, `SPI(0x0014, 0, "C:\\wp\\a.jpg", 0x03)`; one `CloseKey` recorded after the `TileWallpaper` write (S8: a leaked HKCU handle per change otherwise): [zoom] [scaled] [stretched] [centered] [wallpaper] [spanned] | 6 | node | DR-4; survey §6; FC-1, FC-2, FC-29 | RED-B |
| WM-02 | mode `os` | No registry call; one SPI set call | 1 | node | survey §6 | RED-B |
| WM-04 | SPI set failure | SPI fake returns 0 with last error 2 → `OSError` naming the path with `winerror` 2; the two style writes are recorded before it | 1 | node | Learn SPI ("returns TRUE unless there is an error") | RED-B |
| WM-06 | read | [path] buffer filled with `C:\x\a.jpg`, return 1 → `"C:\\x\\a.jpg"`; [empty] return 1, empty buffer → `None`; [fail] return 0 → `None`, one WARNING; each call records `SPI(0x0073, 260, <buffer>, 0)` | 3 | node | DR-5; FC §3.1 | RED-B |
| WM-08 | style table integrity | `win_style_values.json` keys == `MODES − {"os"}`; each entry has `style`, `tile`, `type == "REG_SZ"`, non-empty `source`; `spanned` carries `status` `UNVERIFIED` with source FC-1, or `MEASURED` with a `q6_span.txt` source after Q-6 | 1 | node | A.10.2; FC-1 | RED-B |
| BO-01 | precedence overrides (AST of `backend.py`) | `set_wallpaper`, `get_wallpaper`, `set_lock_screen` each have one statement `return super().<same name>(<same arguments>)`; `resolve_hook` not in `WindowsPlatform.__dict__` | 1 | node | Design Notes, Hook precedence; W2-SE2 F-4 | RED-B |
| BO-02 | the base rule reached through the overrides | `WindowsPlatform()` with `run_hook` and `_apply_wallpaper` patched on the instance: [hook_handled] `script=<tmp>\h.bat` (file exists), `run_hook` → `HookResult(3, "", False)` → no apply; [no_hook] `script=<tmp>\none` (absent) → `_apply_wallpaper` once, `run_hook` never | 2 | node | Hook precedence; gameplan 4.1 ("fake hook runner") | RED-B (skeleton raises) |
| UR-01 | core `file:` URI parse (`tests/core/test_wallpaper_uri.py`; FakePlatform `_read_wallpaper` value set) | [percent_encoded] `file:///C:/wp/a%20b.jpg` → `C:\wp\a b.jpg`; [unc] `file://server/share/a.jpg` → `\\server\share\a.jpg` (DERIVED from `nturl2path`; UNVERIFIED until the red run, then MEASURED in the row) | 2 | node | D-14b-5; probe 3d | RED-B |

**CHAR flip** (`[4.1b]`): `test_window_wallpaper.py::test_wp06_file_uri` expects `"C:\\wp\\current.jpg"` (probe 3d, MEASURED); docstring rewritten.

| ID | Test id(s) | Old invariant | New invariant | DR or M-item | Sub-task | Commit |
|---|---|---|---|---|---|---|
| DL-10 | `test_window_wallpaper.py::test_wp06_file_uri` | `file:///C:/wp/current.jpg` → `/C:/wp/current.jpg` (substring removed, unusable on Windows) | → `C:\wp\current.jpg` (`url2pathname`, `require_scheme=True`) | D-14b-5 (DR-5) | 4.1b | `[4.1b] Wallpaper backend: SPI, style mapping, precedence overrides` |

**`[4.1b2]` rows.**

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| CP-01 | capabilities (`tests/platform/test_capabilities.py`) | `WindowsPlatform().capabilities() == Capabilities(False, False, False, False)`; this is TP-4.3 row (a) | 1 | node | W2-SE F-5; gameplan 4.3 hide | RED-B |
| GE-01 | `display_geometry`, mocked (`tests/platform/windows/test_display.py`) | `_win32` fakes for the DPI context, `EnumDisplayMonitors` callback, `GetMonitorInfoW`, `GetDpiForMonitor`: [two_monitors] primary `(0,0,1920,1080)` 96 dpi, second `(1920,0,4800,1620)` → primary `(1920, 1080)`, virtual `(4800, 1620)`, scale 1.0, previous DPI context restored; [single_scaled] one monitor `(0,0,1920,1080)` at 144 dpi → `(1920, 1080)`, `(1920, 1080)`, 1.5 | 2 | node | Design Notes, Display geometry; FC-9 | RED-B |
| GE-02 | API failure | `EnumDisplayMonitors` returns 0 → `OSError`; the DPI context is still restored | 1 | node | Design Notes | RED-B |
| GE-03 | real call on this host (read-only) | `WindowsPlatform().display_geometry()` returns ints ≥ 1, `virtual` ≥ `primary` component-wise, `scale` ≥ 1.0; values logged and recorded in ER-4 (MEASURED; S2 3b read 1280 × 720 from a DPI-unaware process, so physical values may be larger) | 1 | node | probe 3b | RED-B |
| LC-01 | `live_variety.conf` and the live profile helper (`tests/core/test_live_profile.py`; helper `tests/live/_profile.py::make_live_profile(tmp_path, images)`) | The helper copies `tests/live/fixtures/live_variety.conf`, appends `[sources]` with one folder source at `images`, writes `.firstrun` and `.version` (= `varietyconfig.get_version()`). Loaded through `Options`: `wallpaper_display_mode` `os`; `wallpaper_auto_rotate` False; every filter disabled; clock off; `min_size_enabled` False; `change_lock_screen` False; quotes off; `change_on_start` False; `change_interval` 86400; exactly one enabled source, the folder (this is "downloads off": `Options` has no `download_enabled` key, `Options.read` ignores `headless.conf`'s line, and `Options.py:531-537` appends downloader sources disabled; `live_variety.conf` carries no `download_enabled` line; ER-4 §1b correction 3, S8). Option names as `Options.py` spells them (the Engineer cites each line) | 1 | node | W2-SE2 F-4 (c); FC-17; ER-4 §0 correction 2 | RED-B |
| MR-01 | member record (`tests/core/test_member_record.py`; HL-01 driver pattern) | Subprocess, FakePlatform, `VARIETY_PLATFORM=fake`, profile from `make_live_profile` with a `tmp_path` copy of `tests/fixtures/wp_a.jpg`; the driver installs `net_backstop` and `desktop_backstop`, wraps every public Platform member, and wraps `VarietyEngine.start` to schedule `next_wallpaper(manual=True)` after start, wait ≤ 15 s for FakePlatform `_apply_wallpaper`, then post `on_quit` (engine calls; no IPC). Exit 0 ≤ 30 s; record (wrapped names plus `FakePlatform.calls` names) ⊇ `{known_folders, get_wallpaper, resolve_hook, set_wallpaper, display_geometry, _apply_wallpaper}` (S2 3e variant B, DERIVED preview) and holds none of `tool_path`, `subprocess_kwargs`, `run_hook`, `set_lock_screen`; no `desktop backstop:` or `net backstop:` in stderr; the log holds `engine.platform is get_platform() True` (one cached instance, so the `Util` delegates `Util.py:488, :496, :685` reach the wrapped object and land in the record; S8). Record written to `tmp_path`; the evidence run (`-rP`) copies it to `cr_scratch\step4_logs\member_record_4_1b.txt` | 1 | subprocess | W2-SE2 F-4 (b); ER-4 §0 3e | RED-B |
| MR-02 | every recorded member has a Windows body | For each name in MR-01's record: `WindowsPlatform` resolves it to a function whose body is not a sole `_todo(...)` call (AST over `backend.py`; an inherited base body counts, as for `resolve_hook`) | 1 | node | W2-SE2 F-4 (b) | RED-B (`display_geometry`, `_apply_wallpaper`, … skeleton or absent) |

**Check:** `py -m pytest tests\platform\windows\test_wallpaper_mapping.py tests\core\test_wallpaper_uri.py tests\platform\test_capabilities.py tests\platform\windows\test_display.py tests\core\test_live_profile.py tests\core\test_member_record.py`; `py -m pylint -E variety/core variety/platform` 0 messages (LINT-1); CORE, CHAR, parity.
**Zero:** WM-02; BO-02 [no_hook]; CP-01; CHAR WP-06 [stdout], [quoted], [empty] unchanged.
**Known-bad:** controls recorded in ER-4 (not cases): mocked write with `REG_DWORD` → WM-01 fails on type (gameplan 4.1); the mapping table with `scaled` → 10 → WM-01[scaled] fails; `live_variety.conf` without `wallpaper_auto_rotate = False` → MR-01 records `tool_path` and fails, and MR-02 fails on the skeleton; a skeleton `display_geometry` restored in a scratch copy → MR-02 fails naming it.
**CHAR:** WP-06[file] body with DL-10; 266.
**REBIND:** none. **Parity:** at `[4.1b]` (`commands.py`): `step3_2b2.diff` no longer applies (hunk 2) → `tests/mutations/phase2/step4_1b_2b2.diff` regenerated by the protocol, fired set MEASURED (expected 13 with WP-06[file] still in it; any change logged with DL-10); `step4_1a_step1_3.diff` 49 and `step3_1b.diff` 8 unchanged.
**Count:** **25** = b1 rows 17 (WM-01 6, WM-02 1, WM-04 1, WM-06 3, WM-08 1, BO-01 1, BO-02 2, UR-01 2) + b2 rows 8 (CP-01 1, GE-01 2, GE-02 1, GE-03 1, LC-01 1, MR-01 1, MR-02 1). **Size:** ≈ 1,340 once-counted planned; red stage 703 test lines MEASURED, ≈ 1,150 once-counted (ER-4 §1b); no split (S8).
**PS-03 (Phase 1 row, S8).** From `[4.1b]` PS-03 calls only the members outside `WINDOWS_BODIES` and expects `NotImplementedError` from each; it asserts that `WindowsPlatform` defines or inherits a body for each name in `WINDOWS_BODIES` (the MR-02 rule) and calls none of them (a real `set_wallpaper("C:/w.jpg", "zoom")` would reach `winreg.SetValueEx` and the desktop guard; the bodies have their own rows). `[4.1b]` sets `WINDOWS_BODIES` to `known_folders`, `get_wallpaper`, `set_wallpaper`, `resolve_hook`, `set_lock_screen`, `display_geometry`, `capabilities`. No new case.
**Fixed later:** `N_4.1b` at S10 (review). The member record decides the owner table at S10; a member the record adds beyond the table gets a body in a `[4.1b] fix: …` commit or an SWE ruling.

---

## TP-4.1c Capture-and-restore wrapper, restore script, live read-back, [Q-6]

**Files.** `tests/live/__init__.py`; `tests/live/_desktop_state.py` (`preserved_desktop_state(items=("wallpaper", "style", "run"))`, `compare_readback`); `tests/live/conftest.py` (autouse fixture `desktop_state`); `scripts/win/restore_desktop_state.py`; `tests/harness/_fake_desktop.py` (in-memory registry with types, SPI fake); `tests/harness/test_desktop_state.py`; `tests/live/test_wallpaper_live.py`; `tests/fixtures/wp_a.jpg`, `wp_b.jpg` (small JPEGs made with Pillow, committed). The lock-screen items are not built (4.2 not run).

**Wrapper behavior.** Snapshot path `%LOCALAPPDATA%\variety-test\desktop_state.json` (tests redirect `LOCALAPPDATA` to `tmp_path`). On entry: if the snapshot file exists, raise `StaleSnapshot` naming it and `py scripts\win\restore_desktop_state.py` and touch nothing (a killed run left the only record of the original state). Capture: SPI_GETDESKWALLPAPER path; `WallpaperStyle`, `TileWallpaper` values with types; every `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` value whose name starts with `Variety`, with type. Write the snapshot, then run the body. In `finally`: restore style and tile with their captured types, delete `Variety*` Run values absent at capture and rewrite captured ones, then SPI set the captured path with `0x03`; re-read every item; any difference (value or type) fails with a message naming item, captured and found. **Snapshot deleted after a verified restore; kept when the verify fails** (S1 ruling; stop point 3). `restore_desktop_state.py [--snapshot PATH]`: restores from the file, verifies, deletes it on success; exit 0 restored, 1 verify failed (file kept), 2 no snapshot. Writes go through `winreg` and `_win32` by attribute (rule 11), so the mocked tests fake both.

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| DS-01 | zero | No-op body → verify passes; the snapshot existed during the body with all items; deleted after | 1 | node | Step Details wrapper | RED-B |
| DS-02 | known-bad 1 | Body changes style and raises mid-way → restore runs, verify passes, the exception propagates | 1 | node | Step Details | RED-B |
| DS-03 | known-bad 2 | Restore patched to skip `TileWallpaper`, body changes it → verify fails naming `TileWallpaper`; snapshot kept | 1 | node | Step Details | RED-B |
| DS-04 | known-bad 3 | Restore patched to write `WallpaperStyle` as `REG_DWORD` → verify fails on type; snapshot kept | 1 | node | FC-2 | RED-B |
| DS-05 | restore script | [restore] snapshot on disk, fake desktop changed → exit 0, state equal to the snapshot, file deleted; [no_snapshot] → exit 2 with `no snapshot:` message | 2 | subprocess-free (`main(argv)` on the fakes) | C-3 | RED-B |
| DS-06 | Run values | Captured `Variety` value modified and `Variety-test` added by the body → `Variety` restored with its type, `Variety-test` deleted, verify passes | 1 | node | Step Details | RED-B |
| DS-07 | stale snapshot | Snapshot file present at entry → `StaleSnapshot`; the fake records no read or write | 1 | node | S1 ruling | RED-B |
| RB-01 | read-back comparator | `compare_readback(expected, found)`: [equal_normcase] `C:\X\wp_a.jpg` vs `c:/x/WP_A.JPG` → equal; [mismatch_wp_b] `…\wp_a.jpg` vs `…\wp_b.jpg` → mismatch naming both paths | 2 | node | FC-26; gameplan 4.1 known-bad | RED-B |

**Live rows** (`tests/live/test_wallpaper_live.py`, `live_windows`, `--run-live`, inside `desktop_state`).

| ID | What is tested | Pass criterion | Cases |
|---|---|---|---|
| WL-01 | set and read back per mode | `WindowsPlatform().set_wallpaper(<abs wp_a.jpg>, mode, script=<tmp>\none)` → SPI read-back path equal under `compare_readback`; `WallpaperStyle`, `TileWallpaper` equal the JSON values with type `REG_SZ` (mode `os`: equal the captured values and types): [os] [zoom] [scaled] [stretched] [centered] [wallpaper] [spanned]. [spanned] verifies the registry write of 22, not Windows' meaning of it (FC-1, FC-24) | 7 |
| WL-02 | zero | Set the captured path with the mode whose JSON pair equals the captured pair (`scaled` for this host's 6/0, probe 3b), or `os` when none matches → read-back equals the captured state, no diff | 1 |

**[Q-6]** (Manager §6). S11 writes `cr_scratch\step4_logs\probes\q6_span_probe.py` (a probe, not a shipped test): enters `preserved_desktop_state` from the clone, records `WallpaperStyle` and `TileWallpaper` with types, writes `Q-6 WAITING` to the heartbeat, polls both once a second for ≤ 20 minutes, records the first changed pair with types to `cr_scratch\step4_logs\q6_span.txt`, then lets the wrapper restore and verify. Dry run in S11 (10 s, no change) → "no change", verify passes. S11b on Quinn's go: the MEASURED value replaces `spanned` in `win_style_values.json` and the production table (source `MEASURED Q-6 2026-12-xx, q6_span.txt`, `status` MEASURED), LIVE rerun, commit `[4.1c] Q-6: spanned WallpaperStyle MEASURED`. A MEASURED value other than 22 also changes WM-01[spanned] (same commit). Fallback: "Q-6 not run"; 22 stays UNVERIFIED (DD-1 row; AC-9 check).

**Check:** `py -m pytest tests\harness\test_desktop_state.py`; LIVE `py -m pytest -m "live_windows and not live_irreversible" --run-live tests\live\test_wallpaper_live.py` (only after `test_desktop_state.py` passes and `restore_desktop_state.py` exists; the orchestrator tells Quinn before S11 and S13 run LIVE); CORE, CHAR.
**Zero:** DS-01; WL-02; every live test ends with the wrapper's verify.
**Known-bad:** DS-02..DS-04, DS-07, RB-01 [mismatch_wp_b]; live control recorded in ER-4: WL-01[zoom] with the expected path swapped to `wp_b.jpg` in a scratch copy → mismatch reported, wrapper verify still passes.
**CHAR:** no change. **REBIND:** none. **Parity:** not required (no CHAR-covered production module).
**Count:** CORE **10**; live **8**. **Size:** ≈ 880 once-counted; no split point.
**Fixed later:** `N_4.1c`, `L_4.1c` at S12 (review); spanned row at Q-6.

---

## TP-4.2 Lock-screen spike: not run

Not run (Quinn, 2026-12-09; [Q-7] declined): lock screen not implemented on Windows by owner decision; set behavior UNVERIFIED; sources `cr_scratch/step0_fact_checker_review.md` §3.2, FC-B1, FC-11 recorded for DD-1. No Part A, no Part B, no `scripts/win/lockscreen_probe.py`, no spike file; the WinRT dev dependencies from [Q-4] stay dev-only and unused.

---

## TP-4.3 Lock screen hide path (commit `[4.3]`)

**Reason for the assertion target** (Manager §11 P-1). The frozen hook precedence runs a configured `set_lock_screen` hook alone when `capabilities().lock_screen` is False and returns False with no hook (`base.py:133-147`; `test_contract.py`); the engine calls `set_lock_screen` whenever `change_lock_screen` is on (`engine.py:1149-1150` → `commands.py:167-170`). "The engine never calls `set_lock_screen`" would fail at baseline or force an engine-side gate that silences user hooks. The rows assert the backend apply is never reached. `FakePlatform` defaults `lock_screen=True` (`fake.py:43`; CHAR and `test_contract.py` read it): the rows set it False.

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| (a) | capability False | CP-01 (`[4.1b]`) | — | — | — | — |
| HS-01 | no Windows lock-screen apply | AST over every module in `variety/platform/windows/`: no `def _apply_lock_screen`; `WindowsPlatform._apply_lock_screen is Platform._apply_lock_screen` (the base body raises); `set_lock_screen` is `return super()…` (BO-01) | 1 | node | P-1; gameplan 4.3 hide | **invariant** |
| HS-02 | engine path (`tests/platform/test_capabilities.py`) | Engine on FakePlatform through `do_set_wp` (the only `lock_screen=True` caller) with `change_lock_screen` on and no `set_lock_screen` hook, imaging steps as in the existing engine tests: [false] `set_capabilities(lock_screen=False)` → `set_lock_screen` called once and returns False, `_apply_wallpaper` recorded once, `_apply_lock_screen` never; [true] (the known-bad as a standing control) `lock_screen=True` → `_apply_lock_screen` recorded once | 2 | node | P-1; Hook precedence | **invariant** ([false]); [true] is its known-bad |

A configured `set_lock_screen` hook still runs with the capability False (Hook precedence; covered by `test_contract.py`, not re-tested). The Customize-tab control hide is 8.2's (SE F-3). The DD-1 finding note goes in ER-4 §3: "Lock screen not implemented on Windows by owner decision (Quinn, 2026-12-09); `capabilities().lock_screen` False; a user `set_lock_screen` hook still runs; sources FC §3.2, FC-B1, FC-11."

**Check:** `py -m pytest tests\platform\test_capabilities.py`; CORE, CHAR.
**Zero:** HS-02 [false]. **Known-bad:** HS-02 [true]; a scratch `def _apply_lock_screen` in `backend.py` → HS-01 fails (control, ER-4).
**CHAR:** no change. **REBIND:** none. **Parity:** not required.
**Count:** **3**. **Size:** ≈ 110.
**Fixed later:** `N_4.3` at S14.

---

## Step 4 gate

| # | Command | Pass |
|---|---|---|
| G4-1 | Rerun the `[4.0]`, 4.1a, 4.1b, 4.1c (mocked) and 4.3 checks; parity with the live copies (`step4_1a_step1_3.diff`, `step3_1b.diff`, `step4_1b_2b2.diff`) | all pass; sets identical to reference |
| G4-2 | CORE `--min-passed 683`; `--min-passed 684` | exit 0; exit 1 |
| G4-3 | CHAR `py -m pytest -m characterization`; `py scripts\checks\char_deltas.py characterization-dr2` | 266 passed; exit 0, rows DL-1..DL-10 |
| G4-4 | LIVE `py -m pytest -m "live_windows and not live_irreversible" --run-live` | 8 passed inside the wrapper; snapshot file absent after |
| G4-5 | `git -C variety status --porcelain --untracked-files=no` after G4-1..G4-4; `git -C variety log --oneline ce1fff1..HEAD` | only intended edits, empty at the gate; only `[4.k…]` subjects |
| G4-6 | host: `host_after.txt` diff against `host_before.txt` | 0 differences |

No gate passes `--run-network` or `--run-irreversible`. No lock-screen API call; no `ContentDeliveryManager` write.

---

## Open

| # | Item | Owner | Settled at |
|---|---|---|---|
| C-66 | `pylint -E` E0401 at `tests/core/fixtures/hl03_net_probe.py:8` | SWE | **Settled S1: leave** (TP-4.0) |
| P-5 | SPI guard mechanism | SWE | **Settled S1: option (a)**, in-process `ctypes.call_function` audit hook gated by `lifted`, on probe 3a MEASURED; registry and Popen by patch; `_win32.py` accessor as the mock seam (rules 9, 11) |
| CD-S | `_subject.py` in `char_deltas.py`; orphan rows | SWE | **Settled S1:** `_subject.py` excluded (REBIND governs; a `REBIND:` line printed); orphan row → exit 1 |
| DL-6 | owner of the pyexiv2 section-decode delta | SWE | **Settled S1:** standing delta for DD-1; no AC or e2e check depends on it |
| DG-OWN | `display_geometry` owner | SWE | **Settled S1 on ER-4 §0 correction 1 (MEASURED):** 4.1b (GE-01..GE-03); MR-02 confirms at S10. 6.1 keeps the imaging-side work (W2-SE2 F-2) and its live pipeline checks |
| AR-1 | `wallpaper_auto_rotate` on the live path | SWE | **Settled S1:** `live_variety.conf` pins it False; `tool_path`, `subprocess_kwargs` stay 6.1 (MR-01 asserts both absent) |
| CV-1 | bare `convert` fallback (`imaging.py:43`) | SWE | **Settled S1:** `convert` on the guard's blocked list at `[4.0]`; the production fail-closed (D-14b-1, CHAR INV-DEFECT) stays at 6.1 and lands with the `tool_path` body; until then `WindowsPlatform.tool_path` raises, so the fallback is unreachable on Windows |
| Q-6 | spanned `WallpaperStyle` | Quinn (S11b) | Inside 4.1c; fallback 22 UNVERIFIED |
| PO-1 | Popen guard misses an early-bound `from subprocess import Popen` outside `variety/platform/windows/` (patch layer); the backstop sees it in controls only | SWE | Accepted at S1: rule 11 covers the Windows backend; 5.3's runners call `subprocess` by attribute (TP-5.3 row) |
| SH-1 | `Popen(..., shell=True)` with a string starting `powershell`: the guard reads `args` before the shell rewrite and blocks it; the backstop sees `cmd.exe /c "…"` and misses it | SWE | Accepted at S4: a miss needs a weakened guard plus `shell=True`; no Step 4 code uses `shell=True` |
| MX-PF | Mixed separators in profile paths (`C:\p\q/`) | SWE | Accepted at S1 (upstream trailing-`/` rule kept so CHAR PR-01..PR-03 stay); DD-1 note; 5.4 revisits with the path placeholders |
| DX-1 | A `DELTAS.md` row's test ids authorize every later difference in the units they name: `char_deltas.py` compares against the tag, so a second edit to a rowed unit, or a first edit to a unit an "explains" row names, passes with no new row | SWE | **Ruled S6:** a row's test-id column names only units its own commit changes; DL-4's ids move into its Old invariant text and the column reads `none` (Manager §4 item 7 allows `none`). Each SWE review reads the commit's `tests/characterization` diff against the rows that commit adds |
| GS-1 | Desktop guard and backstop see `subprocess.Popen` only: `os.system`, `os.startfile`, `os.spawn*`, `os.exec*` and ctypes `ShellExecuteW` / `RegSetValueExW` pass both layers | SWE | **Accepted S6** for Step 4 (the 4.1 backend uses `winreg` and SPI through rule 11). 5.2 opens `os.startfile` (`open_path`, `open_url`): TP-5.2 adds the `os.startfile` audit event to both layers before its first body |
| BW-2 | BW-01 matches `ctypes.<loader>` by the name `ctypes`; `import ctypes as c; c.WinDLL(...)` passes | SWE | **Accepted S6:** reviews read every new module under `variety/platform/windows/`; widen the checker if an alias appears |
