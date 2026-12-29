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

"""Command dispatch (C-01..C-07). All cases INV.

Source: variety/VarietyWindow.py process_command (:2476-2566) and
variety/VarietyOptionParser.py. Every handler, Options.set_options and
GObject.timeout_add are recorded through `_subject.dispatch`; timers run
synchronously, so the recorded order is the order upstream would run them.
"""

import json

import pytest

from tests.characterization import _subject

T1 = ("timeout_add", (1,), {})  # command delay when not initial (:2554)


def _subject_with_current(tmp_path):
    current = str(tmp_path / "current.jpg")
    return _subject.make_engine_subject(current=current), current


# id, argv, handler calls after the command timer
C01_ROWS = [
    ("set_wallpaper", ["--set", "C:/img/a.jpg"], [("set_wallpaper", ("C:/img/a.jpg",), {})]),
    ("next", ["--next"], [("next_wallpaper", (), {})]),
    ("previous", ["--previous"], [("prev_wallpaper", (), {})]),
    ("fast_forward", ["--fast-forward"], [("next_wallpaper", (), {"bypass_history": True})]),
    ("trash", ["--trash"], [("move_to_trash", (), {})]),
    ("favorite", ["--favorite"], [("copy_to_favorites", (), {})]),
    ("movefavorite", ["--move-to-favorites"], [("move_to_favorites", (), {})]),
    ("pause", ["--pause"], [("on_pause_resume", (), {"change_enabled": False})]),
    ("resume", ["--resume"], [("on_pause_resume", (), {"change_enabled": True})]),
    ("toggle_pause", ["--toggle-pause"], [("on_pause_resume", (), {})]),
    ("toggle_no_effects", ["--toggle-no-effects"], [("toggle_no_effects", (True,), {})]),
    ("history", ["--history"], [("show_hide_history", (), {})]),
    ("downloads", ["--downloads"], [("show_hide_downloads", (), {})]),
    ("selector", ["--selector"], [("show_hide_wallpaper_selector", (), {})]),
    ("preferences", ["--preferences"], [("on_mnu_preferences_activate", (), {})]),
    ("quotes_next", ["--quotes-next"], [("next_quote", (), {})]),
    ("quotes_previous", ["--quotes-previous"], [("prev_quote", (), {})]),
    ("quotes_fast_forward", ["--quotes-fast-forward"], [("next_quote", (), {"bypass_history": True})]),
    ("quotes_toggle_pause", ["--quotes-toggle-pause"], [("on_quotes_pause_resume", (), {})]),
    ("quotes_save_favorite", ["--quotes-save-favorite"], [("quote_save_to_favorites", (), {})]),
]


@pytest.mark.parametrize("argv,handlers", [pytest.param(a, h, id=i) for i, a, h in C01_ROWS])
def test_c01_dispatch(tmp_path, argv, handlers):
    """C-01 (INV): the 20 handler dests; not initial; return value ''."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(argv, initial_run=False, subject=s)
    assert rv == ""
    assert calls == [T1] + handlers


def test_c01_dispatch_quit(tmp_path):
    """C-01[quit] (INV): on_quit, returns None, nothing scheduled."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["--quit"], subject=s)
    assert rv is None
    assert calls == [("on_quit", (), {})]


def test_c01_dispatch_set_options(tmp_path):
    """C-01[set_options] (INV): Options.set_options(list of pairs), then reload_config, then the timer."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(
        ["--set-option", "icon", "Dark", "--set-option", "clock_enabled", "True"], subject=s)
    assert rv == ""
    assert calls == [
        ("Options.set_options", ([("icon", "Dark"), ("clock_enabled", "True")],), {}),
        ("reload_config", (), {}),
        T1,
    ]


def test_c01_dispatch_show_meta(tmp_path):
    """C-01[show_meta] (INV): JSON of the current wallpaper's metadata."""
    s, current = _subject_with_current(tmp_path)
    meta = {"sourceName": "a", "headline": "Ünïcode"}
    reads = _subject.patch_metadata({current: meta})
    rv, calls = _subject.dispatch(["--meta"], subject=s)
    assert rv == json.dumps(meta)
    assert reads == [current]
    assert calls == [T1]


def test_c01_dispatch_show_current(tmp_path):
    """C-01[show_current] (INV): returns `current`."""
    s, current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["--current"], subject=s)
    assert rv == current
    assert calls == [T1]


def test_c02_free_args_not_initial(tmp_path):
    """C-02 (INV): free args → process_urls(args) at once."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["https://example.invalid/a.jpg", "C:/img/b.jpg"], subject=s)
    assert rv == ""
    assert calls == [("process_urls", (["https://example.invalid/a.jpg", "C:/img/b.jpg"],), {}), T1]


def test_c02_free_args_initial(tmp_path):
    """C-02 (INV): initial run → process_urls scheduled with delay 5000; command delay 3000."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["https://example.invalid/a.jpg"], initial_run=True, subject=s)
    assert rv == ""
    assert calls == [
        ("timeout_add", (5000,), {}),
        ("process_urls", (["https://example.invalid/a.jpg"],), {}),
        ("timeout_add", (3000,), {}),
    ]


def _chain(tmp_path, flags_and_expected):
    """Dispatch successively shorter flag lists; return the handler calls of each run."""
    got = []
    for flags, _expected in flags_and_expected:
        s, _current = _subject_with_current(tmp_path)
        _rv, calls = _subject.dispatch(flags, subject=s)
        got.append([c for c in calls if c != T1])
    return got, [e for _f, e in flags_and_expected]


def test_c03_precedence_wallpaper(tmp_path):
    """C-03 (INV): set_wallpaper > fast_forward > next > previous."""
    got, expected = _chain(tmp_path, [
        (["--set", "C:/img/a.jpg", "--fast-forward", "--next", "--previous"],
         [("set_wallpaper", ("C:/img/a.jpg",), {})]),
        (["--fast-forward", "--next", "--previous"], [("next_wallpaper", (), {"bypass_history": True})]),
        (["--next", "--previous"], [("next_wallpaper", (), {})]),
        (["--previous"], [("prev_wallpaper", (), {})]),
    ])
    assert got == expected


def test_c03_precedence_favorites(tmp_path):
    """C-03 (INV): trash > favorite > movefavorite."""
    got, expected = _chain(tmp_path, [
        (["--trash", "--favorite", "--move-to-favorites"], [("move_to_trash", (), {})]),
        (["--favorite", "--move-to-favorites"], [("copy_to_favorites", (), {})]),
        (["--move-to-favorites"], [("move_to_favorites", (), {})]),
    ])
    assert got == expected


def test_c03_precedence_pause(tmp_path):
    """C-03 (INV): pause > resume > toggle_pause."""
    got, expected = _chain(tmp_path, [
        (["--pause", "--resume", "--toggle-pause"], [("on_pause_resume", (), {"change_enabled": False})]),
        (["--resume", "--toggle-pause"], [("on_pause_resume", (), {"change_enabled": True})]),
        (["--toggle-pause"], [("on_pause_resume", (), {})]),
    ])
    assert got == expected


def test_c03_precedence_quotes(tmp_path):
    """C-03 (INV): quotes_fast_forward > quotes_next > quotes_previous."""
    got, expected = _chain(tmp_path, [
        (["--quotes-fast-forward", "--quotes-next", "--quotes-previous"],
         [("next_quote", (), {"bypass_history": True})]),
        (["--quotes-next", "--quotes-previous"], [("next_quote", (), {})]),
        (["--quotes-previous"], [("prev_quote", (), {})]),
    ])
    assert got == expected


def test_c04_initial_run_ignores_trash_favorite(tmp_path):
    """C-04 (INV): on the initial run trash/favorite/movefavorite are ignored."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["--trash", "--favorite", "--move-to-favorites"], initial_run=True, subject=s)
    assert rv == ""
    assert calls == [("timeout_add", (3000,), {})]


def test_c04_command_delay(tmp_path):
    """C-04 (INV): command delay 3000 on the initial run, 1 otherwise."""
    s, _current = _subject_with_current(tmp_path)
    _rv, initial = _subject.dispatch(["--next"], initial_run=True, subject=s)
    s2, _current = _subject_with_current(tmp_path)
    _rv, later = _subject.dispatch(["--next"], initial_run=False, subject=s2)
    assert initial == [("timeout_add", (3000,), {}), ("next_wallpaper", (), {})]
    assert later == [T1, ("next_wallpaper", (), {})]


def test_c05_quit_returns_early(tmp_path):
    """C-05 (INV): --quit with other flags and free args → on_quit only, None."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(
        ["--quit", "--next", "--set-option", "icon", "Dark", "https://example.invalid/a.jpg"], subject=s)
    assert rv is None
    assert calls == [("on_quit", (), {})]


def test_c06_meta_read_raises(tmp_path):
    """C-06 (INV): --meta with the metadata read raising → ''."""
    s, current = _subject_with_current(tmp_path)
    _subject.patch_metadata({current: ValueError("unreadable")})
    rv, calls = _subject.dispatch(["--meta"], subject=s)
    assert rv == ""
    assert calls == [T1]


def test_c06_no_flags(tmp_path):
    """C-06 (INV): no flags → '' and only the command timer."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch([], subject=s)
    assert rv == ""
    assert calls == [T1]


def test_c07_unknown_flag(tmp_path):
    """C-07 (INV): unknown flag → None, no handler (ValueError from the parser swallowed at :2564)."""
    s, _current = _subject_with_current(tmp_path)
    rv, calls = _subject.dispatch(["--no-such-flag", "--next"], subject=s)
    assert rv is None
    assert calls == []
