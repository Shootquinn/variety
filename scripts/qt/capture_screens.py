r"""Screen capture for the visual gates (TP-6.4b; `tests/qt/affordance_standard.md` part A;
DR-15; Manager Step 6 open §4 item 15, P-5).

Usage: capture_screens.py --step {fixture,6_4,7_1,7_2,7_3,8_1,8_2,8_3} --out DIR
       [--scales A,B,...] [--scale S]
       [--text-scales A,B,...] [--own-text-size P] [--platform {offscreen,windows}]
       [--color-scheme {light,dark,system}] [--require-high-contrast]

Writes `{dialog}_{tab}_{state}_{scale}.png` and, beside each, `.widgets.json` (the sidecar of
part A) into DIR. `--step fixture`: the dialog of `tests/qt/fixtures/about_stub.py` in both
states. `--step 6_4`: the tray menu and its Image and Quote submenus, each state of
`tests/qt/tray_expected_states.json` built from its `state_values` (`file` → a JPEG named
`file_basename` in a temp profile); a menu listed under `not_captured` is skipped. The tray is
the one of the `Shell` that `tests/qt/_builder.py` `build(<profile>)` makes (its `FakeEngine`,
a `QtUIPort`, a `FakePlatform`).

`--step 7_1` (TP-7.1d CS-09, CS-01): the six small dialogs of `DIALOGS_71`, tab `main`, each
built as its owner builds it and never shown. States: `defaults` (six), `all_on` (the two
add dialogs while `validate` runs: `set_busy(True)`; the other four name `all_on` in the
sidecar key `not_captured`) and `fit` (six). In `defaults` and `all_on` a top-level is
grabbed at `resize(sizeHint())`, in `fit` at `resize(640, 312)`. The `fit` screens come from
a child of their own per scale (`--fit`), started only when the effective text factor is
1.0: offscreen it runs on a 640 x 312 logical screen, given by a config file of 640 S x
312 S device pixels that the parent writes to a temporary folder and passes as a path
relative to the clone (`-platform offscreen:configfile=<path>`; rule 20, probes 7d, 7q); in
a named run it runs on the host's screen. Every child that is no `fit` child also writes
`tray_icon_<name>_<px>.png`, the six files of `variety.qt.tray.ICON_FILES` rendered at
each size of `ICON_SIZES` in device pixels, 24 files. A `7_1` dialog is grabbed twice
with an event pass between: the first grab lays the unshown dialog out, and a scroll bar
that the layout no longer needs hides at the event pass (probe 7u; review S12 FIX-40).
The first grab is dropped. The add dialogs show the texts of the Reddit and Wallhaven source
classes, read from the class with no instance and no network call. Offscreen, a `7_1` child
runs with `QT_QPA_FONTDIR` = the Windows fonts folder and the application font
`NATIVE_FONT`, the native font metrics (standard part E, row Native fonts offscreen); on a
host without that folder the offscreen font stays.

`--step 7_2` (TP-7.2a CS-10, TP-7.2b CS-11): the Preferences dialog, built by
`tests/qt/_builder.py` `build_prefs` with the slideshow capability (11 pages) on a new
profile and never shown, then the set of `7_1`. One loop over the pages of
`STEP_TABS[step]` (review S16 FIX-96; `PREFS_TABS` gives the `tab`: `general`,
`wallpaper`), the page current, dialog `preferences`. States: `defaults`, `all_on` (every
`QCheckBox` of the page checked but those of `ALL_ON_OFF`, every check cell of an item view
of the page checked and its first row selected) and, from the `fit` child, `fit` (640 x
312, with the status message `FIT_STATUS`). `all_on` is taken on the dialog of a second rig
(`_text_rig` on a second profile, started from the base font), with the state of every page
set before the first grab: under the windows11 style an unshown grab draws no check mark on
a box checked after its first paint (measurement M-2, `cr_scratch/step7_logs/S17_m2.txt`).
`state_values`: each check box of the page by id (the filter boxes under `filters`), per
item view `<id>` (one `[enabled, type]` per row) and `<id>_selected`, and
`status_message`. `not_captured` is empty. The rig's file holds the Favorites row, the
Fetched row, one row of the type `online` (`RIG_SOURCE`) and one of the type `folder`
(`RIG_FOLDER`; review S18 FIX-115), with two configurable sources
on `Options` (`Online`, `Local`), and `text_size_percent` = the child's text factor × 100,
so the slider that `all_on` enables shows the factor and the font stays (FIX-101). After
`defaults` of the General page each child takes four menu screens, `QMenu.grab()` with no
`popup` and no `exec` (FIX-102): `preferences_general_add_menu_on` and `_add_menu_off`
(`internet_enabled` checked, unchecked), `_remove_menu_editable` and
`_remove_menu_local` (the `online` row, the `folder` row selected: both entries enabled,
then `remove_menu_delete_files` disabled); `state_values`
holds `internet_enabled`, or `sources_selected` and `selected_type`. A menu sidecar holds
`menu_enabled`, the menu's `isEnabled()`, and a menu entry's `enabled` is the menu's and
the action's (review S18 FIX-115: a menu whose parent button is disabled draws every
entry disabled). The children, the
font and the two grabs (`_settle`) are those of `7_1`; `manifest_id` is set for the ids of
`_prefs.entries(STEP_TABS[step])`, for the filter check boxes and for the
`quote_source_<name>` check boxes (FIX-118; the four text size ids carry null).

`--step 7_3` (TP-7.3 CS-12): the set of `7_2` and the Quotes and Clock pages (`tab`
`quotes`, `clock`) in the three states; `STEP_TABS["7_3"]` names the four pages. The rig's
engine holds the quote sources of `_prefs.QuoteJumble` (two fixture sources and
`FortuneSource`); the platform has no `fortune` tool, so the Fortune box is disabled. The
four value labels `<id>_value` carry a null `manifest_id`.

`--step 8_1` (TP-8.1 CS-15): the set of `7_3` and the Slideshow and Downloading pages (`tab`
`slideshow`, `downloading`) in the three states; `STEP_TABS["8_1"]` names the six pages. The
three value labels of the Slideshow sliders carry a null `manifest_id`.

`--step 8_2` (TP-8.2 CS-16): the set of `8_1` and the Filtering, Customize, Tips, Changelog
and Donate pages (`tab` `filtering`, `customize`, `tips`, `changelog`, `donate`) in the three
states; `STEP_TABS["8_2"]` names the 11 pages. The `all_on` rig's platform reports
`lock_screen` True; `all_on` sets `icon` to `ALL_ON_ICON` (an image file) and replaces
`customize.copyto_state` with a function that gives `ALL_ON_COPYTO` (an encrypted home, a
folder that cannot be written), so each visibility dependent that can show is in the
`defaults` or the `all_on` sidecar. The `defaults` and `fit` rigs report `lock_screen`
False and leave `copyto_enabled` unchecked. `icon_chooser_browse` carries a null
`manifest_id`.

`--step 8_3` (TP-8.3 CS-17; standard part F): the set of `8_2` and the thumbnail window, its
context menu and the tray in the state `thumbs_history`, on a second rig (the rig of step
`6_4`: no slideshow capability, as the tray table states). The window is the `Shell`'s, shown
through `thumbs_toggle` with `ThumbsWindow.show` replaced by a function that does nothing,
so it is grabbed unshown. Fixture: the 12 files `THUMB_FILES` in two folders of the temp
profile; file `THUMB_MISSING` is absent from the History folder and an empty file in the
listed folder (a listing names files on disk only), so its row has size 0 in every kind.
- `thumbs_<kind>_<position>_<state>`: History at the four positions, Recent Downloads and
  Wallpaper Selector at the bottom, breadth 120, states `defaults` (no mark) and `all_on`
  (the mark on row `THUMB_ACTIVE`). Recent Downloads lists the listed folder newest first
  (the files' times fall with their number); the Selector rig's `Shell._selector_sources`
  gives that folder in name order.
- `thumbs_history_<position>_fit<breadth>`: the `fit` child (the 640 x 312 screen
  offscreen), breadths `THUMB_FIT`.
- `thumbs_menu_main`, `_position`, `_size`, `_limit`, `_rating`: the context menu of file
  `THUMB_ACTIVE` and its four submenus, with `Util.read_metadata` replaced by a function
  that gives `THUMB_ORIGIN` and the favorites operation `both`; `state_values` holds
  `file`, `origin`, `favorites`.
- `tray_main_thumbs_history`, `tray_image_thumbs_history`, `tray_rating_thumbs_history`:
  the tray menu, its Image submenu and the rating menu with the History window showing,
  from the table's state `thumbs_history`.
- `tray_main_thumbs_selector`, `tray_main_thumbs_downloads` (review S19 F8-60): the tray
  menu with the Wallpaper Selector and with the Recent Downloads window showing, from the
  table's states of those names.
A child at a text factor other than 1.0 writes the ten menu and tray screens and no
thumbnail screen. Every child replaces `ThumbsWindow.show` for its whole run, `all_on`
cancels the sources preview its row-0 selection arms, and a pending preview handle or a
thumbnail window after a Preferences screen is a failure line (`_preview_failures`; review
S19 F8-61). A thumbnail sidecar adds `kind`, `position`, `breadth`, `title` (the window
title; review S19 F8-58), `screen` (the
available geometry `[x, y, width, height]`), `geometry` (the window in screen coordinates),
`rows` (per row `file`, `geometry` relative to the window, `pixmap_size` in device pixels,
`active`, `in_viewport`) and `scroll` (`orientation`, `value`, `maximum`, `visible`).

Sidecar keys from `[7.2b4] fix` (review S16). Top-level: `size` (the top-level's logical
size at the grab) and `requested_size` (the size the capture asked for: FIX-99); on a
dialog `resize_log`, the log of `_sized` (`requested_size`, `created`, `first`, `settled`
and, when `settled` differs from the request, `second` after one more resize and settle:
measurement M-3); on a `7_1` dialog of a child that is no `fit` child `tray_icon_spread`
(measurement M-4): `threshold`, and per tray icon file the count of pixels whose channels
differ by more than it, as rendered (`render`) and with the application font's style
strategy `NoSubpixelAntialias` (`no_subpixel`). Per widget: `orientation` (`horizontal` or
`vertical` on a `QScrollBar`, else null; FIX-97) and `cells_clipped` (on an item view the
`[row, column]` cells the delegate paints cut, read from the paint by `_cells_clipped`,
else null; FIX-98, review S18 FIX-109). Per menu entry: `tooltip`.

Sidecar keys from `[8.2] fix` (review S13). On a top-level that holds one `QTabBar`:
`current_tab_rect`, the rectangle of the current tab, and `tab_scroll_buttons`, the
rectangles of the bar's scroll buttons that are not hidden, both in the top-level's
coordinates (F8-36). A tab bar that is not visible keeps its scroll offset when its current
tab changes, and its show event brings the current tab into view (Qt 6.12.1
`qtabbar.cpp:1450-1453`, `:1683-1691`; measurement N8-M3), so `_tab_into_view` sends that
event to the unshown bar before each Preferences grab. On every Preferences sidecar,
menus included: `capabilities`, the `lock_screen` and `slideshow` values of the rig's
platform (F8-38).

With no `--scale` the script starts one child per scale of `--scales` (a comma list, each
value from `SWEEP`; default `1.0,1.5`; any other value exits 2) with the argv of
`child_argv`: under `offscreen` through `tests/_harness/child.py` (armed; it sets
`QT_QPA_PLATFORM=offscreen`), under `windows` (a named run, after its notice) as a plain
`sys.executable` child. A scale child sets the environment of `scale_env(S)` before it builds
the `QApplication`: `QT_SCREEN_SCALE_FACTORS` 2 per screen and `QT_SCALE_FACTOR` S / 2, so the
device pixel ratio is S on any host. A per-screen factor replaces the factor Qt derives from
the display's own scaling (150 % on the Step 6 host, `AppliedDPI` 144) only when it differs
from 1 (Qt 6.12.1 `qhighdpiscaling.cpp:557-558`, `:604`); MEASURED S17b on that host, both
screens: 1.0 and 1.5. `--platform windows` exits 2 before any Qt import when the environment
holds `QT_QPA_PLATFORM=offscreen` (every pytest run and every `child.py` child).

Every image is `QWidget.grab()` or `QMenu.grab()` of a widget that is never shown. The script
checks each grab: its device pixel ratio equals the scale, a menu image equals `sizeHint()` ×
scale ± 1 px, and no image is one color; a failure prints the screen name and the exit code
is 1. The sidecar key `device_pixel_ratio` records the ratio of the grab. The tray icon is
hidden before exit. `sidecar_widgets(top)` is the in-process entry (CS-02).

Sidecar keys from 7.1 (standard part A). Top-level: `size_hint` and `minimum_size_hint`
(`[w, h]`, logical), `screen` (the logical available size of the screen the child runs
on), `palette` (the eight roles of `PALETTE` as `#rrggbb`), `color_scheme_requested` (the
`--color-scheme` value) and, on a `7_1` screen, `not_captured`. Per widget: `manifest_id`
(the `objectName` when it is a Glade id or hand-row id of the dialog's `.ui` file, else
null), `tooltip`, `buddy_of` (a label's buddy), `focus_index` (the position among the
visible, enabled widgets with `TabFocus` and no focus proxy along `nextInFocusChain()`
from the top-level),
`in_viewport` (False for a widget inside a scroll area that does not lie wholly inside
the viewport) and `text_clipped` (a label without word wrap narrower than its size hint,
a wrapped label lower than its height for its width, a check box narrower than its size
hint, any other button narrower than its text).

Text size (TP-7.1e CS-13; [Q-20]). `--text-scales` is a comma list of `TEXT_SWEEP` values
(default `1.0`; any other value exits 2); the script starts one child per scale × text scale
with `--text-scale T`. `--own-text-size P` (an integer 100..225, else exit 2) gives the
fixture options `text_size_system` False and `text_size_percent` P. Every child builds the
rig of `tests/qt/_builder.py` with a `FakePlatform` whose `text_scale()` returns T, and the
`Shell` sets the application font; a run is at text factor 1.0 whatever the host setting.
A screen whose effective text factor is 1.0 keeps its name; any other gains the suffix
`_t<percent>` (`tray_main_defaults_100_t225.png`). Sidecar keys: `application_font`
(`family`, `point_size`), `text_size` (`system`, `follow`, `percent`, `effective`) and
`text_scale_factor`, the host's "Text size" as a percent, read through
`variety.platform.windows.display.text_scale()` on `--platform windows` only; null offscreen.

Color scheme and contrast (TP-7.1f2 CS-14; [Q-21], [Q-22]). `--color-scheme light|dark`
(default `light`) sets that scheme on the application; `system` sets none, so a child
started by `scripts/qt/contrast_run.py` draws with the contrast theme. Sidecar key
`high_contrast`: the `HCF_HIGHCONTRASTON` bit of `SPI_GETHIGHCONTRAST`, read through
`scripts/qt/host_state.py` on `--platform windows` before and after the grabs of a child;
False offscreen with no Win32 call. With `--require-high-contrast`, and in every run on
`--platform windows`, the children write to a temporary folder beside `--out` and the
files move to `--out` only when every child exits 0; a child whose `high_contrast` is
False at either read makes a `--require-high-contrast` set void: exit 1, no file kept.
`scheme_void(platform, requested, reported)` (review S10s FIX-17): on `--platform windows`
a `light` or `dark` request that Qt reports as another scheme, before or after the grabs
of a child, makes the set void the same way. Offscreen Qt reports `Unknown` and keeps a
light palette whatever the request (MEASURED S10e), so an offscreen set is never void
and its sidecars carry the request in `color_scheme_requested`.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
if str(CLONE) not in sys.path:
    sys.path.insert(0, str(CLONE))

from variety.platform.base import TEXT_SCALE_MAX  # noqa: E402 (stdlib only)

SCRIPT = Path(__file__).resolve()
CHILD = CLONE / "tests" / "_harness" / "child.py"
TABLE = CLONE / "tests" / "qt" / "tray_expected_states.json"
SCALES = (1.0, 1.5)  # the visual-gate scales, the default of `--scales`
SWEEP = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)  # standard part E
TEXT_SWEEP = (1.0, 1.25, 1.5, 1.75, 2.0, TEXT_SCALE_MAX)  # the text factors of `--text-scales`
COLOR_SCHEMES = ("light", "dark", "system")
OWN_TEXT_MIN = 100  # `--own-text-size`, percent; the top is `TEXT_SCALE_MAX` × 100
MAX_SCREENS = 8  # `QT_SCREEN_SCALE_FACTORS` entries; screens beyond the list keep their factor
SCREEN_FACTOR = 2  # any value but 1: Qt ignores a per-screen factor of 1
STATES = ("defaults", "all_on")
STEPS = ("fixture", "6_4", "7_1", "7_2", "7_3", "8_1", "8_2", "8_3")
# the steps with a `fit` child and the native font
DIALOG_STEPS = ("7_1", "7_2", "7_3", "8_1", "8_2", "8_3")
FIT_STATUS = "A new version of Variety is available."  # the status message of a 7_2 fit
# page id: `tab`
PREFS_TABS = {"general_tab_box": "general", "effects_box": "wallpaper", "quotes_box": "quotes",
              "clock_box": "clock", "slideshow_box": "slideshow", "fetch_box": "downloading",
              "filtering_box": "filtering", "customize_box": "customize",
              "tips_and_tricks_box": "tips", "changelog_box": "changelog",
              "donate_box": "donate"}
# the pages a step captures (review S16 FIX-96): a later step names its own
STEP_TABS = {"7_2": ("general_tab_box", "effects_box"),
             "7_3": ("general_tab_box", "effects_box", "quotes_box", "clock_box"),
             "8_1": ("general_tab_box", "effects_box", "quotes_box", "clock_box",
                     "slideshow_box", "fetch_box")}
STEP_TABS["8_2"] = STEP_TABS["8_1"] + ("filtering_box", "customize_box",
                                       "tips_and_tricks_box", "changelog_box", "donate_box")
STEP_TABS["8_3"] = STEP_TABS["8_2"]
ALL_ON_OFF = ("text_size_system",)  # the boxes `all_on` leaves unchecked (FIX-101)
ALL_ON_ICON = 7  # `bindings.ICON_FILE`: `all_on` shows `icon_chooser` and its button
ALL_ON_COPYTO = (True, False, True)  # `customize.copyto_state` in `all_on` (TP-8.2 CS-16)
RIG_SOURCE = "False|online|sunsets"  # the rig's one row of an editable type (FIX-102)
# the rig's one row of a type that is removable and not editable (review S18 FIX-115)
RIG_FOLDER = "False|folder|C:\\Users\\Public\\Pictures"
SPREAD = 40  # M-4: a pixel is counted when its channels differ by more than this
MANIFEST = CLONE / "tests" / "qt" / "glade_manifest.json"
HAND = CLONE / "tests" / "qt" / "glade_manifest_hand.json"
# step 7_1: capture name -> (module of `variety.qt.dialogs`, class, `.ui` file)
DIALOGS_71 = {
    "about": ("about", "AboutDialog", "AboutVarietyDialog.ui"),
    "welcome": ("welcome", "WelcomeDialog", "WelcomeDialog.ui"),
    "privacy": ("privacy", "PrivacyNoticeDialog", "PrivacyNoticeDialog.ui"),
    "add_configurable": ("add_configurable", "AddConfigurableDialog",
                         "AddConfigurableDialog.ui"),
    "add_wallhaven": ("add_wallhaven", "AddWallhavenDialog", "AddWallhavenDialog.ui"),
    "edit_favorite_operations": ("edit_favorite_operations", "EditFavoriteOperationsDialog",
                                 "EditFavoriteOperationsDialog.ui"),
}
ALL_ON_71 = ("add_configurable", "add_wallhaven")  # the dialogs with a busy state
NO_ALL_ON = "no controller: the dialog has one state (TP-7.1d)"
FIT = (640, 312)  # the `fit` size and screen, logical pixels (standard part E; [Q-19])
# the tray icon renders (TI-1): the sizes Qt asks Windows for at 100, 150, 200 and 300 %
# (`GetSystemMetrics(SM_CXSMICON)`, probe 7s; review S12 FIX-36)
ICON_SIZES = (16, 24, 32, 48)
NATIVE_FONT = ("Segoe UI", 9)  # the application font of a native run at text factor 1.0
PALETTE = {"window": "Window", "window_text": "WindowText", "base": "Base", "text": "Text",
           "button": "Button", "button_text": "ButtonText", "highlight": "Highlight",
           "highlighted_text": "HighlightedText"}
FAVORITE_OPERATIONS = "Downloaded:Copy\nFetched:Move\nOthers:Copy"
TRAY_TABS = (("main", None), ("image", "image_menu"), ("quote", "quotes_menu"))
# step 8_3 (TP-8.3 CS-17)
THUMB_FILES = tuple("capture-thumb-%02d.png" % i for i in range(12))
THUMB_MISSING = 5  # this file does not decode: a row of size 0
THUMB_ACTIVE = 1  # `all_on`: the mark on this row; the file of the context menu
THUMB_SHAPES = ((96, 64), (64, 64), (48, 64))  # the fixture images' sizes, in turn
THUMB_EPOCH = 1_700_000_000  # file i is 60 s older than file i - 1
THUMB_BREADTH = 120
THUMB_LIMIT = 200
THUMB_POSITIONS = ("bottom", "top", "left", "right")
THUMB_SCREENS = tuple(("history", p) for p in THUMB_POSITIONS) + (("downloads", "bottom"),
                                                                 ("selector", "bottom"))
THUMB_FIT = (120, 300)  # the breadths of the `fit` screens
THUMB_ORIGIN = {"sourceURL": "https://example.org/capture", "sourceName": "Fixture Source"}
THUMB_MENUS = ("position", "size", "limit", "rating")  # the submenus, by entry id
THUMB_TRAY = "thumbs_history"  # the table's state with the History window showing
THUMB_TRAY_MAIN = ("thumbs_selector", "thumbs_downloads")  # `tray_main` alone (review S19)
THUMB_WAIT_S = 30.0


def child_argv(platform, scale, rest):
    """The argv of one scale child: through `child.py` offscreen, plain in a named run."""
    head = [sys.executable, str(CHILD)] if platform == "offscreen" else [sys.executable]
    return head + [str(SCRIPT), "--scale", str(scale), *rest]


def scheme_void(platform, requested, reported):
    """True when a `light` or `dark` request on the native platform met another scheme."""
    return (platform == "windows" and requested in ("light", "dark")
            and reported.lower() != requested)


def scale_env(scale):
    """The environment that makes the device pixel ratio `scale` whatever the display scaling:
    per-screen factor `SCREEN_FACTOR` × `QT_SCALE_FACTOR` scale / `SCREEN_FACTOR`, unrounded."""
    return {"QT_ENABLE_HIGHDPI_SCALING": "1",
            "QT_SCALE_FACTOR_ROUNDING_POLICY": "PassThrough",
            "QT_SCREEN_SCALE_FACTORS": ";".join([str(SCREEN_FACTOR)] * MAX_SCREENS),
            "QT_SCALE_FACTOR": repr(scale / SCREEN_FACTOR)}


# ---- sidecar ----------------------------------------------------------------------------------

def _menu_entries(menu):
    entries = []
    for action in menu.actions():
        rect = menu.actionGeometry(action)
        if not action.isVisible() or rect.isEmpty():  # an empty rect: a collapsed separator
            continue
        if action.isSeparator():
            kind = "separator"
        elif action.menu() is not None:
            kind = "submenu"
        else:
            kind = "check" if action.isCheckable() else "action"
        entries.append({
            "objectName": action.objectName(), "text": action.text(),
            # a disabled menu draws every entry disabled (review S18 FIX-115)
            "enabled": menu.isEnabled() and action.isEnabled(),
            "geometry": [rect.x(), rect.y(), rect.width(), rect.height()],
            "class": type(action).__name__, "kind": kind,
            "checked": action.isChecked() if action.isCheckable() else None,
            "tooltip": action.toolTip() or None})
    return entries


def _cells_clipped(view):
    """The `[row, column]` cells of `view` that the delegate paints cut (review S18 FIX-109).
    Read on each cell that holds display text, outside the stretched last section of a
    horizontal header: the delegate paints the cell into an image of the cell's rectangle
    and into one twice as wide with the same left edge, with the option of
    `initViewItemOption` less `State_Selected`, `State_MouseOver` and `State_HasFocus`
    (the delegate's `paint` runs `initStyleOption` on it). The cell is listed when the two
    images differ inside the cell's width: an elided text ends in an ellipsis there, a
    whole text paints the same in both. A cell of no width or height is listed. The hint
    compare of S16 (FIX-93, FIX-98) held by construction on a column sized from that hint."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    model, cells = view.model(), []
    if model is None:
        return cells
    header = getattr(view, "horizontalHeader", lambda: None)()
    stretched = None
    if header is not None and header.stretchLastSection():
        shown = [c for c in range(header.count()) if not header.isSectionHidden(c)]
        stretched = max(shown, key=header.visualIndex) if shown else None
    ratio = view.devicePixelRatioF()
    off = (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver
           | QStyle.StateFlag.State_HasFocus)

    def painted(index, width, height):
        image = QImage(round(width * ratio), round(height * ratio),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(view.palette().base().color())
        option = QStyleOptionViewItem()
        view.initViewItemOption(option)
        option.rect = QRect(0, 0, width, height)
        option.state &= ~off
        painter = QPainter(image)
        try:
            view.itemDelegateForIndex(index).paint(painter, option, index)
        finally:
            painter.end()
        return image

    for row in range(model.rowCount()):
        for column in range(model.columnCount()):
            index = model.index(row, column)
            if column == stretched or not index.data(Qt.ItemDataRole.DisplayRole):
                continue
            rect = view.visualRect(index)
            if rect.width() < 1 or rect.height() < 1:
                cells.append([row, column])
                continue
            narrow = painted(index, rect.width(), rect.height())
            wide = painted(index, 2 * rect.width(), rect.height())
            if narrow != wide.copy(0, 0, narrow.width(), narrow.height()):
                cells.append([row, column])
    return cells


def _text(widget):
    for name in ("text", "title"):
        member = getattr(widget, name, None)
        if callable(member):
            return member()
    return ""


def _focus_order(top):
    """The visible, enabled widgets of `top` with `TabFocus` and no focus proxy, in
    focus-chain order (Qt gives the focus of a widget with a proxy to the proxy: one
    stop; review S12s FIX-53)."""
    from PySide6.QtCore import Qt

    order, widget = [], top.nextInFocusChain()
    while widget is not None and widget is not top and widget not in order:
        if (widget.focusPolicy() & Qt.FocusPolicy.TabFocus and widget.isEnabled()
                and widget.isVisibleTo(top) and widget.focusProxy() is None):
            order.append(widget)
        widget = widget.nextInFocusChain()
    return order


def _in_viewport(widget, top):
    """False when `widget` is inside a scroll area and not wholly inside its viewport."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QAbstractScrollArea

    parent = widget.parentWidget()
    while parent is not None and parent is not top:
        area = parent.parentWidget()
        if isinstance(area, QAbstractScrollArea) and parent is area.viewport():
            rect = QRect(widget.mapTo(parent, QPoint(0, 0)), widget.size())
            if not parent.rect().contains(rect):
                return False
        parent = area
    return True


def _text_clipped(widget):
    """True when the widget is too small for its text (the rule per class is in the module
    docstring)."""
    from PySide6.QtWidgets import QAbstractButton, QCheckBox, QLabel, QRadioButton

    if isinstance(widget, QLabel):
        if not widget.text():
            return False
        if widget.wordWrap():
            return widget.heightForWidth(widget.width()) > widget.height()
        return widget.sizeHint().width() > widget.width()
    if isinstance(widget, (QCheckBox, QRadioButton)):
        return widget.sizeHint().width() > widget.width()
    if isinstance(widget, QAbstractButton):
        text = widget.text().replace("&", "")
        return widget.fontMetrics().horizontalAdvance(text) > widget.width()
    return False


def sidecar_widgets(top, ids=()):
    """The sidecar `widgets` list of a menu (one entry per visible action) or of any other
    top-level (one entry per child widget with `isVisibleTo(top)`). `ids`: the Glade and
    hand-row ids of the dialog, for `manifest_id`."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QMenu, QScrollBar,
                                   QWidget)

    if isinstance(top, QMenu):
        return _menu_entries(top)
    entries, order = [], _focus_order(top)
    for widget in top.findChildren(QWidget):
        if not widget.isVisibleTo(top):
            continue
        origin = widget.mapTo(top, QPoint(0, 0))
        checkable = getattr(widget, "isCheckable", None)
        name = widget.objectName()
        buddy = widget.buddy() if isinstance(widget, QLabel) else None
        orientation = cells = None
        if isinstance(widget, QScrollBar):
            orientation = ("horizontal" if widget.orientation() == Qt.Orientation.Horizontal
                           else "vertical")
        if isinstance(widget, QAbstractItemView) and not isinstance(widget, QHeaderView):
            cells = _cells_clipped(widget)
        entries.append({
            "objectName": name, "text": _text(widget),
            "enabled": widget.isEnabled(),
            "geometry": [origin.x(), origin.y(), widget.width(), widget.height()],
            "class": type(widget).__name__, "kind": None,
            "checked": widget.isChecked() if checkable is not None and checkable() else None,
            "manifest_id": name if name in ids else None,
            "tooltip": widget.toolTip() or None,
            "buddy_of": buddy.objectName() if buddy is not None else None,
            "focus_index": order.index(widget) if widget in order else None,
            "in_viewport": _in_viewport(widget, top),
            "text_clipped": _text_clipped(widget),
            "orientation": orientation, "cells_clipped": cells})
    return entries


# ---- capture ----------------------------------------------------------------------------------

def _grab(top):
    return top.grab()


def _settle(app, top):
    """Lay the unshown `top` out: one grab, dropped, then an event pass, where a scroll bar
    the layout no longer needs hides (probe 7u; review S12 FIX-40)."""
    _grab(top)
    app.processEvents()


def _sized(app, top, size):
    """Resize the unshown `top` to `size` and settle it; when the size it has then differs
    (a first resize the screen capped: review S16 FIX-99, measurement M-3), resize and
    settle once more. Returns the log: `requested_size`, `created` (the window existed
    before the first resize), `first` (the size after the first resize), `settled` and,
    after a second resize, `second`."""
    from PySide6.QtCore import Qt

    def now():
        return [top.width(), top.height()]

    log = {"requested_size": list(size),
           "created": bool(top.testAttribute(Qt.WidgetAttribute.WA_WState_Created))}
    top.resize(*size)
    log["first"] = now()
    _settle(app, top)
    log["settled"] = now()
    if log["settled"] != log["requested_size"]:
        top.resize(*size)
        _settle(app, top)
        log["second"] = now()
    return log


def _one_color(image):
    first = image.pixel(0, 0)
    return all(image.pixel(x, y) == first
               for x in range(0, image.width(), 3) for y in range(0, image.height(), 3))


def _tab_into_view(app, top):
    """Send each tab bar of the unshown `top` the show event that scrolls its current tab
    into view (review S13 F8-36; `QTabBar::showEvent`, Qt 6.12.1 `qtabbar.cpp:1683-1691`).
    Called after `_sized`, so the bar has the width of the grab."""
    from PySide6.QtGui import QShowEvent
    from PySide6.QtWidgets import QApplication, QTabBar

    for bar in top.findChildren(QTabBar):
        QApplication.sendEvent(bar, QShowEvent())
    app.processEvents()


def tab_view(top):
    """`(current_tab_rect, tab_scroll_buttons)` of the one `QTabBar` of `top` as `[x, y,
    width, height]` in the coordinates of `top`, or None when `top` holds no tab bar or
    more than one."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QTabBar, QToolButton

    bars = top.findChildren(QTabBar)
    if len(bars) != 1:
        return None
    origin = bars[0].mapTo(top, QPoint(0, 0))
    rects = [bars[0].tabRect(bars[0].currentIndex())] + [
        button.geometry() for button in bars[0].findChildren(QToolButton)
        if not button.isHidden()]
    rects = [[r.x() + origin.x(), r.y() + origin.y(), r.width(), r.height()] for r in rects]
    return rects[0], rects[1:]


def _write(app, out, args, dialog, tab, state, top, state_values, ids=(), not_captured=None,
           resize_log=None, extra=None):
    """Grab `top`, write the image and its sidecar; returns the failure text or None.
    `resize_log`: the log of `_sized` for a dialog. `extra`: top-level sidecar keys of the
    caller (`capabilities` on a Preferences screen)."""
    import PySide6
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QMenu

    stem = "%s_%s_%s_%d%s" % (dialog, tab, state, round(args.scale * 100), args.suffix)
    requested = [top.width(), top.height()]
    if isinstance(top, QMenu):
        # an unshown menu keeps the size of its first grab, and `adjustSize()` caps a window at
        # 2/3 of the screen width (the offscreen screen is 800 px wide)
        requested = [top.sizeHint().width(), top.sizeHint().height()]
        top.resize(top.sizeHint())
    if resize_log is not None:
        requested = resize_log["requested_size"]
    pixmap = _grab(top)
    size = [pixmap.width(), pixmap.height()]
    side = {
        "image": stem + ".png", "step": args.step, "dialog": dialog, "tab": tab, "state": state,
        "scale": args.scale, "platform": app.platformName(), "style": app.style().name(),
        "color_scheme": app.styleHints().colorScheme().name, "qt_version": PySide6.__version__,
        "image_size": size, "device_pixel_ratio": pixmap.devicePixelRatio(),
        "size": [top.width(), top.height()], "requested_size": requested,
        "state_values": state_values}
    if resize_log is not None:
        side["resize_log"] = resize_log
    if isinstance(top, QMenu):
        side["menu_enabled"] = top.isEnabled()  # review S18 FIX-115
    if getattr(args, "tray_spread", None) is not None:
        side["tray_icon_spread"] = args.tray_spread
    font = app.font()
    side["application_font"] = {"family": font.family(), "point_size": font.pointSizeF()}
    side["text_size"] = args.text_size
    side["text_scale_factor"] = args.host_text
    side["high_contrast"] = args.high_contrast
    side["color_scheme_requested"] = args.color_scheme
    palette = app.palette()
    side["palette"] = {key: palette.color(getattr(QPalette.ColorRole, role)).name()
                       for key, role in PALETTE.items()}
    available = top.screen().availableGeometry()
    side["screen"] = [available.width(), available.height()]
    hint, minimum = top.sizeHint(), top.minimumSizeHint()
    side["size_hint"] = [hint.width(), hint.height()]
    side["minimum_size_hint"] = [minimum.width(), minimum.height()]
    if not_captured is not None:
        side["not_captured"] = not_captured
    side.update(extra or {})
    view = None if isinstance(top, QMenu) else tab_view(top)
    if view is not None:
        side["current_tab_rect"], side["tab_scroll_buttons"] = view
    failure = None
    if abs(pixmap.devicePixelRatio() - args.scale) > 0.01:
        failure = "%s: device pixel ratio %r is not the scale %s" % (
            stem, pixmap.devicePixelRatio(), args.scale)
    if isinstance(top, QMenu):
        fits = all(abs(got - want * args.scale) <= 1 for got, want in zip(size, side["size_hint"]))
        if failure is None and not fits:
            failure = "%s: image %r is not sizeHint %r x %s" % (stem, size, side["size_hint"],
                                                               args.scale)
    if failure is None and (pixmap.isNull() or _one_color(pixmap.toImage())):
        failure = "%s: image is one color" % stem
    side["widgets"] = sidecar_widgets(top, ids)
    if not pixmap.save(str(out / (stem + ".png")), "PNG"):
        failure = failure or "%s: image not written" % stem
    (out / (stem + ".widgets.json")).write_text(
        json.dumps(side, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return failure


def _capture_fixture(app, out, args, _rig, _profile):
    from tests.qt.fixtures import about_stub

    failures = []
    for state in STATES:
        dialog = about_stub.build(state)
        on = state == "all_on"
        failures.append(_write(app, out, args, "fixture", "main", state, dialog,
                               {"chk_option": on, "btn_extra": on}))
    return failures


def _capture_tray(app, out, args, rig, profile):
    from PIL import Image

    from variety.core.ui_port import TrayState

    table = json.loads(TABLE.read_text(encoding="utf-8"))
    file = os.path.join(profile, table["file_basename"])
    Image.new("RGB", (64, 48), (70, 110, 160)).save(file, "JPEG")
    port, tray = rig.port, rig.shell.tray
    failures = []
    for state in STATES:
        expected = table["states"][state]
        values = dict(expected["state_values"])
        if values["file"]:
            values["file"] = file
        port.refresh_tray(TrayState(**values))
        skipped = {row["menu"] for row in expected["not_captured"]}
        for tab, attr in TRAY_TABS:
            menu = tray.menu if attr is None else getattr(tray, attr)
            if menu.title() in skipped:
                continue
            failures.append(_write(app, out, args, "tray", tab, state, menu, values))
    return failures


class _SourceTexts:
    """The members an add dialog reads of a source, taken from the source class with no
    instance (the four text members use no state); `validate` accepts any query."""

    def __init__(self, cls):
        for member in ("get_source_name", "get_source_type", "get_ui_instruction",
                       "get_ui_short_instruction"):
            setattr(self, member, lambda member=member: getattr(cls, member)(None))

    def validate(self, query, **_kwargs):
        return query, None


def _build_dialog(name, rig):
    """One unshown dialog of step `7_1`, built as its owner builds it."""
    import importlib

    module, cls, _ui = DIALOGS_71[name]
    cls = getattr(importlib.import_module("variety.qt.dialogs." + module), cls)
    if name == "edit_favorite_operations":
        return cls(FAVORITE_OPERATIONS)
    if name == "add_configurable":
        from variety.plugins.builtin.downloaders.RedditSource import RedditSource

        dialog = cls(rig.scheduler, lambda *args: None)
        dialog.set_source(_SourceTexts(RedditSource))
        return dialog
    if name == "add_wallhaven":
        from variety.plugins.builtin.downloaders.WallhavenSource import WallhavenSource

        dialog = cls("", rig.scheduler, lambda *args: None)
        dialog.set_source(_SourceTexts(WallhavenSource))
        return dialog
    return cls()


def _manifest_ids(ui_file):
    """The Glade ids of `ui_file` and the hand-row ids whose source names it."""
    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))["entries"]
    rows = json.loads(HAND.read_text(encoding="utf-8"))["rows"]
    prefix = "variety/data/ui/%s:" % ui_file
    return ({e["id"] for e in entries if e["file"] == ui_file}
            | {r["id"] for r in rows if r["source"].startswith(prefix)})


def _tray_icons(out):
    """`tray_icon_<name>_<px>.png` for the six bundled icons at each size of `ICON_SIZES`;
    the failure texts."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QIcon

    from variety.qt.tray import ICON_FILES
    from variety_lib import varietyconfig

    failures = []
    for name, file in ICON_FILES.items():
        icon = QIcon(varietyconfig.get_data_file("media", file))
        for px in ICON_SIZES:
            stem = "tray_icon_%s_%d" % (name, px)
            pixmap = icon.pixmap(QSize(px, px), 1.0)
            if (pixmap.width(), pixmap.height()) != (px, px):
                failures.append("%s: %d x %d" % (stem, pixmap.width(), pixmap.height()))
            elif _one_color(pixmap.toImage()):
                failures.append("%s: image is one color" % stem)
            if not pixmap.save(str(out / (stem + ".png")), "PNG"):
                failures.append("%s: image not written" % stem)
    return failures


def _spread(image):
    """The pixels of `image` whose three color channels differ by more than `SPREAD`."""
    count = 0
    for y in range(image.height()):
        for x in range(image.width()):
            color = image.pixelColor(x, y)
            channels = (color.red(), color.green(), color.blue())
            count += color.alpha() > 0 and max(channels) - min(channels) > SPREAD
    return count


def _tray_spread(app):
    """Measurement M-4 (review S16 §3): per tray icon render the `_spread` count, as the
    product renders it (`render`) and with the application font's style strategy
    `NoSubpixelAntialias` (`no_subpixel`; the font is set back after). No file is written."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QFont, QIcon, QPixmapCache

    from variety.qt.tray import ICON_FILES
    from variety_lib import varietyconfig

    def counts():
        QPixmapCache.clear()  # a second render of one file and size comes from the cache
        return {"tray_icon_%s_%d" % (name, px): _spread(
            QIcon(varietyconfig.get_data_file("media", file)).pixmap(QSize(px, px), 1.0).toImage())
            for name, file in ICON_FILES.items() for px in ICON_SIZES}

    out = {"threshold": SPREAD, "render": counts()}
    before = app.font()
    plain = QFont(before)
    plain.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialias)
    app.setFont(plain)
    try:
        out["no_subpixel"] = counts()
    finally:
        app.setFont(before)
        QPixmapCache.clear()
    return out


def _capture_dialogs(app, out, args, rig, _profile):
    failures = []
    if args.fit and args.text_size["effective"] != 1.0:
        return ["fit: the text factor is %r, the fit state is taken at 1.0 only"
                % args.text_size["effective"]]
    if not args.fit:
        failures += _tray_icons(out)
        args.tray_spread = _tray_spread(app)
        app.processEvents()
    for name, (_module, _cls, ui_file) in DIALOGS_71.items():
        ids = _manifest_ids(ui_file)
        busy = name in ALL_ON_71
        skipped = [] if busy else [{"state": "all_on", "rule": NO_ALL_ON}]
        for state in (("fit",) if args.fit else STATES):
            if state == "all_on" and not busy:
                continue
            top = _build_dialog(name, rig)
            try:
                if state == "all_on":
                    top.set_busy(True)
                hint = top.sizeHint()
                log = _sized(app, top, FIT if state == "fit" else (hint.width(), hint.height()))
                values = {"busy": state == "all_on"} if busy else {}
                failures.append(_write(app, out, args, name, "main", state, top, values,
                                       ids=ids, not_captured=skipped, resize_log=log))
            finally:
                top.deleteLater()
    return failures


def _check_cells(view, check=None):
    """The check cells of `view`'s model, one `[row, checked]` per cell; with `check` each
    cell is first set to that state through `setData`, the route of a click."""
    from PySide6.QtCore import Qt

    model, cells = view.model(), []
    for row in range(model.rowCount()):
        for column in range(model.columnCount()):
            index = model.index(row, column)
            if not model.flags(index) & Qt.ItemFlag.ItemIsUserCheckable:
                continue
            if check is not None:
                model.setData(index, Qt.CheckState.Checked if check else Qt.CheckState.Unchecked,
                              Qt.ItemDataRole.CheckStateRole)
            cells.append([row, Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole))
                          == Qt.CheckState.Checked])
    return cells


def _page_values(top, boxes, views):
    """`state_values` of one Preferences page: each check box by id (the filter boxes under
    `filters`), per item view `<id>` (one `[enabled, type]` per row) and `<id>_selected`
    (row numbers), and `status_message`."""
    values, filters = {}, {}
    for box in boxes:
        name = box.objectName()
        (filters if name.startswith("filter_") else values)[name] = box.isChecked()
    if filters:
        values["filters"] = filters
    for view in views:
        model, name = view.model(), view.objectName()
        values[name] = [[checked, model.index(row, 1).data()]
                        for row, checked in _check_cells(view)]
        values[name + "_selected"] = sorted(
            index.row() for index in view.selectionModel().selectedRows())
    values["status_message"] = top.status_message.text()
    return values


def _select_row(view, row=None):
    """Select the whole row `row` of `view` and no other; None clears the selection."""
    from PySide6.QtCore import QItemSelectionModel

    if row is None:
        view.selectionModel().clearSelection()
        return
    view.selectionModel().select(
        view.model().index(row, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect
        | QItemSelectionModel.SelectionFlag.Rows)


def _menu_screens(app, out, args, top, extra=None):
    """The four menu screens of the General page (review S16 FIX-102): `QMenu.grab()` of
    `add_menu` with `internet_enabled` checked and unchecked and of `remove_menu` with the
    row of the type of `RIG_SOURCE` and with the row of the type of `RIG_FOLDER` selected
    (review S18 FIX-115: a Favorites row disables `remove_sources` and with it the menu);
    no `popup`, no `exec`. The box and the selection end as they began."""
    from PySide6.QtWidgets import QCheckBox, QMenu

    def write(state, name, values):
        app.processEvents()
        return _write(app, out, args, "preferences", "general", state,
                      top.findChild(QMenu, name), values, extra=extra)

    failures, box, view = [], top.findChild(QCheckBox, "internet_enabled"), top.sources.view
    was = box.isChecked()
    for state, on in (("add_menu_on", True), ("add_menu_off", False)):
        box.setChecked(on)
        failures.append(write(state, "add_menu", {"internet_enabled": on}))
    box.setChecked(was)
    types = [view.model().index(row, 1).data() for row in range(view.model().rowCount())]
    for state, kind in (("remove_menu_editable", RIG_SOURCE.split("|")[1]),
                        ("remove_menu_local", RIG_FOLDER.split("|")[1])):
        row = types.index(kind)
        _select_row(view, row)
        failures.append(write(state, "remove_menu",
                              {"sources_selected": [row], "selected_type": kind}))
    _select_row(view)
    app.processEvents()
    return failures


def _prefs_state(app, out, args, rig, state, ids):
    """The screens of one state of the Preferences dialog of `rig`, one per page of
    `STEP_TABS`. `all_on` is set on every page before the first grab (measurement M-2)."""
    from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QHeaderView

    top, failures, parts = rig.prefs, [], {}
    for page_id in STEP_TABS[args.step]:
        page = top.pages[page_id]
        # a header shares the model of its view; the popup list of a combo box holds no
        # check cell
        parts[page_id] = (page.findChildren(QCheckBox), [
            view for view in page.findChildren(QAbstractItemView)
            if not isinstance(view, QHeaderView) and _check_cells(view)])
    if state == "all_on":
        if "customize_box" in parts:
            from PySide6.QtWidgets import QComboBox

            from variety.qt.preferences import customize

            customize.copyto_state = lambda folder: ALL_ON_COPYTO
            top.find("folder_chooser_copyto").refresh()  # the chooser holds the triple it read
            top.findChild(QComboBox, "icon").setCurrentIndex(ALL_ON_ICON)
        for boxes, views in parts.values():
            for box in boxes:
                box.setChecked(box.objectName() not in ALL_ON_OFF)
            for view in views:
                _check_cells(view, True)
                _select_row(view, 0)
        # the row-0 selection of the sources table arms the 300 ms thumbnail preview:
        # canceled here, so no preview window is built during the grabs (review S19 F8-61;
        # ER-8 section 3 "Named run" Found 1)
        sources = getattr(top, "sources", None)
        if sources is not None:
            sources.cancel_preview()
    if state == "fit":
        rig.engine.server_options = {"status_message": {"*": FIT_STATUS}}
        top.update_status()
    caps = rig.platform.capabilities()
    extra = {"capabilities": {"lock_screen": bool(caps.lock_screen),
                              "slideshow": bool(caps.slideshow)}}
    for page_id, (boxes, views) in parts.items():
        top.select_page(page_id)
        hint = top.sizeHint()
        log = _sized(app, top, FIT if state == "fit" else (hint.width(), hint.height()))
        _tab_into_view(app, top)
        failures.append(_write(app, out, args, "preferences", PREFS_TABS[page_id], state, top,
                               _page_values(top, boxes, views), ids=ids, not_captured=[],
                               resize_log=log, extra=extra))
        failures += _preview_failures(rig, "preferences_%s_%s" % (PREFS_TABS[page_id], state))
        if state == "defaults" and page_id == "general_tab_box":
            failures += _menu_screens(app, out, args, top, extra)
    return failures


def _preview_failures(rig, where):
    """The failure lines of a Preferences screen that left the sources preview live: a
    pending preview handle, or a thumbnail window of the `Shell` (review S19 F8-61)."""
    out = []
    sources = getattr(rig.prefs, "sources", None)
    if sources is not None and sources._preview is not None:
        out.append("%s: a sources preview is pending" % where)
    if rig.shell._windows.get("thumbs") is not None:
        out.append("%s: a thumbnail window exists after a Preferences screen" % where)
    return out


def _capture_preferences(app, out, args, rig, profile):
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QCheckBox

    from tests.qt import _prefs

    if args.fit and args.text_size["effective"] != 1.0:
        return ["fit: the text factor is %r, the fit state is taken at 1.0 only"
                % args.text_size["effective"]]
    # the hand rows `filter_<name>` and `quote_source_<name>` (review S18 FIX-118)
    ids = ({row["id"] for row in _prefs.entries(STEP_TABS[args.step])}
           | {box.objectName() for box in rig.prefs.findChildren(QCheckBox)
              if box.objectName().startswith(("filter_", "quote_source_"))})
    if args.fit:
        failures = _prefs_state(app, out, args, rig, "fit", ids)
    else:
        failures = _prefs_state(app, out, args, rig, "defaults", ids)
        # `all_on` on a dialog no grab has painted: the windows11 style draws no check mark
        # on a box checked after its first paint in an unshown grab (measurement M-2). The
        # second rig starts from the base font, as the first did.
        scaled = QFont(app.font())
        app.setFont(args.base_font)
        with tempfile.TemporaryDirectory(prefix="variety-capture-") as second:
            fresh = _text_rig(args, second,
                              lock_screen="customize_box" in STEP_TABS[args.step])
            try:
                failures += _prefs_state(app, out, args, fresh, "all_on", ids)
            finally:
                fresh.close()
                app.setFont(scaled)
        app.processEvents()
    return failures + _capture_dialogs(app, out, args, rig, profile)


# ---- step 8_3: the thumbnail window, its context menu, the tray state `thumbs_history` --------

def _thumb_fixture(profile):
    """{`history`, `listed`: (folder, the 12 paths)} under `profile`. A file is a one-color
    PNG of a size of `THUMB_SHAPES`; file `THUMB_MISSING` is absent from the History folder
    and empty in the listed folder. File i is 60 s older than file i - 1."""
    from PySide6.QtGui import QColor, QImage

    out = {}
    for name in ("history", "listed"):
        folder = os.path.join(profile, "thumbs_" + name)
        os.makedirs(folder, exist_ok=True)
        files = [os.path.join(folder, base) for base in THUMB_FILES]
        for i, path in enumerate(files):
            if i != THUMB_MISSING:
                width, height = THUMB_SHAPES[i % len(THUMB_SHAPES)]
                image = QImage(width, height, QImage.Format.Format_RGB32)
                image.fill(QColor.fromHsv(30 * i, 150, 210))
                image.save(path, "PNG")
            elif name == "listed":
                open(path, "wb").close()
            if os.path.exists(path):
                os.utime(path, (THUMB_EPOCH - 60 * i, THUMB_EPOCH - 60 * i))
        out[name] = (folder, files)
    return out


def _thumbs_shown(app, rig, kind, mark=(None, None)):
    """The thumbnail window of `kind`, built through `Shell.thumbs_toggle` with the mark
    `mark` = (file, position), its 12 rows delivered and laid out; None when it does not
    come."""
    from tests.qt import _thumbs

    shell = rig.shell
    shell.thumbs_hide(force=True)
    shell.thumbs_mark_active(*mark)
    shell.thumbs_toggle(kind)

    def ready():
        win = _thumbs.window(shell)
        return (win is not None and win.kind == kind
                and win.model.rowCount() == len(THUMB_FILES))

    if not _thumbs.pump(rig.scheduler, ready, timeout=THUMB_WAIT_S):
        return None
    win = _thumbs.window(shell)
    _thumbs.wait_loaded(rig.scheduler, win)
    _settle(app, win)
    return win


def _thumbs_extra(win):
    """The thumbnail sidecar keys of standard part F."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication

    area = QGuiApplication.primaryScreen().availableGeometry()
    view, model, viewport = win.view, win.model, win.view.viewport()
    bar = view.horizontalScrollBar() if win.horizontal else view.verticalScrollBar()
    length = viewport.width() if win.horizontal else viewport.height()
    rows = []
    for row in range(model.rowCount()):
        index = model.index(row, 0)
        rect = view.visualRect(index)
        origin = viewport.mapTo(win, rect.topLeft())
        pixmap = index.data(Qt.ItemDataRole.DecorationRole)
        start = rect.x() if win.horizontal else rect.y()
        extent = rect.width() if win.horizontal else rect.height()
        rows.append({"file": index.data(model.FileRole),
                     "geometry": [origin.x(), origin.y(), rect.width(), rect.height()],
                     "pixmap_size": [pixmap.width(), pixmap.height()],
                     "active": bool(index.data(model.ActiveRole)),
                     # a row of size 0 is in view when its place is
                     "in_viewport": start + extent > 0 and start < length
                     if extent else 0 <= start <= length})
    return {"kind": win.kind, "position": win.position, "breadth": win.breadth,
            "title": win.windowTitle(),  # an unshown, frameless grab draws none (A3)
            "screen": [area.x(), area.y(), area.width(), area.height()],
            "geometry": [win.x(), win.y(), win.width(), win.height()], "rows": rows,
            "scroll": {"orientation": "horizontal" if win.horizontal else "vertical",
                       "value": bar.value(), "maximum": bar.maximum(),
                       "visible": bar.isVisibleTo(win)}}


def _thumbs_menus(app, out, args, rig, profile, history):
    """The five context menu screens and the three tray screens of `THUMB_TRAY`."""
    from PIL import Image

    from tests.qt import _thumbs
    from variety.core.ui_port import TrayState

    _thumbs.write_ui_conf(profile, THUMB_POSITIONS[0], THUMB_BREADTH, THUMB_LIMIT)
    win = _thumbs_shown(app, rig, "history")
    if win is None:
        return ["thumbs menu: no History window"]
    file = history[THUMB_ACTIVE]
    rig.engine.favs[file] = "both"  # the operation that shows the copy and the move entry
    values = {"file": file, "origin": THUMB_ORIGIN["sourceName"], "favorites": "both"}
    menu = win.context_menu(file)
    failures = [_write(app, out, args, "thumbs", "menu", "main", menu, values)]
    subs = {a.objectName(): a.menu() for a in menu.actions() if a.menu() is not None}
    for name in THUMB_MENUS:
        failures.append(_write(app, out, args, "thumbs", "menu", name, subs[name], values))
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    tray_file = os.path.join(profile, table["file_basename"])
    Image.new("RGB", (64, 48), (70, 110, 160)).save(tray_file, "JPEG")
    tray = rig.shell.tray
    # `thumbs_history` on the three menus; `thumbs_selector` and `thumbs_downloads` on the
    # main menu, whose check marks alone change with the kind (review S19 F8-60)
    for name in (THUMB_TRAY,) + THUMB_TRAY_MAIN:
        state = table["states"][name]
        kind = state["thumbs_showing"]
        if kind != "history" and _thumbs_shown(app, rig, kind) is None:
            failures.append("tray %s: no %s window" % (name, kind))
            continue
        tray_values = dict(state["state_values"], file=tray_file)
        rig.port.refresh_tray(TrayState(**tray_values))
        shown = dict(tray_values, thumbs_showing=kind)
        menus = (("main", tray.menu), ("image", tray.image_menu), ("rating", tray.rating_menu))
        for tab, tray_menu in menus if name == THUMB_TRAY else menus[:1]:
            failures.append(_write(app, out, args, "tray", tab, name, tray_menu, shown))
    return failures


def _capture_thumbs(app, out, args, rig, profile):
    from tests.qt import _thumbs
    from variety.Util import Util

    fixture = _thumb_fixture(profile)
    (_folder, history), (listed_folder, listed) = fixture["history"], fixture["listed"]
    _thumbs.equip(rig.engine, profile, used=history, downloads=listed_folder)
    rig.shell._selector_sources = lambda: ([], [listed_folder], "name")
    files = {"history": history, "downloads": listed, "selector": listed}
    if args.fit:
        screens = [("history", position, "fit%d" % breadth, breadth)
                   for position in THUMB_POSITIONS for breadth in THUMB_FIT]
    elif args.text_size["effective"] != 1.0:
        screens = []  # the strip holds no text
    else:
        screens = [(kind, position, state, THUMB_BREADTH)
                   for kind, position in THUMB_SCREENS for state in STATES]
    failures = []
    # `ThumbsWindow.show` is replaced for the child's whole run (`main`): the window is
    # grabbed unshown
    read_metadata = Util.__dict__["read_metadata"]
    Util.read_metadata = staticmethod(lambda file: dict(THUMB_ORIGIN))
    try:
        for kind, position, state, breadth in screens:
            _thumbs.write_ui_conf(profile, position, breadth, THUMB_LIMIT)
            mark = ((files[kind][THUMB_ACTIVE], THUMB_ACTIVE) if state == "all_on"
                    else (None, None))
            win = _thumbs_shown(app, rig, kind, mark)
            if win is None:
                failures.append("thumbs_%s_%s_%s: no window with %d rows"
                                % (kind, position, state, len(THUMB_FILES)))
                continue
            failures.append(_write(app, out, args, "thumbs", "%s_%s" % (kind, position), state,
                                   win, {"active_row": mark[1]}, extra=_thumbs_extra(win)))
        if not args.fit:
            failures += _thumbs_menus(app, out, args, rig, profile, history)
    finally:
        rig.shell.thumbs_hide(force=True)
        Util.read_metadata = read_metadata
    return failures


def _capture_83(app, out, args, rig, profile):
    from PySide6.QtGui import QFont

    failures = _capture_preferences(app, out, args, rig, profile)
    if args.fit and args.text_size["effective"] != 1.0:
        return failures
    # the thumbnail part runs on the rig of the tray capture (step `6_4`: no slideshow
    # capability, the fixture of the tray table), started from the base font
    scaled = QFont(app.font())
    app.setFont(args.base_font)
    with tempfile.TemporaryDirectory(prefix="variety-capture-") as second:
        fresh = _text_rig(args, second, prefs=False)
        try:
            failures += _capture_thumbs(app, out, args, fresh, second)
        finally:
            fresh.close()
            app.setFont(scaled)
    app.processEvents()
    return failures


CAPTURES = {"fixture": _capture_fixture, "6_4": _capture_tray, "7_1": _capture_dialogs,
            "7_2": _capture_preferences, "7_3": _capture_preferences,
            "8_1": _capture_preferences, "8_2": _capture_preferences, "8_3": _capture_83}


def _text_rig(args, profile, lock_screen=False, prefs=True):
    """The builder's rig at the child's text factor. Sets `args.text_size` (the sidecar key),
    `args.suffix` (the file-name suffix) and `args.host_text` (`text_scale_factor`). Step
    of `STEP_TABS` (`7_2`, `7_3`): the rig of `build_prefs` with the slideshow capability and
    its dialog, built after the text size is applied; step `7_3` adds the quote sources of
    `_prefs.QuoteJumble`. `prefs=False` gives the rig of a step with no Preferences dialog
    (the tray fixture of `6_4`: no slideshow capability) on any step."""
    import types

    from tests.qt import _builder
    from variety.platform.fake import FakePlatform

    follow = args.own_text_size is None
    percent = OWN_TEXT_MIN if follow else args.own_text_size
    prefs = prefs and args.step in STEP_TABS
    if prefs:
        from tests.qt import _prefs
        from variety.Options import Options

        # two configurable sources, as an engine leaves them on the class, and one row of
        # an editable type after the two rows every file holds (review S16 FIX-102)
        sources = [_prefs.ConfigSource("Online", RIG_SOURCE.split("|")[1], True),
                   _prefs.ConfigSource("Local", "localsrc", False)]
        Options.CONFIGURABLE_IMAGE_SOURCES = sources
        Options.IMAGE_SOURCES = list(sources)
        Options.CONFIGURABLE_IMAGE_SOURCES_MAP = {s.get_source_type(): s for s in sources}
        # with the system box unchecked in `all_on` the slider shows the child's factor and
        # the font stays (FIX-101)
        shown = round(args.text_scale * 100) if follow else percent
        conf = ("text_size_percent = %d\n[sources]\nsrc1 = True|favorites|The Favorites folder\n"
                "src2 = True|fetched|The Fetched folder\nsrc3 = %s\nsrc4 = %s\n"
                % (shown, RIG_SOURCE, RIG_FOLDER))
        rig = _builder.build_prefs(profile, conf=conf, slideshow=True, dialog=False,
                                   lock_screen=lock_screen)
        rig.platform.set_text_scale(args.text_scale)
        rig.engine.options.text_size_system = follow
        rig.engine.options.text_size_percent = shown
        if "quotes_box" in STEP_TABS[args.step]:
            rig.engine.jumble = _prefs.QuoteJumble()
    else:
        platform = FakePlatform(profile)
        platform.set_capabilities(lock_screen=False, slideshow=False)
        platform.set_text_scale(args.text_scale)
        rig = _builder.build(profile, platform=platform)
        rig.engine.options = types.SimpleNamespace(text_size_system=follow,
                                                   text_size_percent=percent)
    rig.shell.apply_text_size()
    rig.app.processEvents()  # the font change reaches the menus before the first grab
    if prefs:
        rig.prefs = rig.shell.preferences()
    effective = rig.shell.text_factor()
    args.text_size = {"system": args.text_scale, "follow": follow, "percent": percent,
                      "effective": effective}
    args.suffix = "" if effective == 1.0 else "_t%d" % round(effective * 100)
    args.host_text = None
    if args.platform == "windows":
        import variety.platform.windows.display

        args.host_text = round(variety.platform.windows.display.text_scale() * 100)
    return rig


def _high_contrast(args):
    """The contrast bit of the host on `--platform windows`; False offscreen, no call."""
    if args.platform != "windows":
        return False
    if str(SCRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT.parent))
    import host_state

    return bool(host_state.read_high_contrast()["flags"] & 1)


def _void(args, app=None):
    if args.require_high_contrast and not _high_contrast(args):
        print("capture_screens: void: high_contrast is False under "
              "--require-high-contrast", file=sys.stderr)
        return True
    if app is not None:
        reported = app.styleHints().colorScheme().name
        if scheme_void(args.platform, args.color_scheme, reported):
            print("capture_screens: void: color scheme %s was requested and Qt reports %s"
                  % (args.color_scheme, reported), file=sys.stderr)
            return True
    return False


def _run_scale(args):
    os.environ.update(scale_env(args.scale))  # read when the application is built
    for name in ("QT_FONT_DPI", "QT_USE_PHYSICAL_DPI"):
        os.environ.pop(name, None)
    os.environ["VARIETY_PLATFORM"] = "fake"
    args.high_contrast = _high_contrast(args)
    if _void(args):
        return 1
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    fonts = os.path.join(os.environ.get("WINDIR", ""), "Fonts")
    native_font = (args.step in DIALOG_STEPS and args.platform == "offscreen"
                   and os.path.isdir(fonts))
    if native_font:
        os.environ["QT_QPA_FONTDIR"] = fonts
    platform = args.platform
    if args.fit_config:  # the 640 x 312 offscreen screen of the `fit` child
        platform = "offscreen:configfile=" + args.fit_config
    app = QApplication([str(SCRIPT), "-platform", platform])
    app.setQuitOnLastWindowClosed(False)
    if native_font:
        app.setFont(QFont(*NATIVE_FONT))
    if args.color_scheme != "system":
        app.styleHints().setColorScheme(
            Qt.ColorScheme.Dark if args.color_scheme == "dark" else Qt.ColorScheme.Light)
    app.processEvents()  # a theme change the platform queued lands before the first grab
    if _void(args, app):
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    args.base_font = QFont(app.font())  # the font a rig's `Shell` scales
    # no thumbnail window is shown by a capture child, whatever builds it (review S19
    # F8-61: the sources preview of a Preferences screen showed one for an event loop turn)
    from variety.qt.thumbs.window import ThumbsWindow

    ThumbsWindow.show = lambda self: None
    with tempfile.TemporaryDirectory(prefix="variety-capture-") as profile:
        rig = _text_rig(args, profile)
        try:
            failures = [f for f in CAPTURES[args.step](app, out, args, rig, profile) if f]
        finally:
            rig.close()  # the tray icon is hidden and the base font set again before exit
    for failure in failures:
        print("capture_screens: %s" % failure, file=sys.stderr)
    if _void(args, app):  # the theme or the scheme changed during the grabs
        return 1
    return 1 if failures else 0


def _scales(text):
    """`--scales`: a comma list of `SWEEP` values."""
    try:
        scales = tuple(float(part) for part in text.split(","))
    except ValueError:
        scales = ()
    if not scales or any(scale not in SWEEP for scale in scales):
        raise argparse.ArgumentTypeError(
            "%r: a comma list of %s" % (text, ", ".join(str(scale) for scale in SWEEP)))
    return scales


def _text_scales(text):
    """`--text-scales`: a comma list of `TEXT_SWEEP` values."""
    try:
        scales = tuple(float(part) for part in text.split(","))
    except ValueError:
        scales = ()
    if not scales or any(scale not in TEXT_SWEEP for scale in scales):
        raise argparse.ArgumentTypeError(
            "%r: a comma list of %s" % (text, ", ".join(str(scale) for scale in TEXT_SWEEP)))
    return scales


def _own_text_size(text):
    """`--own-text-size`: an integer percent, `OWN_TEXT_MIN`..`TEXT_SCALE_MAX` × 100."""
    top = int(TEXT_SCALE_MAX * 100)
    try:
        percent = int(text)
    except ValueError:
        percent = None
    if percent is None or not OWN_TEXT_MIN <= percent <= top:
        raise argparse.ArgumentTypeError("%r: an integer from %d to %d" % (text, OWN_TEXT_MIN,
                                                                         top))
    return percent


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capture screens and sidecars (part A).")
    parser.add_argument("--step", required=True, choices=STEPS)
    parser.add_argument("--out", required=True)
    parser.add_argument("--scales", type=_scales, default=SCALES)
    parser.add_argument("--scale", type=float, choices=SWEEP)
    parser.add_argument("--text-scales", type=_text_scales, default=TEXT_SWEEP[:1])
    parser.add_argument("--text-scale", type=float, choices=TEXT_SWEEP, default=TEXT_SWEEP[0])
    parser.add_argument("--own-text-size", type=_own_text_size)
    parser.add_argument("--platform", default="offscreen", choices=("offscreen", "windows"))
    parser.add_argument("--color-scheme", default=COLOR_SCHEMES[0], choices=COLOR_SCHEMES)
    parser.add_argument("--require-high-contrast", action="store_true")
    parser.add_argument("--fit", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--fit-config", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.platform == "windows" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        print("capture_screens: --platform windows refused: the environment holds "
              "QT_QPA_PLATFORM=offscreen (a test or child.py environment); the native "
              "platform is for a named run only", file=sys.stderr)
        return 2
    if args.scale is not None:
        return _run_scale(args)
    out = os.path.abspath(args.out)
    if not args.require_high_contrast and args.platform != "windows":
        return _run_children(args, out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    extra = ["--require-high-contrast"] if args.require_high_contrast else []
    with tempfile.TemporaryDirectory(prefix="capture-", dir=os.path.dirname(out)) as held:
        code = _run_children(args, held, extra)
        if code == 0:
            code = _move_held(held, out)
    return code


def _move_held(held, out):
    """Move every file of `held` into `out`, each move through `host_state.retry` (a sync
    client or a scanner holds a new file open for a moment; review S12 FIX-38). 0, or 1
    when a move still fails: the files this call moved leave `out` and stderr names the
    file."""
    if str(SCRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT.parent))
    import host_state

    os.makedirs(out, exist_ok=True)
    moved = []
    for name in sorted(os.listdir(held)):
        source, target = os.path.join(held, name), os.path.join(out, name)
        try:
            host_state.retry(lambda: shutil.move(source, target))
        except OSError as e:
            for path in moved + [target]:
                if os.path.isfile(path):
                    os.remove(path)
            print("capture_screens: %s not moved to %s: %s: %s"
                  % (name, out, type(e).__name__, e), file=sys.stderr)
            return 1
        moved.append(target)
    return 0


def _run_children(args, out, extra=()):
    """One child per scale × text scale, writing into `out`; the first non-zero code."""
    rest = ["--step", args.step, "--out", out, "--platform", args.platform,
            "--color-scheme", args.color_scheme, *extra]
    if args.own_text_size is not None:
        rest += ["--own-text-size", str(args.own_text_size)]
    env = dict(os.environ, VARIETY_PLATFORM="fake")
    for scale in args.scales:
        for text_scale in args.text_scales:
            tail = rest + ["--text-scale", str(text_scale)]
            code = subprocess.run(child_argv(args.platform, scale, tail), cwd=str(CLONE),
                                  env=env).returncode
            if code:
                return code
            effective = (text_scale if args.own_text_size is None
                         else args.own_text_size / 100.0)
            if args.step not in DIALOG_STEPS or effective != 1.0:
                continue
            with tempfile.TemporaryDirectory(prefix="capture-fit-") as folder:
                try:
                    fit = _fit_arguments(args.platform, scale, folder)
                except ValueError as e:
                    print("capture_screens: fit: %s" % e, file=sys.stderr)
                    return 1
                code = subprocess.run(child_argv(args.platform, scale, tail + fit),
                                      cwd=str(CLONE), env=env).returncode
            if code:
                return code
    return 0


def _fit_arguments(platform, scale, folder):
    """The argv tail of the `fit` child. Offscreen: a screen config of `FIT` x `scale` device
    pixels (`scale_env` divides it by `scale`: `FIT` logical, probe 7q) written to `folder`
    and named by a path relative to the clone; a path that holds a colon raises
    `ValueError` (probe 7d: a drive-letter path kills the process)."""
    if platform != "offscreen":
        return ["--fit"]
    width, height = round(FIT[0] * scale), round(FIT[1] * scale)
    path = os.path.join(folder, "screen_%dx%d.json" % (width, height))
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"screens": [{"name": "fit", "x": 0, "y": 0, "width": width,
                                "height": height, "logicalDpi": 96, "logicalBaseDpi": 96,
                                "dpr": 1}]}, f)
    config = os.path.relpath(path, str(CLONE)).replace(os.sep, "/")
    if ":" in config:
        raise ValueError("offscreen config path %r holds a colon" % config)
    return ["--fit", "--fit-config", config]


if __name__ == "__main__":
    sys.exit(main())
