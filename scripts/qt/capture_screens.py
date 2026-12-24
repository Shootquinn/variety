r"""Screen capture for the visual gates (TP-6.4b; `tests/qt/affordance_standard.md` part A;
DR-15; Manager Step 6 open §4 item 15, P-5).

Usage: capture_screens.py --step {fixture,6_4} --out DIR [--scales A,B,...] [--scale S]
       [--text-scales A,B,...] [--own-text-size P] [--platform {offscreen,windows}]
       [--color-scheme {light,dark,system}] [--require-high-contrast]

Writes `{dialog}_{tab}_{state}_{scale}.png` and, beside each, `.widgets.json` (the sidecar of
part A) into DIR. `--step fixture`: the dialog of `tests/qt/fixtures/about_stub.py` in both
states. `--step 6_4`: the tray menu and its Image and Quote submenus, each state of
`tests/qt/tray_expected_states.json` built from its `state_values` (`file` → a JPEG named
`file_basename` in a temp profile); a menu listed under `not_captured` is skipped. The tray is
the one of the `Shell` that `tests/qt/_builder.py` `build(<profile>)` makes (its `FakeEngine`,
a `QtUIPort`, a `FakePlatform`).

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
False offscreen with no Win32 call. With `--require-high-contrast` the children write to a
temporary folder beside `--out` and the files move to `--out` only when every child exits
0; a child whose `high_contrast` is False at either read makes the set void: exit 1, no
file kept.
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
STEPS = ("fixture", "6_4")
TRAY_TABS = (("main", None), ("image", "image_menu"), ("quote", "quotes_menu"))


def child_argv(platform, scale, rest):
    """The argv of one scale child: through `child.py` offscreen, plain in a named run."""
    head = [sys.executable, str(CHILD)] if platform == "offscreen" else [sys.executable]
    return head + [str(SCRIPT), "--scale", str(scale), *rest]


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
            "enabled": action.isEnabled(),
            "geometry": [rect.x(), rect.y(), rect.width(), rect.height()],
            "class": type(action).__name__, "kind": kind,
            "checked": action.isChecked() if action.isCheckable() else None})
    return entries


def _text(widget):
    for name in ("text", "title"):
        member = getattr(widget, name, None)
        if callable(member):
            return member()
    return ""


def sidecar_widgets(top):
    """The sidecar `widgets` list of a menu (one entry per visible action) or of any other
    top-level (one entry per child widget with `isVisibleTo(top)`)."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QMenu, QWidget

    if isinstance(top, QMenu):
        return _menu_entries(top)
    entries = []
    for widget in top.findChildren(QWidget):
        if not widget.isVisibleTo(top):
            continue
        origin = widget.mapTo(top, QPoint(0, 0))
        checkable = getattr(widget, "isCheckable", None)
        entries.append({
            "objectName": widget.objectName(), "text": _text(widget),
            "enabled": widget.isEnabled(),
            "geometry": [origin.x(), origin.y(), widget.width(), widget.height()],
            "class": type(widget).__name__, "kind": None,
            "checked": widget.isChecked() if checkable is not None and checkable() else None})
    return entries


# ---- capture ----------------------------------------------------------------------------------

def _grab(top):
    return top.grab()


def _one_color(image):
    first = image.pixel(0, 0)
    return all(image.pixel(x, y) == first
               for x in range(0, image.width(), 3) for y in range(0, image.height(), 3))


def _write(app, out, args, dialog, tab, state, top, state_values):
    """Grab `top`, write the image and its sidecar; returns the failure text or None."""
    import PySide6
    from PySide6.QtWidgets import QMenu

    stem = "%s_%s_%s_%d%s" % (dialog, tab, state, round(args.scale * 100), args.suffix)
    if isinstance(top, QMenu):
        # an unshown menu keeps the size of its first grab, and `adjustSize()` caps a window at
        # 2/3 of the screen width (the offscreen screen is 800 px wide)
        top.resize(top.sizeHint())
    pixmap = _grab(top)
    size = [pixmap.width(), pixmap.height()]
    side = {
        "image": stem + ".png", "step": args.step, "dialog": dialog, "tab": tab, "state": state,
        "scale": args.scale, "platform": app.platformName(), "style": app.style().name(),
        "color_scheme": app.styleHints().colorScheme().name, "qt_version": PySide6.__version__,
        "image_size": size, "device_pixel_ratio": pixmap.devicePixelRatio(),
        "state_values": state_values}
    font = app.font()
    side["application_font"] = {"family": font.family(), "point_size": font.pointSizeF()}
    side["text_size"] = args.text_size
    side["text_scale_factor"] = args.host_text
    side["high_contrast"] = args.high_contrast
    failure = None
    if abs(pixmap.devicePixelRatio() - args.scale) > 0.01:
        failure = "%s: device pixel ratio %r is not the scale %s" % (
            stem, pixmap.devicePixelRatio(), args.scale)
    if isinstance(top, QMenu):
        hint = top.sizeHint()
        side["size_hint"] = [hint.width(), hint.height()]
        fits = all(abs(got - want * args.scale) <= 1 for got, want in zip(size, side["size_hint"]))
        if failure is None and not fits:
            failure = "%s: image %r is not sizeHint %r x %s" % (stem, size, side["size_hint"],
                                                               args.scale)
    if failure is None and (pixmap.isNull() or _one_color(pixmap.toImage())):
        failure = "%s: image is one color" % stem
    side["widgets"] = sidecar_widgets(top)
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


CAPTURES = {"fixture": _capture_fixture, "6_4": _capture_tray}


def _text_rig(args, profile):
    """The builder's rig at the child's text factor. Sets `args.text_size` (the sidecar key),
    `args.suffix` (the file-name suffix) and `args.host_text` (`text_scale_factor`)."""
    import types

    from tests.qt import _builder
    from variety.platform.fake import FakePlatform

    platform = FakePlatform(profile)
    platform.set_capabilities(lock_screen=False, slideshow=False)
    platform.set_text_scale(args.text_scale)
    rig = _builder.build(profile, platform=platform)
    follow = args.own_text_size is None
    percent = OWN_TEXT_MIN if follow else args.own_text_size
    rig.engine.options = types.SimpleNamespace(text_size_system=follow,
                                               text_size_percent=percent)
    rig.shell.apply_text_size()
    rig.app.processEvents()  # the font change reaches the menus before the first grab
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


def _void(args):
    if args.require_high_contrast and not _high_contrast(args):
        print("capture_screens: void: high_contrast is False under "
              "--require-high-contrast", file=sys.stderr)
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
    from PySide6.QtWidgets import QApplication

    app = QApplication([str(SCRIPT), "-platform", args.platform])
    app.setQuitOnLastWindowClosed(False)
    if args.color_scheme != "system":
        app.styleHints().setColorScheme(
            Qt.ColorScheme.Dark if args.color_scheme == "dark" else Qt.ColorScheme.Light)
    app.processEvents()  # a theme change the platform queued lands before the first grab
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="variety-capture-") as profile:
        rig = _text_rig(args, profile)
        try:
            failures = [f for f in CAPTURES[args.step](app, out, args, rig, profile) if f]
        finally:
            rig.close()  # the tray icon is hidden and the base font set again before exit
    for failure in failures:
        print("capture_screens: %s" % failure, file=sys.stderr)
    if _void(args):  # the theme went off during the grabs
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
    args = parser.parse_args(argv)
    if args.platform == "windows" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        print("capture_screens: --platform windows refused: the environment holds "
              "QT_QPA_PLATFORM=offscreen (a test or child.py environment); the native "
              "platform is for a named run only", file=sys.stderr)
        return 2
    if args.scale is not None:
        return _run_scale(args)
    out = os.path.abspath(args.out)
    if not args.require_high_contrast:
        return _run_children(args, out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="capture-", dir=os.path.dirname(out)) as held:
        code = _run_children(args, held, ["--require-high-contrast"])
        if code == 0:
            os.makedirs(out, exist_ok=True)
            for name in sorted(os.listdir(held)):
                shutil.move(os.path.join(held, name), os.path.join(out, name))
    return code


def _run_children(args, out, extra=()):
    """One child per scale × text scale, writing into `out`; the first non-zero code."""
    rest = ["--step", args.step, "--out", out, "--platform", args.platform,
            "--color-scheme", args.color_scheme, *extra]
    if args.own_text_size is not None:
        rest += ["--own-text-size", str(args.own_text_size)]
    for scale in args.scales:
        for text_scale in args.text_scales:
            code = subprocess.run(
                child_argv(args.platform, scale, rest + ["--text-scale", str(text_scale)]),
                cwd=str(CLONE), env=dict(os.environ, VARIETY_PLATFORM="fake")).returncode
            if code:
                return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
