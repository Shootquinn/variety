# Dialog affordance standard (DR-15, NR-4; R-4)

Source: `gameplan.md` Step Details "Dialog affordance standard" parts A-D, with the Step 6 rules (Manager Step 6 open §4 item 15, P-5; TP-6.4b; SWE S1 rulings). Written by the SWE at S12 (start of 6.4). The Designer reviews it once (D2); the SWE rules each D2 row into this file at S14; The Engineer commits it with `[6.4a]`. D2 rows D2-1..D2-8 ruled in at S14 (`cr_scratch/step6_software_engineer_review.md` §S14). S16 edits (§S16): `--out` required, unshown grabs and the script's own check, sidecar `size_hint`, expected-table keys and generator, the rating submenu. S18 edits (§S18): `scale_env`, `device_pixel_ratio`, the non-empty-rectangle rule, the resize before a menu grab, `--scales`, part D items, part E (scale sweep).

Visual gates that use it: 6.4 (tray menu), 7.1-7.3 (dialogs, Preferences tabs), 8.1-8.3 (Preferences tabs, thumbnails window and context menu). Sub-task 6.2 is the exception: its images are the AC-5 renders in `cr_scratch/step6_renders/`, checked against the DR-14 options (`cr_scratch/step6_designer_review.md` §6.2), not against this checklist.

NR-4 has two halves, each with a test: "no removed features" is the forward Glade trace; "no added features" is the reverse trace (7.1, `tests/qt/test_glade_trace.py`). The screenshots are the visual backing of both. "Qt conventions" means the substitutions in check A7 and nothing else; any other departure needs a waiver row in `tests/qt/glade_waivers.csv`.

## Terms

| Term | Meaning |
|---|---|
| Manifest | The list a screen is checked against. 6.4: `tests/qt/indicator_menu_spec.json` (from `variety/indicator.py` `create_menu`, one `source` line per entry). From 7.1: `tests/qt/glade_manifest.json` (Glade id, class, tab, signal handler, `sensitivity` list), generated from the 7 `.ui` files at `07dab4c`. |
| Manifest id | 6.4: the entry's `path` + `label` in the spec. From 7.1: the Glade id, which is also the Qt `objectName`. |
| Screen | One captured top-level: a menu or submenu (6.4), a dialog, or one Preferences tab. |
| State | `defaults`: the fixture profile's default options. `all_on`: every controller toggled on. 6.4 fixtures (D2-1, S14), each recorded in the sidecar `state_values`: `defaults` = `TrayState(icon="Light")` (`Options.icon` default, `Options.py:692`), every other field at its dataclass default; `all_on` = every bool field True except `auto_changed` and `quote_in_favorites` (False: each only disables or relabels an entry, `VarietyWindow.py:696-699`, `:882-885` at `07dab4c`), and the six non-bool fields (`core/ui_port.py:20-49`) set to `file` = a JPEG the script writes in its temp profile, `favs_op="both"`, `origin_label="View at Fixture Source"`, `author_label="Author: Fixture Author"`, `quote_source_name="Fixture Quotes"`, `icon="Light"`. |
| Expected state table | `tests/qt/tray_expected_states.json` (6.4a; D2-4, S14): for each 6.4 state, one row per spec `id` with `visible`, `enabled`, `checked` (`null` when not checkable) and `label` (the text shown in that state), each row citing the upstream line that sets it (`update_indicator` `VarietyWindow.py:724-919`, `update_favorites_menuitems` `:695-722` at `07dab4c`; SC-1 for `scroll_tip`). Written from the upstream source, never from the built tray. CS-05 compares each sidecar with it. Other keys (S16): `file_basename` (the `all_on` file name); per state `state_values` (the capture script builds each state from them) and `not_captured` (menus skipped in that state, with the rule); per row `source` (one citation per field). Generator: `scripts/qt/tray_expected_states.py`; `--check` compares the committed table with its output. |
| Named run | A native capture run that a step block names, with its notice sent to Quinn first. Step 6 has one: `py scripts\qt\capture_screens.py --step 6_4 --platform windows --out ..\cr_scratch\step6_4_screens` at S17 (notice N-3). S18b adds the 200 % and 300 % run: the same command with `--scales 2.0,3.0 --out ..\cr_scratch\step6_4_screens_sweep` (notice N-5). From 7.1 a named run passes `--scales 1.0,1.5,2.0,3.0` (part E). |

## A. Capture

**Script.** `scripts/qt/capture_screens.py --step N_k --out DIR [--scales A,B,…] [--scale S] [--platform offscreen|windows]` (Engineer; created and tested in 6.4b, TP-6.4b). `--out` is required (S16). `--scales` (S18) lists the scales of one run; default `1.0,1.5`.

**Platform.**
1. `--platform` defaults to `offscreen`. `windows` (the native plugin) is passed only in a named run. The script exits 2 on `--platform windows` when the environment holds `QT_QPA_PLATFORM=offscreen`, which every pytest run and every `tests/_harness/child.py` child sets (CS-06, GS-11; S16r). Every test (`tests/qt/test_capture_screens.py`) runs offscreen and writes under `tmp_path`.
2. The visual gate judges images from a named run only. Offscreen images are test output: fonts and style differ (offscreen default style is `fusion`, MEASURED S12 in the venv), and they never go to `cr_scratch/step{N}_{k}_screens/`.
3. Named run: native `windows` plugin, style `windows11` (the native default; the sidecar records the style name), light theme (`QStyleHints.setColorScheme(Qt.ColorScheme.Light)`; the method exists in PySide6 6.12.1, MEASURED S12). A sidecar whose `style` is not `windows11` or whose `color_scheme` is not `Light` voids the image set; the Engineer reruns before the gate.

**Grabs.** `QWidget.grab()` and `QMenu.grab()` only. No `QScreen.grabWindow`, no `QScreen.grab`, no `ImageGrab`, no screen grab of the desktop. The script calls no `showMessage` and never touches the clipboard. CS-03 (AST over the script) enforces this, and the script imports neither `variety.host` nor `variety.platform.windows` (S1 ruling; the tray is built from a FakeEngine with `VARIETY_PLATFORM=fake` and a temp profile).

**Host state.** The named run ends with the host capture diff (`cr_scratch\step6_logs\host_after_<id>.txt` against `host_before.txt`). Allowed difference: one `HKCU\Control Panel\NotifyIconSettings` subkey whose `ExecutablePath` is the venv `python.exe` or `pythonw.exe`, or its base interpreter (`sys._base_executable`; the venv launcher runs the base interpreter image, MEASURED S16; orchestrator ruling 2026-12-22) (recorded, reported, left). Any other difference: restore, report, stop.

**Scales.** Visual-gate scales: 1.0 and 1.5. Sweep scales (part E): 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0. With no `--scale`, the script runs one child per scale of `--scales`, through `tests/_harness/child.py` under `--platform offscreen` and as `sys.executable capture_screens.py --scale S` in a named run (S16r; CS-06 [argv]). Each child sets `scale_env(S)` before `QApplication` is built (read at application start): `QT_SCREEN_SCALE_FACTORS` 2 for each of 8 screens, `QT_SCALE_FACTOR` S / 2, rounding policy `PassThrough`. The device pixel ratio is then S on a display at any scale setting: a per-screen factor other than 1 replaces the factor Qt derives from the display (`qhighdpiscaling.cpp:557-558`, `:604` at Qt `v6.12.1`; MEASURED S17b on a host at 150 % with 2 screens: 1.0 and 1.5; S18). The script exits 1 when a grab's device pixel ratio is not S; a host with more than 8 screens fails that check. Offscreen, CS-04 (fixture dialog): the 1.5 image is 1.5 × the 1.0 image in each dimension, ± 1 px. Native: each image equals its own `size_hint` × scale ± 1 px, and the two scales of one menu are not compared with each other, since a menu's `sizeHint()` differs by 1-2 px between scale children (text advance at a fractional factor; MEASURED S17b: 145 and 147 for `tray_main_defaults`; D3-b).

**What is captured.** Every screen done so far, in both states, at both scales, except a submenu whose parent entry is hidden in that state (D2-2, S14): the parent screen's sidecar lists the parent entry absent, and the verdict records the screen as not captured with the rule that hides it (6.4: `&Quote` in `defaults`, `quotes_visible` False, `VarietyWindow.py:892-893`). 6.4: the tray menu and each submenu (Image, Quote). 7.1 on: every dialog and every Preferences tab done so far. 8.3: also the thumbnails window and its context menu. A menu is grabbed with `QMenu.grab()`; each submenu is its own screen. A menu or dialog is grabbed unshown, offscreen and native; the script calls no `popup` and no `exec` (S16; CS-03). A menu is resized to `sizeHint()` before each grab (an unshown menu keeps the size of its first grab after a refresh changes its entries, and `adjustSize()` caps a window at 2/3 of the screen width; MEASURED S17; S18). The script exits 1 naming the screen when a grab's device pixel ratio is not the scale, a menu image is not `sizeHint()` × scale ± 1 px or an image is one colour; a named run that exits 1 stops for an SWE ruling. The EXIF rating submenu (`ThumbsManager.create_rating_menu`, outside the spec) is not a 6.4 screen: TM-03 [rating] tests its entries, and 8.3 captures it with the thumbnails context menu (S16).

**Files.** `cr_scratch/step{N}_{k}_screens/{dialog}_{tab}_{state}_{scale}.png` and, beside each image, `{dialog}_{tab}_{state}_{scale}.widgets.json`.

| Field | Values |
|---|---|
| `{dialog}` | lower-case screen owner: `tray`, `about`, `preferences`, `thumbs`, … |
| `{tab}` | the tab or submenu, lower case: `main` (top menu or a dialog with no tabs), `image`, `quote`, `general`, … |
| `{state}` | `defaults` or `all_on` |
| `{scale}` | `100` or `150`; a sweep run also `125`, `175`, `200`, `250`, `300` (percent; no second dot in the file name) |

Example: `cr_scratch/step6_4_screens/tray_image_all_on_150.png` and `tray_image_all_on_150.widgets.json`.

**Sidecar.** UTF-8 JSON, one object per image.

| Key | Content | Required from |
|---|---|---|
| `image` | the PNG file name | 6.4 |
| `step`, `dialog`, `tab`, `state`, `scale` | as the file name; `scale` as a number (1.0, 1.5; any sweep scale) | 6.4 |
| `platform`, `style`, `color_scheme`, `qt_version` | `QGuiApplication.platformName()`, `QApplication.style().name()`, `QStyleHints.colorScheme().name`, `PySide6.__version__` | 6.4 |
| `image_size` | `[w, h]` of the PNG in device pixels | 6.4 |
| `size_hint` | menus only: `[w, h]` of `QMenu.sizeHint()` in logical pixels; `image_size` = `size_hint` × `scale` ± 1 px (S16) | 6.4 |
| `device_pixel_ratio` | `devicePixelRatio()` of the grabbed pixmap; equals `scale`, else the script exits 1 (S17; S18) | 6.4 |
| `state_values` | the fixture's field values for that state (6.4: every `TrayState` field) | 6.4 |
| `widgets` | list, below | 6.4 |

Each `widgets` entry is one visible element: a child widget with `isVisibleTo(<captured top-level>)` True, or, for a menu, one `QAction` in `menu.actions()` with `isVisible()` True and a non-empty `actionGeometry` (`QMenu` draws two adjacent separators as one; the second reads `isVisible()` True with a 0 × 0 rectangle and is not listed; MEASURED S17, S18). A widget hidden with `setVisible(False)` is absent (CS-02, known-bad).

| Key | Content | Required from |
|---|---|---|
| `objectName` | `objectName()`; `""` when unset | 6.4 |
| `text` | the displayed text (`text()`, `title()` for a group box or submenu, `""` when none); `&` mnemonic markers kept as written | 6.4 |
| `enabled` | `isEnabled()` | 6.4 |
| `geometry` | `[x, y, w, h]`, logical pixels, relative to the captured top-level; a menu entry uses `menu.actionGeometry(action)`. Image pixels = `geometry` × `scale` (D2-6) | 6.4 |
| `class` | the Qt class name (`QAction`, `QCheckBox`, …) | 6.4 |
| `kind` | menus: `action`, `check`, `separator`, `submenu` (the `indicator_menu_spec.json` kinds) | 6.4 |
| `checked` | `isChecked()` for a checkable element, else `null` | 6.4 |
| `manifest_id` | the Glade id this element maps to, or `null` | 7.1 |
| `tooltip` | `toolTip()`, `""` when none | 7.1 |
| `buddy_of` | for a `QLabel`: `buddy().objectName()`, else `null` | 7.1 |
| `focus_index` | position in the tab chain from `nextInFocusChain()` over focusable widgets, else `null` | 7.1 |
| `in_viewport` | False when the element lies outside a scroll area's viewport (reachable by scroll) | 7.1 |
| `text_clipped` | True when `fontMetrics().horizontalAdvance(text)` exceeds the width available to the text | 7.1 |

Tests (`tests/qt/test_capture_screens.py`, offscreen): CS-01 zero (a fixture dialog `tests/qt/fixtures/about_stub.py` at 6.4, the About dialog from 7.1 → one image and one sidecar per state and scale; the sidecar lists each visible child with `objectName`, text, enabled and 4 geometry integers); CS-02 known-bad (hidden widget absent); CS-03 grabs only; CS-04 scale; CS-05 tray menu capture (sidecar entries equal `tray_expected_states.json` for that menu and state in visible set, label, enabled and checked; `image_size` equals `menu.sizeHint()` × scale ± 1 px; the PNG is not one uniform colour, so a blank or default-size grab of an unshown menu fails; D2-5); CS-06 platform choice and `scale_env` (S16r, S18); CS-07 scale sweep of the tray menus (part E).

## B. Checklist

One row per check × screen, against the manifest (and, from 7.1, the Glade subtree). "Look at" names what the reviewer opens; "Evidence" names what goes in the verdict row.

| # | Check | Look at | Evidence | Fail = |
|---|---|---|---|---|
| A1 | Every manifest element is visible, or reachable by scroll, at 1.0 and 1.5; no clipped text | both scales' images; sidecar `widgets` against the state's expected visible set (6.4: `tray_expected_states.json` rows with `visible` True for that menu; D2-3); `text_clipped`, `in_viewport` from 7.1 | both image file names (1.0 and 1.5) in the Screenshot cell (D2-8); manifest ids missing or clipped. An entry hidden by an upstream rule is PASS with the rule cited in Note | BLOCK |
| A2 | No element without a Glade origin or a waiver row (visual backing of the reverse trace) | image; sidecar entries with `manifest_id` `null` (7.1 on) | the element's `objectName` and text; waiver row or none | BLOCK |
| A3 | Label text equals the Glade translatable string (6.4: the `_()` string in `indicator.py`). Allowed changes: `&` mnemonic for GTK `_`; trailing "…" on dialog-opening buttons | visible string from the image; mnemonic (`&`) from sidecar `text` (Windows 11 draws mnemonic underlines only after Alt, so the image cannot show them; D2-7); expected label from the manifest, or for 6.4 the state's `label` in `tray_expected_states.json` (D2-4) | manifest id, expected string, shown string; the row states whether it judged the image or the sidecar | FIX |
| A4 | Glade frame/box order, top to bottom, preserved (6.4: menu order equals the spec order); GtkSizeGroup label columns map to aligned columns (QFormLayout or QGridLayout) | image; sidecar `geometry` y order (and label x alignment from 7.1) | first manifest id out of order; misaligned column ids | FIX |
| A5 | Each label sits beside its control and `setBuddy` is set (7.1 on; menus have no buddies) | image; sidecar `buddy_of` | label id, control id | FIX |
| A6 | Dependent elements look disabled, hidden or checked in each captured state where upstream sets them so (visual backing of `test_prefs_sensitivity.py`; 6.4: `update_indicator`, `update_favorites_menuitems`) | each state's image; sidecar `enabled`, `checked` and the visible set against the manifest `sensitivity` list (6.4: `tray_expected_states.json` `enabled`, `checked`, `visible` for that state; D2-4) | element id, state, expected and shown value | FIX |
| A7 | Qt substitutions allowed without a waiver: GtkSwitch → QCheckBox; GtkFileChooserButton → QLineEdit + "Browse…"; GtkColorButton → swatch QPushButton + QColorDialog; GtkFontButton → QPushButton showing the font + QFontDialog; GtkScale → QSlider + value label; GtkLinkButton → QLabel link; GtkSpinner → busy QProgressBar; button order via QDialogButtonBox (Windows order). Anything else needs a waiver | image; sidecar `class` against the manifest class | manifest id, Glade class, Qt class, waiver row or none | FIX |
| A8 | Tooltips present where Glade has them (33 in `PreferencesVarietyDialog.ui`, MEASURED S0-G2) | sidecar `tooltip` against the manifest (7.1 on) | manifest ids with a missing tooltip | FIX |
| A9 | Tab order follows visual order | test result from sidecar `geometry` and `focus_index` (checked by a test, not by eye; 7.1 on) | the test node id and result | FIX |

Checks by gate: 6.4 runs A1, A3, A4, A6 (gameplan 6.4). 7.1-7.3 and 8.1-8.2 run A1-A9. 8.3 runs A1-A4, A6, A7 on the thumbnails window and its context menu; A5, A8, A9 where the screen has labels, tooltips or focusable controls.

## C. Verdict

File `cr_scratch/step{N}_designer_review.md`, one section per sub-task (`§6.4`, `§7.1`, …). One row per check × screen:

| Check | Screen | Screenshot | Manifest id | Result | Note |
|---|---|---|---|---|---|
| A3 | tray `image` | `step6_4_screens/tray_image_defaults_100.png` | `["&Image"]` / `Pause on current` | PASS | image |
| A1 | tray `main` | `step6_4_screens/tray_main_defaults_100.png`; `tray_main_defaults_150.png` | `[]` / `&Quote` | PASS | hidden: `quotes_visible` False, `VarietyWindow.py:892-893` |

`Result` is PASS, FIX or BLOCK. A row the reviewer cannot judge from the image reads `visual gate NOT RUN` with the numeric facts from the sidecar. A sub-task's visual gate passes with 0 BLOCK and every FIX resolved (a new capture shows it) or waived in `tests/qt/glade_waivers.csv` (columns: Glade id, reason, NR-4 clause, approver, sub-task). The SWE approves each waiver row; The Designer sees every waiver row at the gate.

## D. Out of reach of these screenshots (AC-9)

These go to the AC-9 manual checklist (Document Structure, AC-9) and are not judged here: the display's own scale setting at 100 %, 150 %, 200 % and 300 % (every capture sets its device pixel ratio through `scale_env`, whatever the display setting); the Windows "Text size" setting and contrast themes (both UNVERIFIED for Qt 6.12.1; part E); dark theme; keyboard-only navigation; tray icon appearance in the notification area at each scale (the bundled icons are 22 × 22 PNG; plan Open TI-1); notification (toast) appearance; the popup frame of a menu (rounded corners, border, shadow: an unshown grab has none; D3-c); menu placement at the taskbar and at a screen edge; a tray menu taller than the work area (1920 × 1080 at 250 % and 300 %: Qt lays it out in a second column, `SH_Menu_Scrollable` 0 for `windows11`, MEASURED S18; Quit stays reachable); a file name of 60 characters or more in the tray menu (plan Open LE-1). Tray icon file per mode is tested by TM-05, not by a screenshot.

## E. Scale sweep (Quinn 2026-12-22: the UI works at any Windows scale factor; S18, plan Open SW-1)

| Item | Rule | From |
|---|---|---|
| Sweep scales | 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0 (`SWEEP` in the script) | 6.4 |
| Offscreen sweep row | one `qt` row per step that adds screens: `--step N_k --scales <the seven>` under `child.py` → exit 0; per sidecar `device_pixel_ratio` = scale, `image_size` = the PNG size, a menu's `image_size` = `size_hint` × scale ± 1 px; every entry or widget rectangle is non-empty and inside its top-level; no two entry rectangles (menu) or sibling-widget rectangles (dialog) intersect; the element set equals the expected set of that state. 6.4: CS-07 | 6.4 |
| Native fonts offscreen | the sweep children of a dialog step run with `QT_QPA_FONTDIR` = the Windows fonts folder and the application font Segoe UI 9 pt, which gives the native font metrics (MEASURED S18, `cr_scratch/step6_logs/S18_font_probe.txt`: font height 16 as native, `Preferences...` 70 px; without them the offscreen font has no family and measures 168 px) | 7.1 |
| Text | `text_clipped` False on every widget at every sweep scale; every widget inside its parent, or `in_viewport` False inside a scroll area | 7.1 |
| Fit | a dialog's `sizeHint()` fits the reference work area, or its content sits in a scroll area. Reference: 1920 × 1080 at 300 % less a 48 px taskbar = 640 × 312 logical px, unless the Step 7 open rules another | 7.1 |
| Fixed sizes | `variety/qt/**` holds no `setFixedSize`, `setFixedWidth`, `setFixedHeight` or `setGeometry` call with a numeric literal (AST row beside QB-01, first 7.1 commit); a departure needs a waiver row | 7.1 |
| Icons | an icon drawn at a logical size comes from a source that gives 3 × that size without enlarging a raster (`QIcon.actualSize`); tray icon: plan Open TI-1 | 7.1 |
| Native run | a named run passes `--scales 1.0,1.5,2.0,3.0`; the 2.0 and 3.0 sidecars are checked by a listing with the sweep row's assertions; 6.4: native run 2 (S18b) | 6.4 |
| Designer gates | the 100 % and 150 % images only (part B) | 6.4 |

UNVERIFIED (S18; settling runs in TP-6.4b): Qt 6.12.1 follows the Windows "Text size" setting; behaviour under a Windows contrast theme; the native `windows11` two-column layout of a tall menu; a settable offscreen screen size. A text-size pass (application font at 2.25 × its point size, the top of the Windows slider) is ruled at TP-7.1 once the first is settled.
