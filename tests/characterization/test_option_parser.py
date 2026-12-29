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

"""Command-line option parser (37 cases). All INV."""

import pytest

from variety.VarietyOptionParser import parse_options

ALL_DESTS = {
    "profile", "verbose", "quit", "show_current", "show_meta", "set_wallpaper", "next",
    "previous", "fast_forward", "trash", "favorite", "movefavorite", "pause", "resume",
    "toggle_pause", "toggle_no_effects", "quotes_next", "quotes_previous",
    "quotes_fast_forward", "quotes_toggle_pause", "quotes_save_favorite", "history",
    "downloads", "preferences", "selector", "set_options",
}

# (dest, argv by primary flag, expected value)
PRIMARY = [
    ("profile", ["--profile", "x"], "x"),
    ("verbose", ["-v"], 1),
    ("quit", ["--quit"], True),
    ("show_current", ["--get"], True),
    ("show_meta", ["--meta"], True),
    ("set_wallpaper", ["--set", "f"], "f"),
    ("next", ["--next"], True),
    ("previous", ["--previous"], True),
    ("fast_forward", ["--fast-forward"], True),
    ("trash", ["--trash"], True),
    ("favorite", ["--favorite"], True),
    ("movefavorite", ["--move-to-favorites"], True),
    ("pause", ["--pause"], True),
    ("resume", ["--resume"], True),
    ("toggle_pause", ["--toggle-pause"], True),
    ("toggle_no_effects", ["--toggle-no-effects"], True),
    ("quotes_next", ["--quotes-next"], True),
    ("quotes_previous", ["--quotes-previous"], True),
    ("quotes_fast_forward", ["--quotes-fast-forward"], True),
    ("quotes_toggle_pause", ["--quotes-toggle-pause"], True),
    ("quotes_save_favorite", ["--quotes-save-favorite"], True),
    ("history", ["--history"], True),
    ("downloads", ["--downloads"], True),
    ("preferences", ["--preferences"], True),
    ("selector", ["--selector"], True),
    ("set_options", ["--set-option", "k", "v"], [("k", "v")]),
]


# ------------------------------------------------------------------ P-01 (26)


@pytest.mark.parametrize("dest, argv, expected", PRIMARY, ids=[p[0] for p in PRIMARY])
def test_p01_primary_flag_sets_dest(dest, argv, expected):
    options, args = parse_options(argv)
    assert (getattr(options, dest), args) == (expected, [])


# ------------------------------------------------------------------ P-02 (1)


def test_p02_aliases_map_to_primary_dest():
    aliases = [
        (["--get-wallpaper"], "show_current", True),
        (["--current"], "show_current", True),
        (["--show-current"], "show_current", True),
        (["--set-wallpaper", "f"], "set_wallpaper", "f"),
        (["-n"], "next", True),
        (["-p"], "previous", True),
        (["-t"], "trash", True),
        (["-f"], "favorite", True),
        (["-q"], "quit", True),
        (["--show-preferences"], "preferences", True),
        (["--show-selector"], "selector", True),
        (["-vv"], "verbose", 2),
    ]
    got = {argv[0]: getattr(parse_options(argv)[0], dest) for argv, dest, _ in aliases}
    assert got == {argv[0]: value for argv, _, value in aliases}


# ------------------------------------------------------------------ P-03 (1)


def test_p03_defaults():
    options, args = parse_options([])
    values = vars(options)
    store_true = ALL_DESTS - {"profile", "verbose", "set_wallpaper", "set_options"}
    assert {d: values[d] for d in store_true} == {d: None for d in store_true}
    assert (values["verbose"], values["profile"], values["set_wallpaper"], values["set_options"], args) == (
        0, None, None, None, [])


# ------------------------------------------------------------------ P-04 (1)


def test_p04_set_option_pairs_in_order():
    options, _ = parse_options(["--set-option", "a", "b", "--set-option", "c", "d"])
    assert options.set_options == [("a", "b"), ("c", "d")]


# ------------------------------------------------------------------ P-05 (1)


def test_p05_free_arguments_in_order():
    _, args = parse_options(["C:/img/b.jpg", "--next", "http://example.com/a.jpg", "C:\\img\\a.jpg"])
    assert args == ["C:/img/b.jpg", "http://example.com/a.jpg", "C:\\img\\a.jpg"]


# ------------------------------------------------------------------ P-06 (4)


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--next", "--previous"], id="next_previous"),
        pytest.param(["--trash", "--favorite"], id="trash_favorite"),
        pytest.param(["--pause", "--resume"], id="pause_resume"),
        pytest.param(["--quotes-next", "--quotes-previous"], id="quotes_next_previous"),
    ],
)
def test_p06_mutually_exclusive_exit_2(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        parse_options(argv)
    assert exc.value.code == 2
    assert "mutually exclusive" in capsys.readouterr().err


# ------------------------------------------------------------------ P-07 (2)


def test_p07_no_report_unknown_option_value_error():
    with pytest.raises(ValueError, match="no such option: --bogus"):
        parse_options(["--bogus"], report_errors=False)


def test_p07_no_report_exclusive_pair_accepted():
    options, _ = parse_options(["--next", "--previous"], report_errors=False)
    assert (options.next, options.previous) == (True, True)


# ------------------------------------------------------------------ P-08 (1)


def test_p08_exactly_26_dests():
    options, _ = parse_options([])
    assert set(vars(options)) == ALL_DESTS
    assert len(ALL_DESTS) == 26
