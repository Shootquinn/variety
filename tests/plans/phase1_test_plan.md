# Phase 1 test plan: core split, seams, platform package (Steps 2-3)

Promoted from `cr_scratch/step2_software_engineer_phase1_plan_draft.md` at Step 2 open (2026-12-03) with the Manager's amendments (`cr_scratch/step2_manager_open.md` §3-§5, §7), orchestrator ruling R-8 (2.2 split) and the S2 probe results (`cr_scratch/step2_engineer_report.md` §0, "ER-2 §0"). TP-2.1..TP-2.4 are the Step 2 contract. TP-3.1..TP-3.3 are **DRAFT** until Step 3 open confirms them. Source tags are against the tagged tree (`characterization-baseline` = bae583f; branch base `master` 58038d7, same tree) and upstream `07dab4c`.

## Header

**Thesis.** Phase 1 proves four things: the toolkit-free logic leaves `VarietyWindow` behind four seams frozen before any extraction (Scheduler, UIPort, EngineFacade in 2.1; Platform in 2.3); every scheduling site that survives the port runs through the Scheduler (2.2b); `Util` works without gi on Pillow, pyexiv2, `fontspec` and `Platform.display_geometry()` (2.4); and after engine, imaging and command extraction (3.1, 3.2) the characterization suite passes with unchanged bodies through `_subject.py` alone, the stub is deleted, and the core imports in a clean venv with no gi, dbus, cairo, Qt or Windows bindings (3.3; AC-1, AC-2).

**Scope.** Sub-tasks 2.1, 2.2a, 2.2b, 2.3, 2.4 (2.4a/2.4b if split) and 3.1-3.3. Out of scope: any Windows backend method body (Phase 2; `variety/platform/windows/` raises `NotImplementedError`); Qt; `DELTAS.md` and every INV-DEFECT flip (never before the Step 3 gate); `--run-network`, `--run-live`, `--run-irreversible`.

**Paths.** Relative to the clone `variety/` unless they start with `cr_scratch/`. `py` = `.venv\Scripts\python.exe`. Commands run from `variety\` in PowerShell.

**Markers.** As Phase 0 (`pytest.ini`, `--strict-markers`). One change: `gi_real` leaves `pytest.ini`, `tests/_harness/class_map.py` `CLASSES` and the plugin at 2.4 (2.4b if split); 7 markers remain (`network`, `live_windows`, `live_irreversible`, `qt`, `characterization`, `posix_path`, `legacy_gtk`). No new marker. `posix_path` stays strict xfail until 5.4.

**Labels.** As Phase 0: **RED-B**, **INV**, **INV-DEFECT**; Source VERIFIED / MEASURED / DERIVED / UNVERIFIED. Added: **REBIND**, a row in a sub-task's adapter table. A REBIND passes when CHAR is green (266 passed) with the CHAR `git diff` clean outside `_subject.py`, **and** the retargeted mutation hunks named in the row make their named characterization tests fail at the new code. CHAR green alone does not pass a REBIND: an adapter that no longer reaches the moved code also stays green.

**Harness rules.** Phase 0 rules 1-4 (TP-1.2 header) stand. Added:
5. Thread-rule violations raise `ThreadRuleViolation(HarnessViolation)`, logged with kind `thread`; the phase wrappers fail a test whose log holds one, even when upstream code swallowed it.
6. Every metadata test works on a `tmp_path` copy of `tests/test.jpg` without its sidecar unless the row says otherwise. `tests/test.jpg.metadata.json` exists and upstream `read_metadata` falls back to it on any exception, so a read of `tests/test.jpg` passes with a broken backend. The sidecar lacks `extraData` and the doubled headline that the embedded XMP holds (MEASURED 2026-12-02, pyexiv2 2.16.1 `ImageData`).
7. No Phase 1 test writes a tracked file. Upstream `test_metadata` and `test_read_write_rating` write `tests/test.jpg` and `tests/test.svg.metadata.json`; their 2.4 rewrites use `tmp_path` copies. Gate G-6 checks `git status`.
8. From 2.2b, `tests/conftest.py` installs at session start, as the current scheduler, a guard scheduler whose every method logs a violation of kind `scheduler` and raises `SchedulerMissing(HarnessViolation)`. A test that needs a scheduler sets one (core fixture `scheduler`, adapter `sync_timers`/`dispatch`) through monkeypatch, which restores the guard. Reason: before 2.2b a test reaching any of the 13 VarietyWindow scheduling sites failed on `GiStubCalled`; after routing, an unset scheduler would raise a plain `NoScheduler` that upstream's `except Exception` swallows. The guard keeps that signal.

**Mutation protocol (Phase 1).** Diffs live in `tests/mutations/phase1/` (CHAR's diff excludes only `_subject.py`, so they cannot sit under `tests/characterization/`). For each mutation `<id>`:
1. `git -C variety diff HEAD > <root>\cr_scratch\step2_logs\pre_<id>.patch` (the tree may be dirty mid-sub-task).
2. `git -C variety apply --check <diff>`, then `git -C variety apply <diff>`.
3. Run the named selection; record the failing set to `cr_scratch\step2_logs\<id>_set.txt`.
4. `git -C variety apply -R <diff>`.
5. `git -C variety diff HEAD > post_<id>.patch`; the two snapshots must be byte-identical (`fc.exe /b` exit 0). Never commit with a mutation applied.

**Mutation parity** (Manager §5 item 4). At the end of each sub-task that edits production code (2.2b, 2.4/2.4a/2.4b; 2.2a edits only the adapter, so its parity run is the REBIND evidence), apply each Phase 0 diff to HEAD by the protocol. **Selection: all of CHAR** (`py -m pytest -m characterization`), the gate's own selection, for every diff (S8). A diff that applies fires its reference set exactly: `step1_3.diff` **49** (`cr_scratch/step2_logs/S7_22a_mut_3full_tagadapter_set.txt`: tagged adapter on unchanged production code, MEASURED S7; the Phase 0 set of 19, `cr_scratch/step1_logs/S8m_mut_3_set.txt`, measured over 1.3's 7 files only, is a subset; the other 30 are 29 in `test_window_commands.py` and 1 in `test_window_imaging.py`), `step1_4a.diff` 8 (`S8m_mut_4a_set.txt`), `step1_4b.diff` 13 (`S8m_mut_4b_set.txt`; both identical under either selection, MEASURED S7); compare with `diff`, exit 0. A diff with a hunk that no longer applies (`apply --check` names it) is copied whole to `tests/mutations/phase1/step2_<k>_<orig>.diff` with that hunk regenerated at the moved code; the copy fires the same set. From then on parity uses the copy. Results go in ER-2 next to the sub-task's check.

**CORE floor (Phase 1).**

`FLOOR_P1 = FLOOR_P0 + N_2.1 + N_2.2a + N_2.2b + N_2.3 + N_2.4 + U_2.4 − H_2.4 + N_3.1 + N_3.2 + N_3.3 + U_3.3 − H_3.3 (+ N_fix)`

| Term | Meaning | Value | Fixed at |
|---|---|---|---|
| `FLOOR_P0` | 61 + 4 + 5 + 124 + 70 + 72 | **336** (MEASURED, Step 1 gate; S2 re-measured: 336 passed, 337 exits 1) | fixed |
| `N_2.1` | new cases at `[2.1]` | **32, final** (S6: MEASURED, CORE 368 at `[2.1]` f82ccb1) | 2.1 review |
| `N_2.2a` | new cases at `[2.2a]` | **7, final** (S8: MEASURED, CORE 375 at `[2.2a]` cb998da) | 2.2a review |
| `N_2.2b` | new cases at `[2.2b]` | **21, final** (S10: MEASURED, CORE 396 at `[2.2b]` a9150ef) | 2.2b review |
| `N_2.3` | new cases at `[2.3]` | **52, final** (S12: MEASURED, CORE 448 at `[2.3]` a13f77f) | 2.3 review |
| `N_2.4` | new cases at `[2.4a]` + `[2.4b]` (split, S10) | 51 = 2.4a 18 (S12: MD-11 +1; S16: MD-12 +2 in `[2.4a] fix`) + 2.4b 33 | 2.4a / 2.4b reviews |
| `U_2.4` | upstream `gi_real` tests reclassed `offline` and passing | 7 = 2.4a 2 + 2.4b 5 (MEASURED: 7 `gi_real` rows in `tests/upstream_classes.csv`) | 2.4a / 2.4b reviews |
| `H_2.4` | harness cases removed: H-11 `other_failure_fails` (needs `raises=` on a strict xfail class; `posix_path` has none); lands in 2.4b | 1 | 2.4b suite review |
| `N_3.1`, `N_3.2`, `N_3.3` | DRAFT | 26, 26, 22 (S14: 3.1 +8 = E-15 ×3, E-16 ×2, E-17, E-18 ×3; 3.2 +1 = CM-08) | Step 3 |
| `U_3.3` | `tests/test_lint.py` leaves `legacy_gtk` | 1 | 3.3 review |
| `H_3.3` | `tests/harness/test_stub.py` deleted: H-01 3 + H-02 1 + H-03 1 + H-04 2 (MEASURED from the tagged file's parametrize lists; EF `f495f65` moved H-02/H-03/H-04 onto `tests/harness/fixtures/gi_consumer.py`, also deleted at 3.3) | 7 | 3.3 suite review |
| `N_fix` | review-fix additions | **9** (S14: `[2.3] fix`, W2-SE F-2: PC-10 +1, PC-12 +1, PC-20 4, PC-21 3) | `[2.3] fix` review |

Step 2 new cases 172 (32 + 7 + 21 + 52 + 51 + `N_fix` 9). **Step 2 floor = 336 + 172 + 7 − 1 = 514** (DERIVED). Planned **`FLOOR_P1` = 514 + 74 + 1 − 7 = 582** (DERIVED; Step 3 74 = 26 + 26 + 22). Floors in force: after `[2.1]` **368** (MEASURED); `[2.2a]` **375** (MEASURED); `[2.2b]` **396** (MEASURED); `[2.3]` **448** (MEASURED); 2.4 splits (S10, S12) and the S14, S16 fixes, in commit order: `[2.4a]` 448 + 16 + 2 = **466** (MEASURED); `[2.3] fix` 466 + 9 = **475** (MEASURED); `[2.4a] fix` 475 + 2 = **477**; `[2.4b]` 477 + 33 + 5 − 1 = **514**. Each floor run also runs `<floor>+1` and expects exit 1. CHAR reports 266 passed, 0 failed/skipped/xfailed, at every Step 2 run.

Changes from the Manager's planned 142 / 484 / 543 (now 172 / 514 / 582; S14: +9 `[2.3] fix` for W2-SE F-2, Step 3 DRAFT 65 → 74 for W2-SE F-1, F-3, F-4, N-4; S16: +2 `[2.4a] fix`, MD-12): +7 (2.2a layout checks, R-8; S6 added AD-04[suffix]), +5 (2.2b: IL-03 subprocess case, char O-12; SH-02 `on_owner` case; SH-04 guard scheduler, rule 8; S8: RT-02 `GLib.idle_add(`, `GLib.timeout_add_seconds(`), +2 (2.3: PC-06 `original=None`; S10: PS-09 per-test FakePlatform reset), +5 (2.4: MD-10 ×2 for UNV-4; HX-01 ×2 for SE N-2, which the draft omitted; S12: MD-11 comment-target read order, CR-1).

**Characterization adapter: rebinding table.** Supersedes the Phase 0 "Rebinds in" column (TP-1.3, TP-1.4) and the `_subject.py` docstrings. Function names and current targets are from the tagged `tests/characterization/_subject.py` (995 lines).

| Adapter function (tagged line) | Patches at the tag | Rebinds | New binding | CHAR tests that reach it |
|---|---|---|---|---|
| all sections (`# === 1.3 ===` :530, `1.4a` :699, `1.4b` :786) | — | **2.2a** | markers out; file reorganized by seam (common, Scheduler, Platform, engine, commands/imaging); no binding change | all 266 |
| `sync_timers` (:389) | VW module `threading.Timer`; VW module `GObject.timeout_add` | **2.2b** | `Timer` patch unchanged; `GObject` patch replaced by `_patch(variety.core.scheduler, "_current", _SyncScheduler(log, run))`: `call_later(ms, f, *a)` logs `Scheduled("timeout_add", ms, f, a)`, `call_soon(f, *a)` logs `Scheduled("call_soon", 0, f, a)`, each runs at once when `run` | `test_w07_set_wallpaper[*]` (6), `test_w08_change_wallpaper[*]`; every `dispatch` caller |
| `dispatch` (:967) | `Options.set_options`; wrapper on VW `GObject.timeout_add` | **2.2b**; 3.2 | wrapper on `_SyncScheduler.call_later` appending `Call("timeout_add", (ms,), {})` before the callback runs; 3.2 → `commands.dispatch`/`query` | C-01..C-07, all of `test_window_commands.py` |
| `patch_display_size` (:462) | `Util.get_primary_display_size`, `get_multimonitor_display_size` | **2.4b** | `get_platform().set_geometry(DisplayGeometry(primary=(w, h), virtual=total, scale=1.0))`; the `Util` delegates run. Scale 1.0 makes `hidpi_scaled` True and False both return (w, h), as the tagged patch does MEASURED (S11 CR-2): primary 21 = `test_u02_get_scaled_size[taller,wider]`; `test_d01_mode_fn[*]` (11); `test_d02_smart_far_ratio_blur`, `_spanned`, `_tiny_image_tiles`; `test_i01_argv`, `test_i01_unquoted_filepath`, `test_i02_clock_argv`, `test_i07_all_runs_filter`, `test_i09_apply_clock`. Multimonitor 4 = `test_d01_mode_fn[smart]` + those 3 `d02` |
| `patch_pixbuf_formats` (:553) | `variety.Util._PIXBUF_SUPPORTED_FORMATS` | **2.4b** | `variety.Util._IMAGE_FORMATS` (Pillow-derived set; the old name is deleted) | `test_u03_is_image_*` (4) |
| `patch_pictures_folder` (:143) | `Util.get_xdg_pictures_folder` | **2.4b** (DELTAS U-2) | `get_platform().set_folder("pictures", path)`; `None` → a callable `lambda: expanduser("~/Pictures")` evaluated at call time (FakePlatform resolves callable entries in `known_folders()`); the `Util` delegate runs | `test_i08_copyto_default`; every caller of `make_options`/`make_engine_subject` (default form) |
| `patch_image_size` (:476), `patch_metadata` (:433), `patch_rating` (:709) | `Util.get_size`, `read_metadata`, `get_rating` | none in Phase 1 | names kept as delegates (MD-08) | see TP-2.4 "CHAR in front of 2.4" |
| `patch_fonts` (:904) | `Util.gtk_to_fcmatch_font`; `VarietyWindow.resolve_font_path` | gtk half: **none**; file half: 3.2 | gtk half stays on `Util.gtk_to_fcmatch_font` (name kept). The fixture maps `"Serif 70"` → `("Serif:", "70")`, which is not upstream's output (`("Serif:70", "70")`, DERIVED from `Util.py:775-780`); letting the real function run would change I-02/I-03/I-09 expectations. File half → `Platform.find_font_file` at 3.2 | `test_i02_clock_*`, `test_i03_replace_clock_filter_fonts`, `test_i09_apply_clock` |
| `ui` (:346) | `UI_TARGETS` on the subject | 3.1 | recording ThreadCheckingUIPort | 1.4a/1.4b subject tests |
| `make_engine_subject` (:215), `make_options` (:160), `make_quotes_engine` (:656), `record_engine` (:770), `seed_engine_random` (:758), `patch_time` (:512), `REFRESH_LEVEL` (:799) | VW `__new__`, VW module objects | 3.1 | `VarietyEngine` and its module | 1.4a/1.4b; Q-* |
| `patch_subprocess` (:802), `patch_magick` (:880), `patch_colors` (:729), `display_modes` (:580), `set_display_modes` (:926) | VW module objects | 3.2 | imaging/commands modules, FakePlatform `tool_path`, magick runner recorder | 1.4b; D-03 |
| `patch_executable` (:859) | VW module `os.access` | **3.2** (Phase 0 said 4.1) | FakePlatform `resolve_hook(name, script=<Options path>)` (S14: the engine passes the `*_script` option) | WP-01..WP-06 |
| `profile_state` (:559) | `variety.profile.__profile_path` | 5.4 | — | PR-* |
| `set_home`, `isolate_option_registries`, `seed_random`, `FakeQuoteSource`, `Recorder`, `begin_test`, `undo_patches` | env / class registries | none planned | — | — |

---

## TP-2.1 Seams frozen: Scheduler, UIPort, EngineFacade, threading rule

**Files.** `variety/core/__init__.py` (no imports); `variety/core/scheduler.py` (`Scheduler` protocol: `call_soon(fn, *args) -> Handle`, `call_later(delay_ms, fn, *args) -> Handle`, `cancel(handle) -> bool`, `owner_thread() -> int`; `ManualScheduler` with `advance(ms)`, `run_pending()`, `pending()`, owner = constructing thread; `ThreadScheduler` with `start()`, `stop(timeout)`, owner = its loop thread; `SchedulerStopped`); `variety/core/ui_port.py`; `variety/core/facade.py`; `tests/_harness/threadcheck.py` (`ThreadCheckingUIPort(scheduler)`, `thread_checked(obj, scheduler)`; a harness module because `_subject.py` `ui` rebinds to it at 3.1 and TR-02's inner run imports it; a conftest is not a library); `tests/_harness/violations.py` gains `ThreadRuleViolation(HarnessViolation)` and kind `thread`; `tests/core/conftest.py` (fixtures only: `scheduler` = ManualScheduler, owner = the test thread; `ui` = `ThreadCheckingUIPort(scheduler)`; `thread_checked` = factory `obj -> proxy` bound to `scheduler`); `scripts/checks/allocation_complete.py`; `scripts/checks/facade_surface.py` (AL-08 scanner); `tests/core/method_allocation.csv` (canonical; no `cr_scratch` copy; generated data, outside the 1,500-line rule per R-9). Delays are milliseconds, upstream `GObject.timeout_add`'s unit.

**CSV schema (S4).** Columns `kind, method, survey_class, destination, subtask, note`. `kind = method`: one row per VarietyWindow method at 07dab4c, one per half of a mixed method. `kind = facade`: one row per AL-08 union name (62) plus one per engine attribute read by a method that moves to Qt (3: `current`, `used`, `real_download_folder`); destination `EngineFacade.<name>` or an exclusion (any other valid destination) with its reason in `note`. `subtask` on a facade row = the sub-task that replaces the reader.

**Fixture API (S4).** `ui.calls`: list of `(name, args, kwargs)` in call order, recorded only for owner-thread calls; return values from `ui.returns[name]` (default `None`). A call off the owner thread calls `violations.raise_violation("thread", ThreadRuleViolation, detail)` before recording or forwarding. `thread_checked` proxies: a callable attribute is wrapped and checked at call time; a non-callable public attribute is checked at access time. Scheduler: one queue ordered by `(due, seq)` (`call_soon` = due now); `ManualScheduler.advance(ms)` moves the clock and runs what falls due; `run_pending()` runs what is due at the current clock; `pending()` returns a sized collection; a raising callback is logged at ERROR with `exc_info` on the `variety.core.scheduler` logger and the loop continues. `ThreadScheduler` compares due times on `time.monotonic()` after every wake (a `Condition.wait` timeout may return early).

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| SC-01 | `call_soon` runs `fn(*args)` once on the owner thread | called once with args; `get_ident() == owner_thread()` inside; parametrized [manual, thread] | 2 | node | gameplan 2.1 (4) | RED-B: `variety.core.scheduler` missing |
| SC-02 | FIFO among `call_soon` | run order = submission order | 2 | node | 2.1 zero | RED-B |
| SC-03 | `call_later` orders by due time; equal due times keep submission order | order list equals expected | 2 | node | 2.1 zero | RED-B |
| SC-04 | `cancel` | before run → never runs, returns True; after run → False, no error | 2 | node | 2.1 zero | RED-B |
| SC-05 | foreign-thread submission | `call_soon` from a `threading.Thread` runs on the owner thread | 2 | node | threading rule | RED-B |
| SC-06 | a raising callback | logged; later callbacks still run | 2 | node + caplog | DERIVED (GLib drops a raising idle callback and continues) | RED-B |
| SC-07 | unit is ms | Manual: `call_later(3000)` not run at `advance(2999)`, run after `advance(1)`. Thread: `call_later(30)` runs ≥ 30 ms after submission (monotonic) | 2 | node | VERIFIED: upstream delays 1000/2000/5000/3000/1 (`VarietyWindow.py:183, :914, :2496, :2556` at 07dab4c) | RED-B |
| SC-08 | ManualScheduler is inert | nothing runs without `advance`/`run_pending` | 1 | node | — | RED-B |
| SC-09 | ThreadScheduler shutdown | `stop(2.0)` joins the loop thread; `call_soon` after stop raises `SchedulerStopped` | 1 | node; `threading.enumerate()` before/after | — | RED-B |
| TR-01 | zero: UIPort call on the owner thread | no violation logged | 1 | node | SE F-7 | RED-B: conftest fixture missing |
| TR-02 | known-bad: `ui.notify` from a `threading.Thread` whose body swallows everything (bare `except:`, as upstream `QuoteWriter.py:75`, `Util.py:131` at 07dab4c) | pytester inner test reported FAILED by the phase wrapper: output holds `swallowed by the code under test` and `thread: `. A worker catching only `Exception` does not swallow a `BaseException` and would prove the thread-exception warning, not rule 5 | 1 | inner outcome | SE F-7; rule 5 | RED-B |
| TR-03 | worker → `scheduler.call_soon(ui.notify, …)` | runs on owner, no violation | 1 | node | threading rule | RED-B |
| TR-04 | `ThreadCheckingUIPort` covers the protocol | member set ⊇ `UIPort` members; each member called from a foreign thread logs a violation (loop) | 1 | node | — | RED-B |
| TR-05 | EngineFacade callbacks | `thread_checked(facade_fake)` logs a violation on a foreign-thread call, none on the owner thread | 1 | node | Design Notes, threading rule | RED-B |
| AL-01 | zero: allocation CSV complete | `allocation_complete.py tests\core\method_allocation.csv` exit 0, "0 missing"; method list from the AST of `git show 07dab4c:variety/VarietyWindow.py` (136 unique names) | 1 | stdout, exit code | MEASURED 2026-12-02: 136 | RED-B: script missing |
| AL-02 | known-bad: one row dropped (copy in `tmp_path`) | that method named; exit ≠ 0 | 1 | stdout | gameplan 2.1 known-bad | RED-B |
| AL-03 | stale row (method absent at 07dab4c) | reported | 1 | stdout | — | RED-B |
| AL-04 | invalid `destination` or `moving sub-task` | reported. Destinations: `core/engine`, `core/imaging`, `core/commands`, `Platform.<m>`, `UIPort.<m>`, `EngineFacade.<m>`, `qt/<module>`, `deleted: <reason>`. Sub-tasks: a gameplan sub-task id, halves allowed | 1 | stdout | gameplan 2.1 (1) | RED-B |
| AL-05 | UIPort rows ↔ protocol | set of `<m>` in `UIPort.<m>` rows == members of `UIPort` | 1 | node | gameplan 2.1 (2) | RED-B |
| AL-06 | EngineFacade rows ↔ protocol | same for `EngineFacade` | 1 | node | gameplan 2.1 (3) | RED-B |
| AL-07 | named rows | `register_clipboard`, `quote_copy_to_clipboard` → 6.3; `move_or_copy_file` has a `UIPort.alert` row (`:2068`); `edit_prefs_file` has a `UIPort.confirm` or `UIPort.alert` row (`:2446`); each method in SE B-2's homeless list has a non-empty destination | 1 | node | SE B-2, F-9 | RED-B |
| AL-08 | zero: the facade covers the measured outside surface | each of the **62** names maps to an `EngineFacade` member or a CSV exclusion row with a reason. Scanner (`facade_surface.py`) over `git show 07dab4c:<file>`, five access paths: (1) `\bparent\.([A-Za-z_]\w*)` in `QuotesEngine.py` (5), `PreferencesVarietyDialog.py` (16), `ThumbsManager.py` (13), `ThumbsWindow.py` (0), parent union 30; (2) `\bwindow\.([A-Za-z_]\w*)` in `indicator.py` (`create_menu(window)`) **33**; (3) `(?:\bself\.variety\|\bget_variety\(\)\|\bjumble\.parent)\.([A-Za-z_]\w*)` in `variety/plugins/**` (5: `banned`, `config_folder`, `options`, `server_options`, `size_ok`); (4) `\bmain_window\.([A-Za-z_]\w*)` in `ThumbsManager.py` (static `create_rating_menu(file, main_window)`, called at `ThumbsManager.py:170` and `VarietyWindow.py:791`) **2**: `on_rating_changed`, `show_notification`; (5) `\b(?:variety_window\|window\|VARIETY_WINDOW)\.([A-Za-z_]\w*)` in `variety/__init__.py` (dbus service :99, bootstrap :128, :260, :262) **3**: `on_quit`, `process_command`, `start`. Union **62** = 59 + `on_rating_changed`, `process_command`, `start`. Report lines: one per source (`ThumbsManager.py main_window: 2`, `__init__.py: 3`), `parent union: 30`, `union: 62`. `smart` (`PreferencesVarietyDialog.py:97`) has no VarietyWindow attribute at 07dab4c (0 `self.smart`): exclusion "dead reference" | 1 | scanner output | MEASURED 2026-12-03 (S1 for paths 1-3: 59; S3 found paths 4-5, S4 re-measured: 62). Every place VarietyWindow passes `self` at 07dab4c (`:128`, `:159`, `:215`, `:382`, `:505`, `:791`, `:2574`) and every holder of the instance in `__init__.py` is now a scanned path | RED-B |
| AL-09 | known-bad: one union name removed from both facade and exclusions | reported by name. The victim is drawn from the scanner's union (not the first CSV facade row: the 3 Qt-read rows are outside the union and would not be reported) | 1 | scanner output | — | RED-B |
| IG-01 | static import guard, first half (extended in 3.3) | AST over `variety/core/**`, function bodies included: no `gi`, `dbus`, `cairo`, `PySide6`, `shiboken6`; ≥ 1 module scanned | 1 | node | gameplan 2.1 (7); SE N-5 | RED-B: 0 modules scanned |
| IG-02 | known-bad: planted `variety/core/_bad_guard.py` with `def f(): import PySide6` (created and deleted by the test, `try/finally`) | IG-01's checker reports it | 1 | node | gameplan 3.1 known-bad | RED-B |

**Check:** `py -m pytest tests\core\test_scheduler.py tests\core\test_thread_rule.py tests\checks\test_allocation_complete.py tests\core\test_import_guard.py`; `py scripts\checks\allocation_complete.py tests\core\method_allocation.csv`; CORE `--min-passed 368` (369 exits 1); CHAR.
**Zero:** complete CSV → 0 missing; AL-08 → 0 unmapped; TR-01; both schedulers pass SC-01..SC-07.
**Known-bad:** AL-02, AL-09, TR-02, IG-02.
**CHAR:** no adapter edit; 266 passed, diff clean (INV here).
**REBIND:** none. Phase 0 hunks retargeted: none (no production edit).
**Count:** 32 (gameplan ~14): SC rows on both schedulers (the parity is the zero control); AL-03..AL-09 (CSV, protocols and the measured outside surface must agree or the seams drift by 3.1); IG-01/02 moved forward from 3.3.
**Fixed later:** `N_2.1` (2.1 review; 32 confirmed at S4). `allocation_complete.py` checks `Platform.<m>` against a 20-name literal from TP-2.3 until `[2.3]`; at `[2.3]` it reads the abstract members of `variety/platform/base.py` by AST and the literal is deleted (TP-2.3 done criterion); before that, a TP-2.3 member change edits the literal in the same commit.

**Frozen at S4 (AL-05/06 enforce; from the `[2.1]` commit an addition needs an SWE ruling in Process Learning).**
- `UIPort`, 14: `notify`, `refresh_tray`, `alert`, `thumbs_mark_active`, `thumbs_add`, `thumbs_remove`, `thumbs_repaint`, `options_changed`, `server_status_changed`, `add_sources` (`(source_type, locations) -> int` newly added; the UI runs its own apply, upstream `delayed_apply` :2685), `show_welcome`, `ask_privacy`, `show_preferences`, `quit`. No `confirm` (`:2446` is INFO + OK).
- `EngineFacade`, 50 = 47 of the 62 union names + 3 Qt-side reads. Attributes (10): `banned`, `config_folder`, `current`, `jumble`, `options`, `quote`, `real_download_folder`, `running`, `server_options`, `used`. Methods (40): `copy_to_favorites`, `create_autostart_entry`, `delete_files_of_source`, `determine_favorites_operation`, `disable_quotes`, `get_actual_copyto_folder`, `get_display_modes`, `get_folder_of_source`, `get_source`, `google_image_search`, `google_quote_author`, `google_quote_text`, `move_to_favorites`, `move_to_history_position`, `move_to_trash`, `next_image_same_quote`, `next_quote`, `next_wallpaper`, `on_pause_resume`, `on_quit`, `on_quotes_pause_resume`, `on_rating_changed`, `on_show_author`, `on_show_origin`, `on_start_slideshow`, `open_file`, `open_folder`, `prev_quote`, `prev_wallpaper`, `quote_save_to_favorites`, `quote_view_favorites`, `refresh_texts`, `reload_config`, `set_wallpaper`, `show_notification`, `size_ok`, `toggle_no_effects`, `trigger_download`, `update_indicator`, `view_quote`.
- Exclusions, 15: UI-side `focus_in_preferences`, `on_indicator_scroll`, `on_mnu_about_activate`, `on_mnu_donate_activate`, `on_mnu_preferences_activate`, `preferences_dialog`, `quote_copy_to_clipboard`, `show_hide_downloads`, `show_hide_history`, `show_hide_wallpaper_selector`, `thumbs_manager`, `update_favorites_menuitems`; owner-only `process_command` (`core/commands`; the shell's IPC server calls `commands.query`/`dispatch`), `start` (`core/engine`; the owner calls `VarietyEngine.start`: `qt/app` 6.3, `core/headless` 3.3); `smart` (`deleted: dead reference`).

**Signatures frozen at S6** (`inspect.signature` of the protocol members; the `[2.1] fix` commit applies the amendments; from then a signature change needs an SWE ruling in Process Learning, as a member addition does). `EngineFacade` methods take VarietyWindow's parameters at 07dab4c with GTK's `widget` dropped, as in `facade.py` at `[2.1]`, except:
- `widget` carries meaning in three methods (`self.auto_changed = widget is None`, :1640, :1650; `move_to_trash` passes it on, :2094). `auto_changed` selects the hook `auto` argument (`"manual"` vs `"auto"`/`"refresh"`, :2786-2790; G-6), the "No more wallpapers" notification (:1747) and the 2 s tray Trash/Favorites delay (:906). It becomes a keyword `manual`: `next_wallpaper(*, bypass_history=False, manual=False)`, `prev_wallpaper(*, manual=False)`, `move_to_trash(file=None, *, manual=False)`. A user action in the shell (menu, tray wheel, thumbs, hotkey) passes `manual=True`; timers and IPC commands pass nothing, as upstream `process_command` passes no widget (:2518-2520). Moved-body edits these signatures cause, the only ones: :1640 and :1650 → `self.auto_changed = not manual` (3.1a, with `prev_wallpaper`/`next_wallpaper`); :2094 → `self.next_wallpaper(manual=manual)` (3.2, with `move_to_trash` → `core/commands`). `on_indicator_scroll_throttled` (:1635, :1637; `qt/tray` 6.4) calls with `manual=True`.
- Flags keyword-only: `next_quote(*, bypass_history=False)`, `on_pause_resume(*, change_enabled=None)`, `on_quotes_pause_resume(*, change_enabled=None)`. Every engine-side caller at 07dab4c passes them by keyword (:2518-2551); the GTK shell's positional `widget` can then never land in a flag.
- `UIPort.alert(title, message, *, warning=False)`: :2068 (move/copy failed) is `MessageType.WARNING`, :2446 INFO.
- `UIPort.thumbs_add(kind, file, *, at_front=False)`: for `kind="history"`, `at_front` False means the view reloads from `EngineFacade.used` and pins (upstream `refresh_thumbs_history` :1818-1829; callers :1793, :2647); ignored for `"downloads"`.
- `UIPort.server_status_changed()`: no argument. The status text is UI logic (upstream `PreferencesVarietyDialog.update_status_message` reads `parent.server_options`, the version and the smart-profile URL); the UI reads `EngineFacade.server_options`.
- `UIPort.refresh_tray(state)`: `state` is a frozen dataclass `TrayState` in `variety/core/ui_port.py`, written at 3.1a with the engine half of `update_indicator`. Fields (DERIVED from :724-919 and `update_indicator_icon` :2570-2586): `file`, `auto_changed`, `deleteable`, `favs_op`, `has_source`, `origin_label`, `origin_enabled`, `author_label`, `can_prev`, `can_fast_forward`, `has_downloaders`, `has_downloads`, `has_image_url`, `change_enabled`, `quotes_visible`, `quote_has_author`, `quote_source_name`, `quote_can_prev`, `quotes_change_enabled`, `quote_in_favorites`, `quote_favorites_exist`, `no_effects_visible`, `no_effects_active`, `icon` (None = tray hidden). UI-side state stays UI-side: thumbs `is_showing` flags, the rating submenu (built from `file` when `deleteable`), the 2 s re-enable timer. A field change at 3.1a is recorded in ER-3, not ruled as a member addition.
- Unchanged and frozen: `notify(title, message="", icon=None, important=False)`, `thumbs_mark_active(file, position=None)`, `thumbs_remove(file)`, `thumbs_repaint()`, `options_changed()`, `add_sources(source_type, locations) -> int`, `show_welcome()`, `ask_privacy() -> bool`, `show_preferences()`, `quit()`. Scheduler: `ThreadScheduler.owner_thread()` is `None` before `start()` (a UIPort call then fails the thread rule).

---

## TP-2.2a Adapter reorganization by seam (R-8; no production change)

**Scope.** `tests/characterization/_subject.py` only: remove the three section markers, regroup by seam (common: patch registry, home/options, recorders; Scheduler: `Timers`, `_Proxy`, `sync_timers`; Platform: display, pictures, image size, metadata, rating, fonts, pixbuf formats; engine: `_Subject`, `make_engine_subject`, `ui`, `record_engine`, `seed_engine_random`, `patch_time`, `make_quotes_engine`, `REFRESH_LEVEL`; commands/imaging: `dispatch`, `DISPATCH_TARGETS`, `patch_subprocess`, `patch_executable`, `patch_magick`, `patch_colors`, `display_modes`, `set_display_modes`), section-local imports to the top, `_14b` import aliases dropped, docstring "Layout" rewritten to the seam layout and the REBIND rule. No binding changes. New file `tests/harness/test_adapter_layout.py` (outside CHAR's pathspec) holds the mechanical done criteria (Manager §5 item 3).

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| AD-01 | no section markers, no section-suffixed names | 0 `marker` lines (`^# === 1\.`) and 0 `suffix` lines (NAME tokens ending `_13`, `_14a`, `_14b`, by `tokenize`) in `_subject.py` | 1 | node | Manager §5.3; Process Learning Step 1 process fix 2 ("0 suffix hits"); scope line (`_14b` aliases dropped) | RED-B: 3 markers (:530, :699, :786) + 10 suffix tokens (:792, :793, :795, :796, :825, :830, :836, :901, :943, :947; MEASURED S6) |
| AD-02 | one definition per name | module-level names bound by `def`, `class`, `Assign` (tuple targets unpacked), `AnnAssign` and `import`/`from … import` (bound name = `asname`, else the first dotted component) are unique (AST). `AugAssign` modifies a binding and is not counted (S6) | 1 | node | Manager §5.3; S9 FIX-1 (stale `_vw_module_14b`) | INV at the tag (S9 FIX-1 removed the duplicate). Known-bad AD-04[dup_name] |
| AD-03 | no duplicate bodies | no two module-level functions with equal `ast.dump` of their bodies, leading docstring excluded (a stale copy with an edited docstring is still a copy; S6: still 0 at the tag, MEASURED) | 1 | node | Manager §5.3 | INV at the tag. Known-bad AD-04[dup_body] |
| AD-04 | known-bad: the checker on planted copies in `tmp_path` | a copy with a `# === 1.3 ===` line; a copy with `def sync_timers` twice; a copy with `def _x2` whose body equals `_vw_module`'s; a copy with `_x_14b = 1` appended (S6) → each reported by its rule and name | 4 | node | — | RED-B: checker missing |

**Check:** `py -m pytest tests\harness\test_adapter_layout.py tests\harness\test_adapter_core.py` (A-01, A-02 green); CORE `--min-passed 375` (376 exits 1); CHAR (266, diff clean outside `_subject.py`).
**Zero:** AD-01..AD-03 on the reorganized file.
**Known-bad:** AD-04 (4); and the REBIND evidence below.
**REBIND (2.2a).** The reorganization is the first `_subject.py` edit after the tag, so it is a REBIND with no binding change: all three Phase 0 diffs apply unchanged (no production edit) and fire 19 / 8 / 13 with sets identical to the Phase 0 set files. Process Learning row: "2.2a adapter reorganized by seam; parity 19/8/13". Result (MEASURED S7, ER-2 §2): 19 over 1.3's files, 49 over all of CHAR (same 49 with the tagged adapter), 8, 13; all sets identical; 58/58 top-level definitions AST-equal to the tag.
**Count:** 7 (new; R-8 split; S6 added AD-04[suffix]). The draft had none: the reorganization was budgeted at ~30 lines (ER-2 §0 correction 1: MEASURED 873).
**Size:** ~900 DERIVED (ER-2 §0).
**Checker (S6).** `scripts/checks/adapter_layout.py <file>`, rules `marker`, `suffix`, `dup_name`, `dup_body`; one line per problem, then `<n> problems`; exit 0 only with 0.
**Fixed later:** `N_2.2a`.

---

## TP-2.2b Routing: scheduling sites through the Scheduler; import-light package

**Design.** `variety.core.scheduler.set_current(s)` / `current()` is the one process-wide injection point (module global `_current`), used only by the `Util` shims, the frozen GTK shell and `gtk_main.py`; engine code from 3.1 gets its Scheduler by constructor. `current()` with none set raises `NoScheduler(RuntimeError)`. `Util.add_mainloop_task(fn, *args)` → `current().call_soon(fn, *args)`; `Util.on_gtk` wraps the same. `variety.core.scheduler.on_owner(f)` is the decorator VarietyWindow's 3 `@on_gtk` methods use. VarietyWindow's 13 sites call `current()`. `variety/__init__.py` keeps `SafeLogger` and `logging.setLoggerClass` and a lazy `main()` importing `variety.gtk_main`; the dbus/gi bootstrap (`VarietyService`, `_check_quit`, `_sigint_handler`, `main`) moves to `variety/gtk_main.py` (frozen legacy), which defines `_GtkScheduler` (GLib idle/timeout adapter; never run on this host) and installs it with `set_current` in `main()`; the two `_check_quit` timers (`:116` 1000 ms, `:263` 2000 ms) call `current().call_later`. `pyproject.toml` `variety = "variety:main"` stays.

Sites (VERIFIED at 07dab4c): VarietyWindow `GObject.timeout_add` `:183, :914, :2496, :2556`; `Util.add_mainloop_task` `:903, :1578, :1591, :2116, :2265, :2690`; `@on_gtk` `:2228` (`on_quit`), `:2267` (`first_run`), `:2569` (`update_indicator_icon`); `variety/__init__.py` `:116`, `:263` (`GObject.timeout_add(… _check_quit)`, both move to `gtk_main.py` as `current().call_later`); `QuoteWriter.py:48`. The 12 `threading.Timer` sites are thread spawns, out of scope.

**QuoteWriter (G-15).** Routed as written: `write_quote` (`QuoteWriter.py:33-50`) schedules `go` and blocks on `done_event.wait()`. Its one caller is `apply_quote` (`VarietyWindow.py:1473`), reached only from `do_set_wp` (:1568). `do_set_wp` is called from `set_wp_throttled` through `threading.Timer(0, …)` (:1250, a worker thread) and from `on_quit` (:2258, an `@on_gtk` method, so on the main loop); `on_quit` sets `options.quotes_enabled = False` at :2255 before that call, and `apply_quote` returns early unless `quotes_enabled` (:1469). The `@throttle` trailing call (`Util.py:139-142`) runs on a `threading.Timer`. VERIFIED from source: `:1473` never runs on the main loop. Any Phase 1 test that reaches `write_quote` carries `@pytest.mark.timeout(10)`; none is planned (cairo is stubbed); 6.2 replaces it.

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| RT-01 | checker over the production tree | 0 hits outside the exempt list (RT-04) | 1 | checker output (file:line per hit) | gameplan 2.2 | RED-B: 16 hits (MEASURED S0-G1; sites above) |
| RT-02 | known-bad fixtures (`tests/checks/fixtures/scheduling/`, not `test_*`) | `GObject.timeout_add(`, `GObject.idle_add(`, `GLib.timeout_add(`, `Gdk.threads_add_idle(`, `Util.add_mainloop_task(`, `@on_gtk`, `GLib.idle_add(`, `GLib.timeout_add_seconds(` → 1 hit each (last two: S8) | 8 | checker output | gameplan 2.2 known-bad; survey §8 spellings | RED-B: checker missing |
| RT-03 | zero fixture | file using `scheduler.call_later` → 0 | 1 | checker output | gameplan 2.2 zero | RED-B |
| RT-04 | exempt list is a literal and cannot rot | files {`ThumbsWindow.py`, `ThumbsManager.py`, `AbstractAddByQueryDialog.py`, `PreferencesVarietyDialog.py`}; the `Util.py` definitions of `add_mainloop_task`/`on_gtk`; the body of class `_GtkScheduler` in `gtk_main.py`. A listed file or class absent from the tree is an error | 1 | node | SE F-10 | RED-B |
| IL-01 | `import variety` without the stub | `py -I` subprocess, clone root on `sys.path`, no conftest: exit 0; `gi`, `dbus`, `cairo` not in `sys.modules` | 1 | subprocess stdout | gameplan 2.2 check; survey M1 | RED-B: `ModuleNotFoundError: dbus` (`variety/__init__.py:18`) |
| IL-02 | entry point intact and lazy | `variety.main` callable; `variety.gtk_main` not in `sys.modules` after `import variety`; `pyproject.toml` has `variety = "variety:main"` | 1 | subprocess | NR-6 | RED-B (IL-01 fails first) |
| IL-03 | logger class | [in_process] after `import variety`, `logging.getLoggerClass().__name__ == "SafeLogger"`; [submodule_first] fresh `py -I` subprocess: `gi_stub.install()` (Util imports gi until 2.4), then `import variety.Options` first, then `type(logging.getLogger("variety")).__name__ == "SafeLogger"` | 2 | node; subprocess | `variety/__init__.py:58`; char O-12 hazard (E13, `cd063c9`) | **INV** both (true under the stub at the tag). Known-bad `step2_2b.diff` hunk 3 |
| IL-04 | bootstrap in `gtk_main.py` | AST of `variety/gtk_main.py` defines `main`, `VarietyService`, `_check_quit`, `_sigint_handler`, `_GtkScheduler` | 1 | node | Design Notes, GTK shell status | RED-B: file missing |
| SH-01 | `Util.add_mainloop_task` delegates | with `set_current(ManualScheduler)`: `add_mainloop_task(f, 1, 2)` runs nothing until `run_pending()`, then `f(1, 2)` once on the owner thread | 1 | node | gameplan 2.2 | RED-B: `GiStubCalled` (`Gdk.threads_add_idle`, `Util.py:912`) |
| SH-02 | `on_gtk` and `on_owner` delegate | same for a function decorated with each (parametrized) | 2 | node | `Util.py:969-974` | RED-B |
| SH-03 | no silent default | with `_current` monkeypatched to `None`, `current()` raises `NoScheduler` | 1 | node | — | RED-B |
| SH-04 | guard scheduler (rule 8) | pytester inner test calls `Util.add_mainloop_task(f)` inside `try: … except: pass` with no scheduler set → reported failed with `SchedulerMissing` | 1 | inner outcome | rule 8 | RED-B |

Any new test that asserts `variety` log text resolves a callable `msg` (as char O-12 does).

**REBIND (2.2b).** `sync_timers` and `dispatch` per the rebinding table. Retargeted hunks, `tests/mutations/phase1/step2_2b.diff`:
- hunk 1: `process_command`'s routed `call_later(3000 if initial_run else 1, …)` → `2999` → `test_c04_command_delay`, `test_c04_initial_run_ignores_trash_favorite`, `test_c02_free_args_initial` fail.
- hunk 2: `process_command`'s routed `call_later(5000, _process_urls)` → `4999` → `test_c02_free_args_initial` fails.
- hunk 3: `variety/__init__.py` drops `logging.setLoggerClass(SafeLogger)` → IL-03 [in_process] and [submodule_first] fail.
**Mutation parity (2.2b).** Selection all of CHAR (header). Expected (DERIVED): `step1_4a.diff` hunk 4's trailing context holds `    @on_gtk` (:2228), which becomes `@on_owner`, so the diff stops applying; its copy `tests/mutations/phase1/step2_2b_step1_4a.diff` fires the same 8. `step1_3.diff` and `step1_4b.diff` apply with offsets and fire 49 and 13.
**Checker (S8).** `scripts/checks/no_gobject_scheduling.py [paths...]` (`--list-exempt`). Matches by AST: calls `<R>.<a>(` with receiver `R` in {`GObject`, `GLib`} and `a` in {`timeout_add`, `timeout_add_seconds`, `idle_add`}; `Gdk.<a>(` with `a` in {`threads_add_idle`, `threads_add_timeout`, `threads_add_timeout_seconds`}; `Util.add_mainloop_task(`; decorator `on_gtk` (bare or attribute). Receiver must be the bare name. Not matched, accepted: aliased imports (`from gi.repository import GLib as G`, `from gi.repository.GLib import idle_add`); 0 in the tree outside the exempt files (MEASURED S8). Backstop: the strict gi stub fails any reached gi call until 3.3, and the 3.3 guard keeps gi out of `variety/core/`.
**Adapter import convention (S8).** `_subject.py` imports a `variety` submodule it patches as `from variety.<pkg> import <mod> as _<mod>_module` (as `import variety.profile as _profile_module` does). AD-02 keeps the bound-name rule: two plain `import variety.<x>` both bind `variety` and are reported; the 2.2b `sync_timers` rebind uses `from variety.core import scheduler as _scheduler_module`.
**SH-04 inner conftest (S8).** The inner pytester run gets a copy of the clone's `tests/conftest.py`, read at test time, so it runs whatever session setup 2.2b installs there (stub, plugins, guard). Accepted.
**Check:** `py -m pytest tests\checks\test_no_gobject_scheduling.py tests\core\test_import_light.py tests\core\test_scheduler_shims.py`; CORE `--min-passed 396` (397 exits 1); CHAR; parity.
**Zero:** RT-01 → 0 on the routed tree; RT-03.
**Known-bad:** RT-02 (8); the tag tree → 16 hits (red run, logged); `step2_2b.diff` hunks 1-3; SH-04.
**Count:** 21 (gameplan ~6; S8 +2 RT-02): the 6 other scheduling spellings, the exempt-list guard, entry-point and logger checks (IL-03 subprocess case: char O-12), shim delegation, the guard scheduler that replaces the stub's signal at the routed sites.
**Size:** ~850 DERIVED (ER-2 §0).
**Result (S10).** `[2.2b]` a9150ef PASS: RT-01 0 hits (`scanned: 73 files`); check 21; CORE 396 / 397 exits 1; CHAR 266, diff 0; hunks 1-3 fired 3 / 1 / 2; parity 49 / 8 (`step2_2b_step1_4a.diff`) / 13, sets identical to the reference files. `N_2.2b` = 21, final.
**Fixed later:** IL-03 [submodule_first] drops its `gi_stub.install()` line at 3.3 (stub deleted; after 2.4 it is not needed).

---

## TP-2.3 DR-3: `variety/platform/` interface, fake, Windows skeleton, selector

**Interface** (frozen at this sub-task's suite review; a later addition needs an SWE ruling in Process Learning). 20 abstract members: `get_wallpaper`, `set_wallpaper`, `resolve_hook`, `run_hook`, `set_lock_screen`, `acquire_instance`, `ipc_serve`, `ipc_send`, `get_autostart`, `set_autostart`, `open_path`, `open_url`, `edit_file`, `trash`, `known_folders`, `tool_path`, `subprocess_kwargs`, `display_geometry`, `find_font_file`, `capabilities`. No slideshow member: `tool_path("variety-slideshow")` + `capabilities().slideshow` (O-4). Records: `DisplayGeometry(primary: (int, int), virtual: (int, int), scale: float)` in physical pixels; `Capabilities(lock_screen, slideshow, fortune, trash)`, frozen, all `bool`. Hook precedence lives once, in the base-class bodies of `set_wallpaper`, `get_wallpaper`, `set_lock_screen` (S10 ruling, option A). The three stay `@abstractmethod`, so the 20-name literal is the public member set and `__abstractmethods__` equals it; each concrete backend overrides them with a one-line `return super().<name>(...)`. The bodies validate `mode` (`ValueError`), then call `self.resolve_hook`, `self.run_hook`, `self.capabilities` (lock screen only) and the backend's `_apply_wallpaper(path, mode)`, `_read_wallpaper()`, `_apply_lock_screen(path, mode)`. Those three are protected backend hooks: plain methods on `Platform` that raise `NotImplementedError`, not abstract, not in the 20. The Windows skeleton's 20 members raise `NotImplementedError` directly until Phase 2 (PS-03). A backend that skips `super()` fails PC-05..PC-08 (the EagerFake control proves it). The contract test takes a backend factory (FakePlatform now; WindowsPlatform with mocks in Phase 2).

**Declared API (frozen at S10; hook, profile and folder signatures amended at S14, see "S14 amendment" below).** `variety.platform` exports `Platform`, `DisplayGeometry`, `Capabilities` (frozen dataclass, fields in order `lock_screen, slideshow, fortune, trash`), `HookResult(rc, stdout, timed_out)` (frozen; `rc` is `int`, or `None` when `timed_out`; `stdout` `str`), `NoInstance(Exception)`, `PlatformUnsupported`, `get_platform`, `reset_platform`; `WindowsPlatform` lives in `variety.platform.windows`, imported only by the selector. Hook files: `<known_folders()["config"]>/scripts/<name><ext>`; hook names `set_wallpaper`, `get_wallpaper` (args `[]`), `set_lock_screen` (same 4 args as set). `resolve_hook(name) -> str | None`. `run_hook(path, args, *, timeout=10) -> HookResult`. `set_lock_screen` returns True when the hook or the apply ran, False when nothing ran. `acquire_instance(profile_id)` → an object with `release()`, or `None`. `ipc_serve(profile_id, handler)` → an object with `close()`; `handler(argv: list[str]) -> str | None`. `find_font_file(family, weight, style)`, all `str`. FakePlatform test API (not Platform members): `calls`, a list of `(name, args_tuple)` that holds at least `open_path`, `open_url`, `edit_file`; `set_tool(name, path)`; `set_font(family, weight, style, path)`; `tool_path` returns the string given. FakePlatform state (folders, tools, fonts, instance locks, IPC servers, autostart, wallpaper) is per instance; no module-level registry.

**Signatures (O-3; VERIFIED against `VarietyWindow.py:2784-2810` at 07dab4c).** `set_wallpaper(path, mode, *, auto="manual", original=None)` and `set_lock_screen(path, mode, *, auto="manual", original=None)`: upstream's `set_desktop_wallpaper(wallpaper, original_file, refresh_level, display_mode, lock_screen=False)` runs one argv for both, `[script, wallpaper, auto, original_file, display_mode]` with `timeout=10` (:2797-2798), choosing `set_lock_screen_script` or `set_wallpaper_script` (:2785). `auto` ∈ {`manual`, `auto`, `refresh`} (:2787-2790). `original=None` → the hook receives `path` (every upstream caller passes the source file; `do_set_wp` → `set_desktop_wallpaper(to_set, filename, …)`). Hook timeout 10 s, as upstream.

**S14 amendment (`[2.3] fix`; W2-SE F-2, F-4, N-3; seam change ruled at S14).** Committed after `[2.4a]`, before the 2.4b tests are written. Member set unchanged (20). Signatures:
- `set_wallpaper(path, mode, *, auto="manual", original=None, script=None)`, `get_wallpaper(*, script=None)`, `set_lock_screen(path, mode, *, auto="manual", original=None, script=None)`: `script` is the Options value (`set_wallpaper_script`, `get_wallpaper_script`, `set_lock_screen_script`; upstream `Options.py:117-127`, already `expanduser`ed; defaults `<profile>/scripts/<name>`, `:653-655`). Each body passes it on as `self.resolve_hook(<name>, script=script)`.
- `resolve_hook(name, *, script=None) -> str | None`. Base `b` = `script`, or `<known_folders()["config"]>/scripts/<name>` when `script` is None. Returns `b` when its suffix (case-insensitive) is in `HOOK_EXTS` and it is a file; else the first `b + ext` that is a file, `ext` in `HOOK_EXTS` order; else None. An extensionless file is never a hook (PC-04[bash_only] holds). A configured `script` is authoritative: no fallback to the default folder (upstream runs the option path or nothing, `VarietyWindow.py:2735, :2785`).
- `get_autostart(profile)`, `set_autostart(enabled, profile)`; `acquire_instance(profile)`, `ipc_serve(profile, handler)`, `ipc_send(profile, argv)` (parameter `profile_id` renamed `profile`). `profile` is the profile directory path (`variety.profile.get_profile_path()`). Backends key on `profile_key(p) = os.path.normcase(os.path.abspath(os.path.expanduser(p)))` (module function in `base.py`, exported; not a member); 5.1 hashes that string. The default profile is the one whose key equals `profile_key(known_folders()["config"])` (5.2 Run value `Variety` vs `Variety-<pid>`).
- `known_folders()` keys `config` (the default profile directory), `cache`, `pictures`, `system_wallpapers`, **`profiles`** (parent of named profiles; 5.4: `%APPDATA%\variety-profiles`; upstream `profile.py:14-16`). "Fixed later" key ruling closed.
- Docstrings only (no case here): `edit_file(path)` returns after the editor process exits; callers run it off the owner thread (TP-3.2 CM-08; 5.2 waits on the launched process, notepad fallback included). Platform threading: members may be called from any thread; `set_wallpaper`, `get_wallpaper`, `set_lock_screen`, `run_hook`, `edit_file` block (up to `HOOK_TIMEOUT` for hooks) and are not called on the owner thread except on the quit path (accepted); an `ipc_serve` handler runs on a backend thread and calls only `commands.query`/`dispatch`.
- Test edits that follow: PC-05..PC-08 instance stand-ins for `resolve_hook` accept `script=None`; PS-03 argument table uses the new arities; PC-15 key set gains `profiles`; PC-10..PC-12 pass profile paths under `tmp_path`.

**FakePlatform.** `FakePlatform(root)`: `known_folders()` keys `config`, `cache`, `pictures`, `system_wallpapers`, `profiles` (S14) under `root`; autostart state per `profile_key`; hook scripts directory `known_folders()["config"]/scripts`; setters for tests and the adapter: `set_geometry(DisplayGeometry)`, `set_folder(key, path_or_callable)` (a callable is resolved at each `known_folders()` call), `set_tool(name, path)`, `set_font(family, weight, style, path)`, `set_capabilities(...)`; ordered call log `calls`; `run_hook` never spawns: it records the call and returns `HookResult(0, "", False)`. `set_hook_result` is deferred to 3.2, where its consumer is (`patch_executable` → FakePlatform hooks, WP-01..WP-06), and lands there with its test (S10). The contract rows do not use it: PC-05..PC-08 replace `run_hook` and the three backend hooks on the instance, so the same rows run against WindowsPlatform in Phase 2.

**Selection.** `get_platform()`: `VARIETY_PLATFORM=fake` → FakePlatform; `=windows` → WindowsPlatform; unset on `win32` → WindowsPlatform; unset elsewhere → `PlatformUnsupported` naming NR-1; other values → `ValueError`. Cached; `reset_platform()`. `tests/conftest.py` sets `VARIETY_PLATFORM=fake` at session start with `os.environ.setdefault` (subprocesses inherit it; a run started with another value keeps it, which is how PS-07 fires); an autouse session check, whose message contains `platform session check` and the selected class name, asserts `type(get_platform()) is FakePlatform` unless the item is `live_windows`; an autouse function fixture resets FakePlatform state with the test's `tmp_path` as `root`.

`tests/platform/test_contract.py`:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| PC-01 | abstract member set | `Platform.__abstractmethods__` == the 20-name literal | 1 | node | gameplan 2.3 | RED-B: package missing |
| PC-02 | known-bad: `BrokenFake` without `get_wallpaper` | instantiation raises `TypeError`; the contract fixture reports the class | 1 | node | gameplan 2.3 known-bad | RED-B |
| PC-03 | round trip; mode set | set then get returns the path; a mode outside {os, zoom, centered, scaled, stretched, spanned, wallpaper} → `ValueError` | 2 | node | DR-4; survey C7 | RED-B |
| PC-04 | `resolve_hook` order | `.bat` > `.cmd` > `.ps1` > `.py` (all four, remove the winner each step: 4); extensionless bash `set_wallpaper` only → `None` (survey M8) | 5 | node | Design Notes, hook precedence | RED-B |
| PC-05 | set precedence | no hook → apply once; rc 0 → hook then apply; rc 3 → hook, no apply; rc 1 → hook then apply; timeout → apply | 5 | call log | Design Notes; SE F-2 | RED-B |
| PC-06 | hook argv | [explicit] `[path, auto, original, mode]`; [original_none] `[path, "manual", path, mode]` | 2 | call log | VERIFIED `VarietyWindow.py:2797` | RED-B |
| PC-07 | get precedence | no hook → backend; rc 0 non-empty stdout → stripped stdout; rc 0 empty → backend; rc ≠ 0 → backend | 4 | node | Design Notes; upstream `:2739-2753` | RED-B |
| PC-08 | lock screen | cap True, no hook → apply; cap True, hook rc 3 → no apply; cap False + hook → hook only; cap False, no hook → returns False, no call | 4 | call log | Design Notes; Open Question (c) | RED-B |
| PC-09 | capabilities record | frozen; fields exactly `lock_screen`, `slideshow`, `fortune`, `trash`, all bool | 1 | node | SE N-4 | RED-B |
| PC-10 | single instance | first `acquire_instance(profile)` wins, second gets `None`, release then reacquire wins; two profiles independent; [normalized] (S14) `p` held → `acquire_instance(p.upper() + os.sep)` gets `None` (same `profile_key`) | 3 | node | DR-7; W2-SE F-2 | RED-B; [normalized] RED-B at `[2.3] fix` red |
| PC-11 | IPC | `ipc_send` returns the handler's string; handler `None` → `""` (`variety/__init__.py:100`); no server → `NoInstance` | 3 | node | DR-7; SE F-1 | RED-B |
| PC-12 | autostart | set True → get True; set False → get False (profile = `known_folders()["config"]`); [per_profile] (S14) `set_autostart(True, A)` → `get_autostart(A)` True, `get_autostart(config)` False | 2 | node | DR-10; W2-SE F-2 | RED-B; [per_profile] RED-B at `[2.3] fix` red (`TypeError`) |
| PC-13 | `open_path`, `open_url`, `edit_file` | each recorded once with its argument | 3 | call log | DR-10 | RED-B |
| PC-14 | trash | existing file → True and gone; missing → False | 2 | node | survey M11 | RED-B |
| PC-15 | `known_folders()` | keys == {`config`, `cache`, `pictures`, `system_wallpapers`, `profiles`} (S14); all absolute | 1 | node | SE F-6; DR-11; W2-SE F-2 | RED-B |
| PC-16 | `tool_path` | registered → path; unknown → `None` | 2 | node | SE F-6 | RED-B |
| PC-17 | `subprocess_kwargs()` | a dict (fake default `{}`) | 1 | node | SE F-6 | RED-B |
| PC-18 | `display_geometry()` | `DisplayGeometry`; ints; float scale; virtual ≥ primary on both axes | 1 | node | Design Notes, display geometry | RED-B |
| PC-19 | `find_font_file` | mapped family/weight/style → path; unknown → `None` | 2 | node | survey M10 | RED-B |
| PC-20 | configured hook path (S14) | `script = <tmp>/custom/hook`; [ext_added] `hook.cmd` there and `<config>/scripts/set_wallpaper.bat` present → `.../custom/hook.cmd`; [ext_given] `script = .../hook.ps1`, file exists → that path; [extless_only] only the extensionless `hook` → `None`; [authoritative] nothing at `script`, default-folder `.bat` present → `None` | 4 | node | W2-SE F-2; `Options.py:117-127, :653-655`, `VarietyWindow.py:2735, :2785` | RED-B at `[2.3] fix` red (`TypeError`: no `script`) |
| PC-21 | precedence bodies pass `script` (S14) | instance stand-in for `resolve_hook` records `(name, script)`: `set_wallpaper(p, "zoom", script=S)` → `("set_wallpaper", S)`; `get_wallpaper(script=S)` → `("get_wallpaper", S)`; `set_lock_screen(p, "zoom", script=S)` → `("set_lock_screen", S)` | 3 | call log | W2-SE F-2 | RED-B at `[2.3] fix` red |

`tests/platform/test_selector.py`:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| PS-01 | session selection | `type(get_platform()) is FakePlatform` under pytest | 1 | node | gameplan 2.3 zero | RED-B |
| PS-02 | caching | two calls → same object; after `reset_platform()` → new | 1 | node | — | RED-B |
| PS-03 | Windows skeleton | `VARIETY_PLATFORM=windows` (monkeypatched) → `WindowsPlatform`; each of the 20 members raises `NotImplementedError` (loop) | 1 | node | gameplan 2.3 | RED-B |
| PS-04 | non-Windows host | `sys.platform` patched to `linux`, env unset → `PlatformUnsupported` containing `NR-1` | 1 | node | SE N-1 | RED-B |
| PS-05 | bad value | `VARIETY_PLATFORM=bogus` → `ValueError` | 1 | node | — | RED-B |
| PS-06 | lazy backend | `py -I` subprocess: `import variety.platform` leaves `variety.platform.windows` out of `sys.modules` | 1 | subprocess | Core boundary; needs 2.2b's import-light package | RED-B |
| PS-07 | known-bad: session check | inner session with `VARIETY_PLATFORM=windows`, no `live_windows` marker → session errors with the check's message | 1 | inner outcome | gameplan 2.3 known-bad | RED-B. UNV-6 settled (MEASURED S9, `cr_scratch/step2_logs/S9_unv6_probe.log`): a `runpytest_subprocess` inner run sees the env at conftest import and in a session fixture; pytester mechanism kept. Inner conftest = copy of `tests/conftest.py` (as SH-04) |
| PS-08 | toolkit- and platform-free | AST of `platform/__init__.py`, `platform/base.py` (S10) and `platform/fake.py`: no `gi`, `dbus`, `cairo`, `PySide6`, `ctypes`, `winreg`, `winrt`, `msvcrt`, `_winapi` | 1 | node | Core boundary | RED-B |
| PS-09 | per-test FakePlatform reset (S10) | at test start `Path(get_platform().known_folders()["config"])` is inside this test's `tmp_path`, and `get_platform().calls == []` | 1 | node | Selection paragraph; 2.4b REBINDs set state on `get_platform()` per test | RED-B |

**Check:** `py -m pytest tests\platform\test_contract.py tests\platform\test_selector.py`; CORE `--min-passed 448` (449 exits 1); CHAR. **`[2.3] fix` check (S14):** same selection → 61 passed; CORE `--min-passed 475` (476 exits 1); EagerFake control re-run (`-k pc05`, `[EagerFake-rc3]` fails); CHAR 266, diff 0; parity 49/8/13. Red first: the 9 new cases fail on `TypeError` (RED-B), the 52 stay green after the stand-in edit; recorded in ER-2.
**Per-test fixture cost (S12).** The autouse fixture requests `tmp_path` for every item. Accepted: CORE 64.5 s at 336 (S2) → 70.1 s at 448 (S11) is 0.192 → 0.156 s per passed test; no cost visible. Revisit if CORE wall time passes 120 s.
**Zero:** FakePlatform passes PC-01..PC-19; PS-01 and the autouse session check on every run.
**Known-bad:** PC-02; `EagerFake` that applies after rc 3 → PC-05[rc3] fails: control run `$env:VARIETY_CONTRACT_BACKEND="eager"; py -m pytest tests\platform\test_contract.py -k pc05` → `[EagerFake-rc3]` fails, the other PC-05 cases pass (S10: environment switch in `tests/platform/conftest.py`; not counted); PS-07; PS-04.
**Spec notes (S10).** `reselect` (test_selector.py) tears down before `monkeypatch` (it requests it), so its teardown `reset_platform()` runs with the test's env still set: `reset_platform()` only clears the cache and never selects. PC-13, PC-16, PC-19 use the FakePlatform test API (`calls`, `set_tool`, `set_font`); the Phase 2 suite review gives the WindowsPlatform factory the same three through its mocks or marks the rows fake-only.
**CHAR:** no adapter edit (INV here). **REBIND:** none. **Parity:** not run (new modules only).
**WP-04/WP-05 note (G-6).** The precedence rule departs from upstream (script instead of gsettings; errors swallowed). It surfaces only when 3.2 rebinds wallpaper set to Platform; the 3.2b suite review rules the adapter mapping or logs a CHAR ruling.
**Count:** 52 (gameplan ~30; S10 PS-09 +1): precedence alone is 20 cases (set, argv, get, lock screen, resolution order). `[2.3] fix` +9 (S14; counted as `N_fix`): PC-10 +1, PC-12 +1, PC-20 4, PC-21 3. Size ~150 DERIVED.
**Size:** ~1,445 DERIVED (ER-2 §3-red 1,428 + PS-09). If the MEASURED numstat at commit exceeds 1,500, the Engineer stops before committing and reports; no split point is declared for 2.3.
**Done criterion (S4):** `scripts/checks/allocation_complete.py` reads the `Platform` member set from the abstract methods of `variety/platform/base.py` by AST; the 20-name literal is deleted; AL-01 stays green. No new case.
**Fixed later:** `N_2.3`. The `known_folders()` key set: ruled at S14 (`profiles` added); a further key needs an SWE ruling.

---

## TP-2.4 DR-2b: de-gi `Util.py` (pyexiv2, Pillow, fontspec, display delegate)

**Contract.** `Util.read_metadata`, `write_metadata`, `get_rating`, `set_rating`, `get_size`, `is_image`, `get_thumbnail_data`, `gtk_to_fcmatch_font`, `get_primary_display_size`, `get_multimonitor_display_size`, `get_xdg_pictures_folder`, `get_file_icon_name`, `superuser_exec` keep their upstream signatures. Display size: 12 call lines, 10 outside `Util.py` (MEASURED at 07dab4c, Manager G-4). Metadata moves to `variety/core/metadata.py` on pyexiv2 2.16.1 [Q-3]: `pyexiv2.registerNs("https://launchpad.net/variety/", "variety")` once at import (idempotent, process-global; ER-2 §0 P-1b); `pyexiv2.ImageData` on file bytes (`pyexiv2.Image(path)` fails on a non-ASCII directory, MEASURED 2026-12-02); write-back to a temp file in the same directory then `os.replace`; on any failure the temp file is deleted (ER-2 §0 P-4: `os.replace` onto an open target raises `PermissionError` winerror 5 and leaves the temp). **Description read order (CR-1, ruled S12; VERIFIED against GExiv2 `gexiv2_metadata_get_comment`, gexiv2 master `gexiv2/gexiv2-metadata.cpp`):** first non-empty of the JPEG COM segment (`read_comment()`; GExiv2 caches `image->comment()` at open and returns it first), `Exif.Image.ImageDescription`, `Exif.Photo.UserComment`, `Exif.Image.XPComment`, `Iptc.Application2.Caption`, `Xmp.dc.description` (LangAlt, unwrapped to its `x-default` text; ER-2 §0 P-1, correction 4), `Xmp.acdsee.notes`. Held once in `core/metadata.py` as the tuple `COMMENT_READ_ORDER`. Write sets the COM segment, `Exif.Image.ImageDescription`, `Exif.Photo.UserComment`, `Iptc.Application2.Caption`, `Xmp.dc.description` (P-1's MEASURED set; GExiv2 `set_comment` also writes `XPComment`, which a read never reaches after a Variety write because `ImageDescription` precedes it; not written). **`description` on write (S16, VERIFIED against gexiv2 master `gexiv2-metadata.cpp`):** `None` clears the COM segment only and leaves the four tag targets as they are (upstream `clear_comment` sets GExiv2's cached comment, read from `image->comment()` at open, to `""`; `save_file` writes the cache to COM through `image->setComment`; no tag is touched), so a read after returns the first remaining target (MD-12[none]). `""` deletes the five targets (upstream `set_comment("")` wrote empty strings to them; both read back as no description, because `get_comment` and `COMMENT_READ_ORDER` skip empty values; MD-12[empty]). Live caller: `UnsplashDownloader.py:112` passes `item.get("description", …)`, `None` when the API returns null. On `tests/test.jpg` all five targets hold the same text and `XPComment` is `''` (MEASURED S12, read-only `ImageData`), so MD-01 cannot see the order; MD-11 does. `Util`'s JSON sidecar fallback (`Util.py:517-529` write, `:585-592` read) stays in `Util` as upstream has it. `Util._PIXBUF_SUPPORTED_FORMATS` is replaced by `Util._IMAGE_FORMATS` (Pillow: `"webp"` if `PIL.features.check("webp")`, `"avif"` if `features.check("avif")`). `get_xdg_pictures_folder` → `get_platform().known_folders()["pictures"]`; `get_file_icon_name` → `"folder"` (only caller `FolderChooser.py:57`, GTK, removed in 8.4; O-7); `superuser_exec` raises `PlatformUnsupported` on `win32`.

**DELTAS backlog row owned here (copied from Design Notes, DELTAS backlog).** U-2, untested: real `GLib.get_user_special_dir` on Windows was never characterized; the adapter's `patch_pictures_folder` supplies `~/Pictures`; 2.4 rebinds it to FakePlatform `known_folders()["pictures"]` (UG-03 tests the delegate); the real folder lookup is 5.4's. No INV-DEFECT case changes behavior in Step 2.

**CHAR in front of 2.4.** Every characterization test whose subject reaches a function 2.4 rewrites, and what stands in front of it. CHAR stays green through the adapter alone.

| Rewritten function | Adapter in front | CHAR tests |
|---|---|---|
| `get_size` | `patch_image_size` (no rebind) | `test_u02_get_scaled_size[*]` 2; `test_d01_mode_fn[smart]`; `test_d02_smart_far_ratio_blur`, `_get_size_error_zoom`, `_spanned`, `_tiny_image_tiles`; `test_i02_clock_argv`; `test_i09_apply_clock`; `test_w14_image_ok[exception]`, `[size_cache_vs_get_size]` (11) |
| `read_metadata` | `patch_metadata` (no rebind) | `test_c01_dispatch_show_meta`; `test_c06_meta_read_raises`; `test_w07_set_wallpaper[at_front,cap_1000,truncate,unseen_removed]`; `test_w08_change_wallpaper[album_next,keep_quote,prepared,random_fallback,unseen_draw]`; `test_w14_image_ok[safe_mode]`; `test_w16_to_favorites[copy,move]` (14) |
| `get_rating` | `patch_rating` (no rebind) | `test_w14_image_ok[min_rating]` |
| `gtk_to_fcmatch_font` | `patch_fonts` gtk half (no rebind) | `test_i02_clock_argv`, `test_i03_replace_clock_filter_fonts`, `test_i09_apply_clock` |
| `get_primary_display_size`, `get_multimonitor_display_size` | `patch_display_size` → **REBIND** to FakePlatform geometry; delegates run | 21 / 4 as the rebinding table (MEASURED) |
| `is_image` format gate | `patch_pixbuf_formats` → **REBIND** to `_IMAGE_FORMATS` | `test_u03_is_image_*` 4 |
| `is_image` extension path (unchanged logic, no adapter) | none: real function | `test_u04_get_local_name_long_name_trimmed`, `_no_ensure_image`; `test_w08_change_wallpaper[random_fallback]` (`select_random_images`, `VarietyWindow.py:1602`) |
| `get_xdg_pictures_folder` | `patch_pictures_folder` → **REBIND** to FakePlatform pictures | `test_i08_copyto_default`; every `make_options`/`make_engine_subject` caller |
| `read/write_metadata` backend, `set_rating`, `get_thumbnail_data`, `get_file_icon_name`, `superuser_exec` | — | none (no CHAR test reaches them; the stub would have failed it) |

The table is the MEASURED reach set (S11 CR-2: scratch tracer `cr_scratch/step2_logs/probes/s11_cr2/`, one CHAR run, 266 passed, `S11_cr2_reach.json`), corrected at S12: the DERIVED list over-listed `d01` (11 → `[smart]` for `get_size`), `w06`, `i02_clock_disabled`, `u06` (reach none of the 13) and omitted `w08[random_fallback]`. The 2.4b suite review re-runs the tracer after the 2.4b REBINDs and compares.

`tests/core/test_metadata.py` (rule 6) — 2.4a if split:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| MD-01 | read embedded metadata | tmp copy of `test.jpg`, no sidecar → the 12-key dict of upstream `test_metadata` (`TestUtil.py:31-48`), `description` a `str` | 1 | node | MEASURED 2026-12-02; LangAlt unwrap ER-2 §0 P-1 | RED-B: `GiStubCalled` (`VarietyMetadata`, `Util.py:534`) |
| MD-02 | write/read round trip | `write_metadata(copy, info)` True; read returns `info` | 1 | node | MEASURED ER-2 §0 P-1: full upstream field set incl. Cyrillic, 21/22 equal, the 22nd (`Xmp.dc.description`) equal after unwrap | RED-B |
| MD-03 | write into a JPEG without the `variety` namespace | Pillow-made 8×8 JPEG with no XMP; all 12 fields read back | 1 | node | MEASURED ER-2 §0 P-1b: unregistered write raises `RuntimeError "No namespace info available for XMP prefix 'variety'"`; `test.jpg` already declares the namespace, so MD-02 cannot catch a missing `registerNs` | RED-B |
| MD-04 | non-ASCII path | copy under `tmp_path/тест/`; MD-02 round trip passes | 1 | node | MEASURED 2026-12-02 (`pyexiv2.Image` errno 2) | RED-B |
| MD-05 | fallback read | `fake_image.jpg` copy with a sidecar → sidecar dict; without → `None` | 2 | node | `Util.py:585-592` | RED-B |
| MD-06 | fallback write | `test.svg` copy: `write_metadata` True and writes `<copy>.metadata.json` in `tmp_path`; read returns it | 1 | node | MEASURED ER-2 §0 P-2: `ImageData(svg bytes)` raises `RuntimeError('The memory contains data of an unknown image type')` → upstream `except Exception` → sidecar | RED-B |
| MD-07 | rating | `test_read_write_rating` sequence (None, 4, -1, 0, None); `set_rating(None)` clears `Xmp.xmp.Rating`, `Exif.Image.Rating`, `Exif.Image.RatingPercent`; [range] −10 → `ValueError` and file bytes unchanged; precedence `Xmp.xmp.Rating` > `Exif.Image.Rating` > `RatingPercent // 25 + 1`, returned as `int` | 4 | node | `Util.py:595-628` | RED-B; **[range] INV** (S12): upstream raises at `Util.py:597-598` before any backend call; the case pins that the range check stays ahead of the file open through the rewrite |
| MD-08 | delegates keep signatures | `inspect.signature` of the 4 metadata functions == upstream literals | 1 | node | NR-6 | **INV**. Known-bad `step2_4a.diff` |
| MD-09 | concurrent reads | 8 threads × 20 reads of one copy → identical dicts, no exception | 1 | node | MEASURED ER-2 §0 P-3 (8×20×3 identical, 0 exceptions). No module lock (GIL release inside exiv2 UNVERIFIED; the result stands either way) | RED-B |
| MD-10 | write onto a target open elsewhere (UNV-4) | [core] target held by `open(target, "rb")` in the test: `core.metadata.write(target, info)` returns False, logs, target bytes unchanged, no other file left in the directory; [util] same setup through `Util.write_metadata` → upstream fallback: returns True, sidecar written in `tmp_path` | 2 | node | MEASURED ER-2 §0 P-4 | RED-B |
| MD-12 | `description` `None` vs `""` on write (S16) | tmp copy of `test.jpg` (COM and the four tag targets hold `проба2 проба2`). [none] `Util.write_metadata(copy, {"description": None})` True, no sidecar; after, by read-only `ImageData`: `read_comment()` `""`; `ImageDescription`, `UserComment`, `Caption` `проба2 проба2`; `Xmp.dc.description` x-default `проба2 проба2`; `read_metadata(copy)["description"] == "проба2 проба2"`. [empty] `{"description": ""}` True; COM `""`; the four tag targets absent; `read_metadata(copy)["description"] is None` | 2 | node | VERIFIED S16 (gexiv2 `clear_comment`, `set_comment`, save path) | [none] RED-B at `3e07001` (reads `None`: the five were deleted); [empty] **INV** at `3e07001` |
| MD-11 | description read order (CR-1, S12) | tmp copy of `test.jpg`, set up with pyexiv2: COM cleared, `ImageDescription` `d1`, `UserComment` `d2`, `Caption` `d4`, `Xmp.dc.description` `d5`; `Util.read_metadata(copy)["description"]` after each step: as set → `d1`; `ImageDescription` deleted → `d2`; `UserComment` deleted → `d4`; `Caption` deleted → `d5`; COM set to `c0` → `c0`. Expected `["d1", "d2", "d4", "d5", "c0"]`, each a `str` | 1 | node | VERIFIED GExiv2 `get_comment` order (contract paragraph) | RED-B |

`tests/core/test_image_size.py`:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| IS-01 | `get_size` | `test.jpg` → (32, 32) | 1 | node | MEASURED (Pillow 13.0.0) | RED-B: `GiStubCalled` (`Util.py:631`) |
| IS-02 | non-image | `fake_image.jpg` raises | 1 | node | `TestUtil.py` `test_get_size` | RED-B |
| IS-03 | `is_image(check_contents=True)` | `test.jpg` True; `fake_image.jpg` False | 2 | node | `Util.py:406-408` | RED-B |
| IS-04 | format gate | `.webp`, `.avif` accepted (MEASURED `features.check`: True, True); with `_IMAGE_FORMATS` emptied (monkeypatch), both rejected | 2 | node | `Util.py:393-399` | RED-B |
| IS-05 | SVG and JXL under Pillow (O-8) | `get_size(test.svg)` raises; `is_image("x.svg")` True; `is_image(test.svg, check_contents=True)` False; `.jxl` contents check False | 1 | node | MEASURED: Pillow 13.0.0 registers no `.svg`, no `.jxl`; behavior change vs GdkPixbuf, accepted (Manager O-8; DD-3 row) | RED-B |
| IS-06 | `get_thumbnail_data` | `(test.jpg, 16, 16)` → JPEG bytes decoding to ≤ 16×16 | 1 | node | `Util.py:869-871` | RED-B |

`tests/core/test_fontspec.py` (`variety/core/fontspec.py`; SE F-11):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| F-01 | parse a default | `"Serif 70"` → family Serif, size 70, normal weight and style | 1 | node | `variety.conf:137-138, :191` | RED-B: module missing |
| F-02 | style words | `"Bitstream Charter Bold Italic 10"` → family "Bitstream Charter", bold, italic, 10 | 1 | node | `TestUtil.py` `test_gtk_to_fcmatch_font` | RED-B |
| F-03 | round trip | `format(parse(s)) == s` for "Serif 70", "Serif 30", "Bitstream Charter Bold Italic 10", "Sans Bold 12" | 4 | node | gameplan 2.4 zero (widened: the defaults are 2 distinct strings) | RED-B |
| F-04 | generic family map | Serif → Times New Roman; Sans → Segoe UI; Monospace → Consolas; Arial → Arial | 4 | node | gameplan 2.4 | RED-B |
| F-05 | upstream compatibility | `Util.gtk_to_fcmatch_font("Bitstream Charter Bold Italic 10") == ("Bitstream Charter:Bold:Italic:10", "10")` | 1 | node | `Util.py:775-780` | RED-B: `GiStubCalled` (`Pango.FontDescription`) |
| F-06 | weight word "Regular", no size | `parse("Monospace Regular")` → family Monospace, normal weight, size `None`; `format` → `"Monospace"` (default weight omitted; parse is case-insensitive for style words, so `"monospace regular"` (`variety.conf:214`) parses the same) | 1 | node | VERIFIED 2026-12-03 (docs.gtk.org, `pango_font_description_from_string`): the grammar is `[FAMILY-LIST] [STYLE-OPTIONS] [SIZE] …`, "Regular" is a weight word, a missing size is 0. Pango's docs do not state what `to_string` omits; fontspec's format is its own contract (no Pango at run time) | RED-B |
| F-07 | malformed | `""` → `ValueError` | 1 | node | — | RED-B |

`tests/core/test_display_delegate.py`:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| DD-01 | primary, physical | Fake primary 2560×1440, scale 1.5 → `get_primary_display_size()` == (2560, 1440) | 1 | node | gameplan 2.4 known-bad | RED-B: `GiStubCalled` (`Gdk.Display`) |
| DD-02 | primary, unscaled | scale 2.0 → `hidpi_scaled=False` → (1280, 720) | 1 | node | `Util.py:638-650` (logical × scale = physical) | RED-B |
| DD-03 | virtual | virtual 4480×1440 → `get_multimonitor_display_size()` == (4480, 1440) | 1 | node | `Util.py:652-655` | RED-B |
| DD-04 | signatures | `inspect.signature` of both == upstream | 1 | node | NR-6 | **INV**. Known-bad `step2_4.diff` hunk 4 |

`tests/core/test_util_degi.py`:

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| UG-01 | Util is gi-free | AST of `variety/Util.py`, function bodies included: no `gi` import | 1 | node | gameplan 2.4 zero | RED-B: `Util.py:44, :58` |
| UG-02 | known-bad | fixture with `from gi.repository import Gdk` → UG-01's checker fires | 1 | node | gameplan 2.4 known-bad | RED-B |
| UG-03 | pictures folder | `get_xdg_pictures_folder()` == `get_platform().known_folders()["pictures"]` | 1 | node | survey M18; DELTAS U-2 | RED-B: `GiStubCalled` swallowed by `:849`'s bare `except`, failed by rule 2 |
| UG-04 | icon name | `get_file_icon_name(any)` → `"folder"` | 1 | node | O-7 | RED-B: `GiStubCalled` |
| UG-05 | pkexec guarded | on `win32`, `superuser_exec(...)` raises `PlatformUnsupported`; patched `subprocess.check_call` never called | 1 | node | survey M13 | RED-B |
| UG-06 | `import variety.Util` without the stub | `py -I` subprocess, no conftest: exit 0; no `gi` in `sys.modules` | 1 | subprocess | DR-2 | RED-B |

`tests/harness/test_class_markers.py` (SE N-2; the rewrite is the first edit to an upstream test file):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| HX-01 | known-bad: class conflict | pytester: upstream-named file `tests/TestFake.py` whose test carries `@pytest.mark.network` in source, mapped `posix_path` → collection fails (`UsageError` naming the node id); same with map `offline` → fails | 2 | inner outcome | SE N-2; gameplan 2.4 | RED-B: plugin applies the map and ignores the source marker |

HX-02 is not a separate row: H-12's zero (`check_class_map` on the real map) already proves the real tree has no conflict once HX-01's rule exists. HX-01 counts 2.

**Upstream tests (`U_2.4` = 7).** The 7 `gi_real` rows in `tests/upstream_classes.csv` (MEASURED) are rewritten in `tests/TestUtil.py` and reclassed `offline`: `test_metadata` and `test_read_write_rating` on `tmp_path` copies (rule 7; `test.svg` copied with its sidecar); `test_get_file_icon_name` → `"folder"`; `test_get_xdg_pictures_folder` → FakePlatform pictures; `test_gtk_to_fcmatch_font`, `test_get_size`, `test_is_image` keep their bodies and the cwd `setUpClass` sets. Each goes red at the starting HEAD (strict xfail with `raises=HarnessViolation` cannot XPASS: the stub raises) and green after. If 2.4 splits, 2.4a rewrites and reclasses `test_metadata` and `test_read_write_rating` only; `gi_real` leaves the code base in 2.4b.

**Harness amendments at 2.4 (2.4b if split)**, restated from the tagged harness (EF `f495f65` moved the stub proofs to `tests/harness/fixtures/gi_consumer.py`): H-02 and H-03 read the fixture consumer, not `Util`: **no change**. H-10 `marker_set` derives from `class_map.CLASSES`: drop `gi_real` from `CLASSES` and `pytest.ini`; case count unchanged. H-11: inner map retargets to `posix_path`; `xpass_strict_fails` and `stub_raise_xfails` stand; `other_failure_fails` is deleted (`H_2.4` = 1). H-12 `unknown_class` uses `"sometimes"`: **no change** (the draft's H-12 edit was wrong). `tests/_harness/plugin.py` loses its `gi_real` branch (:167-170) and gains HX-01's rule.

**REBIND (2.4; 2.4b if split).** `patch_display_size`, `patch_pixbuf_formats`, `patch_pictures_folder` per the rebinding table. Retargeted hunks, `tests/mutations/phase1/step2_4.diff`:
- hunk 1: the `Util.get_primary_display_size` delegate returns `(h, w)` → `test_u02_get_scaled_size[taller]`, `[wider]`, `test_d01_mode_fn[zoom]`, `[fill-with-black]`, `[fill-with-blur]`, `test_i01_argv` fail (DERIVED; the red run records the full set, which must contain these).
- hunk 2: `is_image` drops the `.webp` gate → `test_u03_is_image_webp_avif_without_formats` fails.
- hunk 3: the `get_xdg_pictures_folder` delegate reads `known_folders()["cache"]` → `test_i08_copyto_default` fails.
- hunk 4: a parameter added to `Util.get_rating` and `Util.get_primary_display_size` → MD-08, DD-04 fail. Split (S10): the `get_rating` half is `tests/mutations/phase1/step2_4a.diff` (one hunk → MD-08); hunks 1-3 and the `get_primary_display_size` half (→ DD-04) are `step2_4b.diff` hunks 1-4.
- Pillow/pyexiv2 controls (not diff hunks; each a test-local monkeypatch or scratch module): **K-MD1** tmp copy with the upstream sidecar and `core.metadata`'s open function raising `RuntimeError` → `read_metadata` returns the 11-key sidecar dict → MD-01's assertion fails (proves MD-01 reads embedded data). **K-MD2** `core.metadata` switched to `pyexiv2.Image(path)` (scratch copy) → MD-04 fails `RuntimeError … errno = 2`. **K-MD3** rating precedence swapped on a copy with both keys → MD-07[precedence] fails. **K-MD4** `registerNs` removed (scratch copy) in a fresh `py -I` subprocess (registration is process-global, so an in-process run is contaminated) → MD-03 fails `RuntimeError "No namespace info…"`. **K-MD5** temp-file cleanup removed (scratch copy) → MD-10[core] fails on the leftover file. **K-MD6** LangAlt unwrap removed → MD-11 fails at step 4 (`{'lang="x-default"': 'd5'} != 'd5'`; retargeted S16: MD-01 reaches COM first and cannot see the unwrap, MEASURED ER-2 §4a K-MD6). **K-MD7** (S12) `COMMENT_READ_ORDER` reversed (monkeypatch) → MD-11 fails. **K-MD8** (S16) `description: None` routed to the delete-five path (scratch copy) → MD-12[none] fails.
**Mutation parity (2.4).** Expected (DERIVED): `step1_3.diff` applies with offsets (its `Util.py` hunk sits in `compute_trimmed_offsets`, :756, which 2.4 does not edit) and fires 49 (all of CHAR), now with `test_d01_mode_fn[smart]` and `test_d02_smart_spanned` reaching geometry through FakePlatform; `step1_4b.diff` 13; `step2_2b_step1_4a.diff` 8.
**Check:** 2.4a: `py -m pytest tests\core\test_metadata.py tests\TestUtil.py`; CORE `--min-passed 466` (467 exits 1); `[2.4a] fix` (S16) same selection, CORE `--min-passed 477` (478 exits 1); CHAR; parity. 2.4b: `py -m pytest tests\core\test_metadata.py tests\core\test_image_size.py tests\core\test_fontspec.py tests\core\test_display_delegate.py tests\core\test_util_degi.py tests\harness\test_class_markers.py tests\TestUtil.py`; CORE `--min-passed 514` (515 exits 1); CHAR; parity.
**Zero:** UG-01 → 0 gi imports; F-03 identity; MD-01 reads the embedded dict from a sidecar-free copy.
**Known-bad:** hunks 1-4; K-MD1..K-MD8; UG-02; DD-01 with a delegate that ignores the Fake (2560×1440) → fails; HX-01.
**Split: CALLED (S10).** Pre-declared point (SE N-5). Trigger met: ER-2 §3-red DERIVED **1,611** > 1,500 (48 cases × 13.1 lines/case MEASURED from 2.3, plus §0's other terms). Commits `[2.4a]`, `[2.4b]`; each half has its own red stage, suite review, implementation and review.

| | TP-2.4a metadata | TP-2.4b the rest |
|---|---|---|
| Rows | MD-01..MD-12 (`tests/core/test_metadata.py`) | IS-01..IS-06, F-01..F-07, DD-01..DD-04, UG-01..UG-06, HX-01 |
| `N` | **18** (MD 1+1+1+1+2+1+4+1+1+2+1+2; S12 MD-11; S16 MD-12 ×2 in `[2.4a] fix`) | **33** (IS 8, F 13, DD 4, UG 6, HX 2) |
| Upstream (`U`) | **2**: `test_metadata`, `test_read_write_rating` rewritten on `tmp_path` copies, reclassed `offline` in `tests/upstream_classes.csv` | **5**: `test_get_file_icon_name`, `test_get_xdg_pictures_folder`, `test_gtk_to_fcmatch_font`, `test_get_size`, `test_is_image` |
| Harness (`H`) | 0 | **−1** (H-11 `other_failure_fails`); H-10/H-11 edits, `plugin.py` `gi_real` branch out, HX-01 rule in; `gi_real` leaves `pytest.ini`, `class_map.CLASSES`, the CSV |
| Production | `variety/core/metadata.py`; `Util.read_metadata`, `write_metadata`, `get_rating`, `set_rating` delegates | `get_size`, `is_image`, `_IMAGE_FORMATS`, `get_thumbnail_data`, `gtk_to_fcmatch_font` → `core/fontspec.py`, display delegates, `get_xdg_pictures_folder`, `get_file_icon_name`, `superuser_exec`; last gi import out of `Util.py` (UG-01) |
| Known-bad | `step2_4a.diff` (→ MD-08); K-MD1..K-MD8 | `step2_4b.diff` hunks 1-4; UG-02; DD-01 Fake-ignoring delegate; HX-01 |
| REBIND | none (`patch_metadata`, `patch_rating` keep their names) | `patch_display_size`, `patch_pixbuf_formats`, `patch_pictures_folder` |
| Open items | CR-1 **ruled S12** (MD-11); CR-2 **ruled S12** (table corrected); S16 review: FIX-J (`description: None`), MD-12 | CR-2 rows for the 2.4b functions re-checked at the 2.4b suite review |
| Parity | yes (`Util.py` edited): 49 / 8 / 13 | yes: 49 / 8 / 13 |
| Floor | `[2.4a]` 448 + 16 + 2 = **466** (467 exits 1, MEASURED); `[2.4a] fix` (S16, after `[2.3] fix` 475) 475 + 2 = **477** (478 exits 1) | 477 + 33 + 5 − 1 = **514** (515 exits 1) |
| Size (DERIVED, ER-2 §3-red) | ~700 | ~910 |

`gi_real` stays a live marker on the 5 remaining rows through `[2.4a]`; the 2.4a selection includes `tests\TestUtil.py`, where those 5 stay strict xfail.
**Count:** 51 new (2.4a 18 + 2.4b 33; S16 MD-12 +2) + 7 rewritten upstream (2 + 5) − 1 harness (2.4b) (gameplan ~28): MD-03..MD-10 for the sidecar trap, namespace registration, the non-ASCII path, the write fallback and the open-target replace; IS-04/05 for the Pillow format change; F-04/06/07; UG-03..06 for the four other gi exits; HX-01 for SE N-2.
**Fixed later:** `N_2.4`, `U_2.4` (2.4 review); `H_2.4` (2.4 suite review).

**Declared API, `variety.core.metadata` (frozen at S12).** `read(path) -> dict` (keys only when present, as upstream `read_metadata` builds them, except `description`, always present and `None` when no target holds text, as upstream `info["description"] = m.get_comment()` (S16); each of the Exif, IPTC, XMP and COM sections is read under its own `except`, and a section that fails to decode reads as empty (S16, accepted; delta below); raises on any backend failure, `Util.read_metadata` then falls back to the sidecar); `write(path, info) -> bool` (False with an ERROR log and the temp file removed on any failure; never raises; `Util.write_metadata` falls back to the sidecar on False; a plain `Xmp.variety.*` value that is not a `str` fails the write (False → sidecar), as upstream: PyGObject `pyg_utf8_from_py` raises `TypeError "Must be string"` for a non-`str` and passes `None` as NULL, which GExiv2 `set_tag_string` hands to the Exiv2 setter unchecked (upstream `None` outcome UNVERIFIED; the sidecar is the safe reading) (S16); the temp file takes the target's mode by `shutil.copymode` before `os.replace` (S16)); `get_rating(path) -> int | None` and `set_rating(path, rating)` raise on backend failure, as upstream (no sidecar for ratings); the −1..5 range check runs before any file open (MD-07[range]); `_open(path) -> pyexiv2.ImageData`, the one bytes → `ImageData` point (K-MD1), caller closes; `COMMENT_READ_ORDER` (MD-11, K-MD7). `registerNs` once at import; no module lock (MD-09). An addition needs an SWE ruling.

**Delta recorded at S16 (not fixed in Step 2; no INV-DEFECT behavior changes here).** pyexiv2 decodes a whole section with one `encoding` (`convert._parse_value`, `bytes.decode`), so one non-UTF-8 tag (a Latin-1 Exif `Artist` or IPTC `Caption` from older cameras and press photos) empties its section in `read`, `get_rating` and `write`'s creator check; upstream lost only the tags PyGObject could not decode, and read only the tags it names. Visible effects: an Exif-only rating reads `None`; the description falls through to the next section; `Xmp.dc.creator` can be overwritten when the XMP section fails. Candidate DELTAS row for the Step 4 open (per-tag decode with a Latin-1 fallback).

**Log lines on a backend write failure (S16, accepted).** `core.metadata.write` logs one ERROR with traceback; `Util.write_metadata` adds one WARNING naming the sidecar fallback. Upstream logged one ERROR with traceback (`logger.exception`). The ERROR count per failure is unchanged; MD-10 asserts the ERROR.

**`step2_4a.diff` (S12).** Written against the red-stage `Util.py`; its context line disappears at implementation. Regenerated then against the delegate: same edit (`get_rating(filename)` → `get_rating(filename, default=None)`), one hunk; fired by protocol at implementation (`apply --check`, 2.4a check selection: only MD-08 fails; reversed; snapshots equal); the regenerated file replaces the red-stage one in `[2.4a]`. The red-stage firing (`S11_24a_mut.log`) stays as red evidence.

---

## TP-3.1 DR-2c: engine extraction (`variety/core/engine.py`) — DRAFT

Step 3 open confirms or amends this section (split shape, counting rule O-1, G-9..G-11).

`VarietyEngine(options, scheduler, ui_port, platform)` implements `EngineFacade`. Moves follow `tests/core/method_allocation.csv`; VarietyWindow keeps one-line forwarders. Engine tests use the `scheduler`/`ui` fixtures and FakePlatform; thread-loop tests use `ThreadScheduler` started per test and stopped in teardown.

**Split.** MEASURED 2026-12-02 (AST spans at 07dab4c, decorators included): 3.1a group (state, queues, selection, threads, `reload_config`, `change_wallpaper`, `do_set_wp`, `find_images`, quotes stepping; 46 methods) **902** lines; 3.1b group (downloads, history, favorites ops, `move_or_copy_file`, `delete_files_of_source`; 26 methods) **447**. Grouping DERIVED from survey §4 group 1.

`tests/core/test_engine_state.py` (3.1a):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| E-01 | constructor | `inspect.signature(VarietyEngine)` parameters == (options, scheduler, ui_port, platform) | 1 | node | gameplan 3.1 | RED-B: module missing |
| E-02 | facade conformance | every `EngineFacade` member exists on `VarietyEngine` with a compatible signature | 1 | node | gameplan 3.1 | RED-B |
| E-03 | delegation, 3.1a rows | each CSV row `core/engine` / `3.1a`: the VarietyWindow method body (AST at HEAD) forwards to `self.engine.<m>` | 1 | node + row list | CSV | RED-B |
| E-04 | thread rule in the loops | `regular_change_thread`, `prepare_thread`, `clock_thread_method` each run one iteration under ThreadScheduler with ThreadCheckingUIPort: 0 `thread` violations; each makes ≥ 1 UIPort call | 3 | violation log | SE F-7 | RED-B |
| E-05 | known-bad | `VarietyEngine` subclass calling `ui_port.notify` from its worker → `ThreadRuleViolation`, reported failed (pytester) | 1 | inner outcome | SE F-7 | RED-B |
| E-06 | shutdown | `engine.stop()` joins every thread it started within 5 s; `threading.enumerate()` equal before start and after stop; order (S14, W2-SE N-6): `engine.stop()` returns before `scheduler.stop()` is called, and no `SchedulerStopped` is logged | 1 | node | W2-SE N-6 | RED-B |
| E-07 | no global window | AST over `variety/core/**`: no `get_instance`, no `VarietyWindow` name; `engine.py` scanned | 1 | node | SE B-2 | RED-B |
| E-16 | no process globals in core (S14) | AST over `variety/core/**` except `scheduler.py`: no call to `current`, `current_scheduler`, `set_current`, `get_platform`, no `on_owner` decorator or name; [planted] `variety/core/_bad_global.py` with `current_scheduler().call_soon(f)` (created and deleted by the test) → flagged | 2 | node | W2-SE F-1 | RED-B: `engine.py` missing; at 3.1a the 13 `current_scheduler()` sites become `self.scheduler.*`, the 3 `@on_owner` explicit `self.scheduler.call_soon` |
| E-17 | one Scheduler, one Platform under the adapter (S14) | `make_engine_subject()` → `engine.platform is get_platform()`; `engine.scheduler.call_soon(f)` lands in the `sync_timers` log (adapter passes a Scheduler that forwards to `current()`) | 1 | node | W2-SE F-1 | RED-B |
| E-18 | facade thread partition (S14) | [partition] `variety.core.facade.ANY_THREAD` == the 17 names of the S14 ruling and ⊆ `EngineFacade` members; [any_thread] `thread_checked(facade_fake, any_thread=ANY_THREAD)`: each any-thread member read/called from a worker → 0 violations, an owner-only member from the same worker → 1; [quotes] `QuotesEngine` iteration under ThreadScheduler: `quote` written and `refresh_texts` run on the owner via `engine.scheduler.call_soon`, 0 violations | 3 | node / violation log | W2-SE F-3; `QuotesEngine.py:190-191, :212-213` | RED-B |
| E-08 | `reload_config` | options change that `should_clear_prepared` flags → prepared cleared and `UIPort.refresh_tray` once on the owner; unchanged → neither | 2 | recorder | `VarietyWindow.py:549-590` | RED-B |

`tests/core/test_engine_downloads.py` (3.1b):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| E-09 | delegation, 3.1b rows | as E-03 for `3.1b` | 1 | node | CSV | RED-B |
| E-10 | download path | fake downloader → `register_downloaded_file` → `UIPort.thumbs_add("downloads", file)` on the owner (S14, W2-SE N-1: no `refresh_thumbs_downloads` member) | 1 | recorder | CSV | RED-B |
| E-11 | thread rule in `download_thread` | one iteration, 0 violations, ≥ 1 UIPort call | 1 | violation log | SE F-7 | RED-B |
| E-12 | favorites ops refresh | `copy_to_favorites`, `move_to_favorites` → UI refresh via the scheduler, owner thread | 1 | recorder | `:2145-2184` | RED-B |
| E-13 | history | `save_history` then `load_history` → same `used`/`position` | 1 | node | `:2849-2897` | RED-B |
| E-14 | copy/move failure | `move_or_copy_file` failing → `UIPort.alert` once; no `Gtk` reached | 1 | recorder | `:2068`; SE F-9 | RED-B |
| E-15 | set path | `do_set_wp` → `platform.set_wallpaper` once with (path, mode, auto, original, script = `options.set_wallpaper_script`); `auto` map (S14, W2-SE N-4; upstream :2786-2790): [manual] `auto_changed` False → `"manual"`; [auto] automatic + `RefreshLevel.ALL` → `"auto"`; [refresh] automatic, other level → `"refresh"` | 3 | call log | O-3; W2-SE F-2, N-4 | RED-B |

**REBIND (3.1).** `make_engine_subject` → `_Subject(VarietyEngine)` with fakes (strict `__getattr__` kept), built with `get_platform()` and a Scheduler that forwards to `current()` (E-17; S14, W2-SE F-1), so `sync_timers` and `patch_display_size` stay single-site; `ui` → recording ThreadCheckingUIPort; `make_options`, `make_quotes_engine`, `record_engine`, `seed_engine_random`, `patch_time`, `REFRESH_LEVEL` → engine module. Retargeted hunks: `step3_1a.diff` = `step1_4a` hunks 1-3 at their `core/engine.py` lines → W-07[truncate], W-13[landscape], W-14[dark], W-14[dark-boundary] fail; `step3_1b.diff` = `step1_4a` hunk 4 → W-15[unknown] and `test_w15_folder_match_defect[*]` fail; `step1_3`'s `QuotesEngine` hunk if `QuotesEngine` construction moves → Q-01.
**Check:** 3.1a `py -m pytest tests\core\test_engine_state.py`; 3.1b `py -m pytest tests\core\test_engine_downloads.py`; each then CORE at its floor, CHAR, parity.
**Zero:** IG-01 over `variety/core/` → 0; E-04, E-11 with 0 violations. **Known-bad:** IG-02; E-05; the retargeted diffs.
**Count:** 26 (17 + 9; S14 +8: E-15 +2, E-16 2, E-17 1, E-18 3). **Threading (S14, W2-SE F-3).** `EngineFacade` any-thread members: the 10 attributes, `size_ok`, `show_notification`, `get_source`, `get_folder_of_source`, `determine_favorites_operation`, `get_actual_copyto_folder`, `get_display_modes`; the other 33 are owner-only. `QuotesEngine` receives `VarietyEngine`, not the facade. `tests/_harness/threadcheck.py` `thread_checked(obj, scheduler, *, any_thread=())`; facade docstring states the list; lands in `[3.1a]` with E-18. **Size flag (O-1, Step 3 open):** twice-counted 3.1a ≈ 2,190 (over), 3.1b ≈ 1,090; once-counted 1,290 / 640.

---

## TP-3.2 DR-2d: imaging pipeline and command surface — DRAFT

`variety/core/imaging.py` takes magick from `tool_path("magick")`, subprocess flags from `subprocess_kwargs()`, font files from `find_font_file`. `variety/core/commands.py`: `query(argv) -> str` (thread-safe, read-only: `--get`, `--meta`) and `dispatch(argv, initial_run)` (mutations through the Scheduler with upstream's 1 ms / 3 s / 5 s). Wallpaper, trash, open, autostart, edit go through Platform; slideshow via `tool_path("variety-slideshow")` + `capabilities().slideshow`.

**Split (Step 3 open rules it, G-9).** MEASURED spans at 07dab4c: imaging 15 methods, 262 lines; command group 262; platform-routed methods 282. 3.2a imaging; 3.2b commands and platform routing.

`tests/core/test_imaging.py` (3.2a):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| IM-01 | magick location | Fake `tool_path("magick")` = `X:\m\magick.exe` → argv[0] of the filter command | 1 | recorder | DR-13; SE F-6 | RED-B: module missing |
| IM-02 | no console flash | Fake `subprocess_kwargs()` = `{"creationflags": 0x1234}` on each magick call kind: filters, clock, display mode, auto-rotate | 4 | recorder | survey §11 (`:1387, :1413, :1454, :1493`) | RED-B |
| IM-03 | clock fonts | `find_font_file` mapped → path in the clock cmd; unmapped → clock cmd `None`, no subprocess | 2 | recorder | survey M10 | RED-B |

`tests/TestVarietyWindow.py` imports `variety.core.imaging` (principle 6); its 1 test keeps its body.

`tests/core/test_commands.py` (3.2b):

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| CM-01 | `query` | `["--get"]` → current path; `["--meta"]` → JSON of the patched metadata; `["--next"]` → `""`, state unchanged, queue empty | 3 | node | SE F-1; `:2556-2563` | RED-B: module missing |
| CM-02 | `query` off-thread | from a `threading.Thread` → result, 0 violations, 0 UIPort calls | 1 | violation log | SE F-1 | RED-B |
| CM-03 | `dispatch` off-thread | returns at once; nothing ran; after `advance`, actions ran on the owner | 1 | recorder | SE F-1 | RED-B |
| CM-04 | CLI platform-bound | `--set f`, `--next`, `--previous`, `--fast-forward` → one `set_wallpaper`; `--trash` → one `trash` (after drain) | 5 | call log | gameplan 3.2 | RED-B |
| CM-05 | non-CLI platform-bound | `open_folder`, `open_file` → `open_path`; `create_autostart_entry` → `set_autostart(True, <profile path>)` (S14); `edit_prefs_file` → `edit_file`; `move_to_trash` → `trash`; `on_start_slideshow` → `tool_path("variety-slideshow")` consulted, nothing run when `None` | 6 | call log | gameplan 3.2; O-4 | RED-B |
| CM-06 | signatures | `query(argv) -> str`, `dispatch(argv, initial_run)` | 1 | node | SE F-1 | RED-B |
| CM-07 | pipe-thread sequence (5.1) | foreign thread: `query`, `dispatch`, reply → reply equals `query`'s result; mutations later on the owner | 1 | recorder | SE F-1 | RED-B |
| CM-08 | `edit_file` blocks; reload after (S14) | FakePlatform `edit_file` replaced on the instance by a stand-in that records its thread and waits on an `Event`: `edit_prefs_file` → stand-in runs off the owner thread; `reload_config` not called while it waits; after `set()` and `advance` → `reload_config` once on the owner, after `edit_file` in the call log | 1 | recorder | W2-SE F-4; upstream `VarietyWindow.py:2445-2461` (`subprocess.call` then `reload_config`) | RED-B |

**REBIND (3.2).** `dispatch` → `commands.dispatch`/`query` with the sync scheduler and FakePlatform, mapping recorded calls back to the handler names C-rows assert; `patch_subprocess` → FakePlatform `run_hook` + magick runner recorder; `patch_magick` → Fake `tool_path`; `patch_colors` → imaging module; `patch_fonts` file half → Fake `find_font_file`; `patch_executable` → Fake `resolve_hook`; `display_modes`, `set_display_modes` → imaging. Retargeted hunks `step3_2a.diff`, `step3_2b.diff` = `step1_4b` hunks 1-4 at the new locations → the 13 tests of `S8m_mut_4b_set.txt`.
**Risk (G-6).** WP-01..WP-06 freeze upstream semantics (script instead of gsettings; WP-04 no-op when not executable and `gsettings` None; WP-05 errors swallowed). The Design Note runs the hook then the backend unless rc 3. The 3.2b suite review rules the adapter mapping (FakePlatform "no backend" switch from `gsettings = None`) or logs a CHAR ruling in Process Learning.
**INV-DEFECT carried.** I-04 freezes `get_magick_cmd` falling back to `"convert"`; this host has `C:\Windows\System32\convert.exe` (MEASURED 2026-12-02). Kept until 6.1 (DELTAS D-14b-1).
**Check:** 3.2a `py -m pytest tests\core\test_imaging.py tests\TestVarietyWindow.py`; 3.2b `py -m pytest tests\core\test_commands.py`; each then CORE, CHAR, parity.
**Zero:** unchanged `commands.py` → each platform-bound command recorded once. **Known-bad:** one platform branch deleted in a scratch copy → CM-04/CM-05 fail; the retargeted diffs.
**Count:** 26 (7 + 19; S14 CM-08 +1). **Size flag:** unsplit ≈ 2,000 twice-counted.

---

## TP-3.3 AC-2, stub removal, headless host — DRAFT

| ID | What is tested | Pass criterion | Cases | Evidence | Source | Baseline |
|---|---|---|---|---|---|---|
| AG-01 | static guard, two scopes | `variety/core/**`: none of `gi`, `dbus`, `cairo`, `PySide6`, `shiboken6`, `ctypes`, `winreg`, `winrt`, `msvcrt`, `_winapi`, nor `variety.VarietyWindow`, `variety.indicator`, `variety.ThumbsManager`, `variety.ThumbsWindow`, `variety.gtk_main`, `variety_lib.Builder`; Core-boundary modules (`QuoteWriter.py`, `variety_lib/helpers.py` excluded by name until 6.2 / `show_uri` removal): the toolkit half | 2 | node | gameplan 3.3; SE F-6; G-10 | **INV** at 3.3 (IG-01 since 2.1). Known-bad AG-02 |
| AG-02 | planted modules | `variety/core/_bad.py` with `import gi`; `import winreg`; deferred `import PySide6`; `from variety import VarietyWindow` → each flagged | 4 | node | gameplan 3.3 known-bad | RED-B for `winreg`, VarietyWindow; INV for `gi`/`PySide6` |
| AG-03 | runtime guard | `py -I` subprocess imports every core module, no forbidden root in `sys.modules`; planted `importlib.import_module("gi")` → fires | 2 | subprocess | gameplan 3.3 | RED-B |
| AG-04 | `test_gi_stub_removed` | `tests/_stubs/` absent; conftest has no stub install (AST); core imports in a subprocess with no conftest; same check on a `tmp_path` tree with a planted stub → fires | 2 | node | gameplan 3.3; P-1 soundness | RED-B: `tests/_stubs/` exists |
| NL-01 | literal grep, zero | `variety/core` → 0 for `APPDATA`, `LOCALAPPDATA`, `WINDIR`, `CREATE_NO_WINDOW`, `\\.\pipe` (case-insensitive) | 1 | checker output | SE F-6 | **INV**. Known-bad NL-02 |
| NL-02 | literal grep, known-bad | one fixture line per literal (5) plus the escaped spelling `"\\\\.\\pipe\\"` → each fires | 6 | checker output | SE F-6 | RED-B |
| RQ-01 | `requirements-core.txt` | exists; ⊆ `requirements-windows.txt` names; none of pygobject, pycairo, dbus-python, `PySide6*`, `shiboken6`, `winrt*` | 1 | node | P-2 | RED-B |
| HL-01 | headless host | `py -m variety.core.headless --profile <tmp> --quit` with `VARIETY_PLATFORM=fake` exits 0 within 20 s; log names `FakePlatform`, `ThreadScheduler`; profile `tests/core/fixtures/headless.conf` (downloads off, quotes off, interval 1 day; FC-17). S14: the host logs `current() is engine.scheduler` True and `engine.platform is get_platform()` True (W2-SE F-1); shutdown order `engine.stop()` then `scheduler.stop()` (N-6); the Platform members called from start to `--quit` (FakePlatform `calls` plus a recording wrapper for the unrecorded members) are written to `cr_scratch/step3_logs/hl01_platform_members.txt`, the input to Step 4 open (W2-SE F-5) | 1 | subprocess | SE F-1; W2-SE F-1, F-5, N-6 | RED-B |
| HL-02 | no network | same run through `tests/core/fixtures/run_guarded.py` (`sys.addaudithook` on `socket.connect`/`socket.getaddrinfo` to non-loopback) → 0 events | 1 | wrapper report | P-3; UNVERIFIED (UNV-7): audit event coverage | RED-B |
| HL-03 | known-bad for HL-02 | fixture module calling `socket.getaddrinfo("example.com", 80)` → reported, no packet | 1 | wrapper report | — | RED-B |
| B-04 | adapter free of gi | AST of `_subject.py`: no `gi`, no `variety.VarietyWindow` | 1 | node | Design Notes, characterization adapter | RED-B until 3.2's rebind; INV after |

**Script check (not in the floor).** `py scripts\checks\check_clean_venv_import.py`: fresh venv from `requirements-core.txt` imports every core module → exit 0; injected `import gi` → ≠ 0; a copy listing `PySide6_Essentials` → refused. Package source O-9 (wheelhouse) asked at the Step 2 close gate.
**Stub removal.** Delete `tests/_stubs/`, `tests/harness/test_stub.py` (`H_3.3` = 7), `tests/harness/fixtures/gi_consumer.py`, the conftest stub install, IL-03 [submodule_first]'s `gi_stub.install()` line. H-05/H-06 retarget their trigger from `Gtk.Label()` to a raised `NetworkBlocked`. `tests/test_lint.py` → `pylint -E variety/core variety/platform` with its assertion restored (`test_lint.py:28-30` comments it out), moved `legacy_gtk` → `offline` (`U_3.3` = 1); known-bad: planted `variety/core/_bad_lint.py` with an undefined name. UNVERIFIED: `pylint` resolution from the venv without activation. `legacy_gtk` stays registered with 0 users (O-10).
**Check:** `py -m pytest tests\core\test_import_guard.py tests\checks\test_no_windows_literals.py tests\checks\test_requirements_core.py tests\core\test_headless.py tests\characterization\test_adapter_boundary.py`; `py scripts\checks\check_clean_venv_import.py`; CORE at `FLOOR_P1`; CHAR.
**Count:** 22. **Size:** ~1,280 (stub deletion measured at Step 3 open).

---

## Step gates

| # | Command | Pass |
|---|---|---|
| G-1 | Step 2: rerun the 2.1, 2.2a, 2.2b, 2.3, 2.4a, 2.4b checks (allocation script included) and mutation parity (3 diffs, current copies) | all pass; parity sets identical |
| G-2 | CORE `--min-passed 514`; `--min-passed 515` | exit 0; exit 1 |
| G-3 | CHAR: `py -m pytest -m characterization`; `git diff --exit-code characterization-baseline -- tests/characterization ":(exclude)tests/characterization/_subject.py"` | 266 passed; exit 0 |
| G-4 | Step 3 (Phase 1 GATE + extras): rerun 3.1-3.3 checks; CORE at `FLOOR_P1` with no stub; CHAR; `check_clean_venv_import.py` | all pass |
| G-5 | REBIND log: every adapter edit (2.2a, 2.2b, 2.4[b]; 3.x) has a Process Learning row in ER-2 and a fired retargeted hunk or parity set | 1 row per REBIND |
| G-6 | after G-1..G-3 (and G-4): `git -C variety status --porcelain --untracked-files=no` | only the sub-task's intended edits; empty at the gate |

No gate passes `--run-network`, `--run-live` or `--run-irreversible`.

---

## Open

| # | Item | Owner | Settled at |
|---|---|---|---|
| O-1 | 1,500-line counting rule for verbatim moves (once vs twice); 3.1 third part | Manager | Step 3 open |
| O-2 | 2.4 split trigger | Engineer estimate; SWE relabel | **Settled S10**: split called (1,611 DERIVED); TP-2.4a / TP-2.4b |
| DL-1 | `create_desktop_entry` deleted (S4): a `--profile` run on Windows creates no per-profile launcher and shows no "New desktop entry" notification; needs a `DELTAS.md` row | Manager | Step 4 open (`DELTAS.md` created) |
| UNV-6 | pytester inner session sees `VARIETY_PLATFORM` before the session check (PS-07) | Engineer red run | **Settled S9** (MEASURED probe, `S9_unv6_probe.log`); pytester mechanism kept (S10) |
| UNV-7 | audit-hook event coverage (HL-02); `pylint` in the venv | Engineer | Step 3 |
| CR-1 | comment-target read order in `core/metadata.py` | SWE | **Settled S12**: GExiv2 `get_comment` order (VERIFIED); MD-11, K-MD7 |
| CR-2 | CHAR reach set of the 13 rewritten `Util` functions (MEASURED) vs the "CHAR in front of 2.4" table | Engineer measures; SWE rules | **Ruled S12** (table replaced by the MEASURED set); tracer re-run at the 2.4b suite review |
| WP | WP-04/WP-05 adapter mapping vs hook precedence (G-6) | SWE | 3.2b suite review |
| O-9 | clean-venv package source (wheelhouse) | Quinn | Step 2 close gate |
| O-10 | `legacy_gtk` with 0 users | SWE | 3.3 review |
| SIG-1 | TP-3.1 gains a contract row: `VarietyEngine` member signatures equal `EngineFacade`'s (`inspect.signature`: names, kinds, defaults), and `TrayState` fields as listed in TP-2.1 or logged in ER-3 | SWE | Step 3 open (N_3.1 DRAFT +1) |
| FP-1 | FakePlatform `set_hook_result` (deferred from 2.3, S10) | SWE | 3.2b suite review (lands with its test) |
| GW-1 | `_GtkScheduler._sources` keeps a stale entry when the idle fires before `call_soon` stores its source id (S10 NOTE; frozen legacy, never run on this host) | — | 8.4 (GTK shell removed) |
| W2-F1 | One Scheduler and one Platform per process: every host builds each once, calls `set_current(s)`, passes `s` and `get_platform()` to `VarietyEngine`; core code takes both by constructor only. Rows written (S14): TP-3.1 E-16 (AST, 2), E-17 (adapter identity, 1), REBIND paragraph; TP-3.3 HL-01 identity log; 6.3 smoke asserts `current() is engine.scheduler` (TP-6.3) | SWE; Manager (Design Note, GD-30) | Step 3 open confirms the rows |
| W2-F2 | Platform profile and configured hook paths (seam change, S14) | Engineer | `[2.3] fix`, after `[2.4a]`, before 2.4b tests (TP-2.3 "S14 amendment") |
| W2-F3 | EngineFacade any-thread / owner-only partition (17 / 33); `thread_checked(..., any_thread=)`; `QuotesEngine` on `VarietyEngine` with `quote`/`refresh_texts` scheduled onto the owner. Rows written (S14): TP-3.1 E-18 (3), "Threading" paragraph | Engineer at `[3.1a]`; Manager (Design Note, GD-29) | `[3.1a]` |
| W2-F4 | `edit_file` blocks until the editor exits (docstring in `[2.3] fix`); TP-3.2 CM-08; 5.2 waits on the launched process, notepad fallback included, mocked-`Popen` row in TP-5.2 | SWE | `[2.3] fix` (docstring); 3.2b (CM-08); 5.2 open (TP-5.2 row) |
| W2-F5 | Headless host reaches Platform members whose bodies land at 5.4/6.1 after 5.1's live run. HL-01 writes the member list (S14). Ruling: Step 4 open schedules the listed bodies into 4.1 (`known_folders`, `display_geometry`, `capabilities` record with every field False until its owner flips it); 5.4 and 6.1 keep their core-side work. `capabilities()` owner = 4.1 | Manager (sequencing); SWE (TP-4.1 rows) | Step 4 open |
| W2-N2 | 5.2 contract row: each tool-backed capability equals `tool_path(<tool>) is not None` (`slideshow` ↔ `variety-slideshow`; `fortune` ↔ `fortune`); frozen record kept | SWE | 5.2 open (TP-5.2) |
| W2-N5 | Core boundary platform half: AG-01's `ctypes`/`winreg`/`winrt`/`msvcrt`/`_winapi` half and NL-01's literal grep extend to the Core-boundary modules (`Options.py`, `Util.py`, `profile.py`, `variety/platform/{__init__,base,fake}.py`); `Util.superuser_exec`'s `sys.platform` branch moves behind `Platform` or is listed as an exclusion with a reason | SWE (with G-10) | Step 3 open |
