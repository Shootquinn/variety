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

"""W-01..W-19: VarietyWindow behavior groups (history, queues, filters, favorites).

Every case is INV (green on unmodified upstream at 07dab4c); DELTAS.md records
each change. Subjects, patches and recorders come from _subject only.
Line references are VarietyWindow.py at 07dab4c.
"""

import os
import stat

import pytest

from tests.characterization import _subject
from variety.Options import Options

ST = Options.SourceType


# --------------------------------------------------------------- doubles


class FakeQuotes:
    """Quotes engine double: each call returns a tagged quote and is logged."""

    def __init__(self):
        self.calls = []

    def _q(self, name):
        self.calls.append(name)
        return {"quote": name, "author": None}

    def next_quote(self):
        return self._q("next_quote")

    def prev_quote(self):
        return self._q("prev_quote")

    def change_quote(self):
        return self._q("change_quote")

    def bypass_history(self):
        self.calls.append("bypass_history")


class FakeDownloader:
    """Downloader double: `state` dict, `save_state` counted, not a refresher."""

    def __init__(self, unseen):
        self.state = {"unseen_downloads": list(unseen)}
        self.saved = 0

    def save_state(self):
        self.saved += 1

    def is_refresher(self):
        return False


# --------------------------------------------------------------- helpers


def _files(root, *names):
    """Create empty readable files under root; return their absolute paths."""
    os.makedirs(root, exist_ok=True)
    out = []
    for n in names:
        p = os.path.join(root, n)
        with open(p, "wb"):
            pass
        out.append(p)
    return out


def _filters_off(opts):
    opts.min_rating_enabled = False
    opts.name_regex_enabled = False
    opts.use_landscape_enabled = False
    opts.min_size_enabled = False
    opts.desired_color_enabled = False
    opts.lightness_enabled = False
    opts.safe_mode = False
    return opts


def _colors(lightness, rgb=(10, 20, 30), w=100, h=100):
    return (100, [(100, rgb)], lightness, w, h)


# ------------------------------------------------- W-01..W-06 history moves


def test_w01_next_at_position_gt_0():
    """W-01 (INV, :1649-1656): position − 1, set_wp_throttled(used[pos]), quote advanced."""
    q = FakeQuotes()
    s = _subject.make_engine_subject(used=["a", "b", "c"], position=1, quotes_engine=q)
    s.options.quotes_enabled = True
    rec = _subject.ui(s)
    s.next_wallpaper()
    assert s.position == 0
    assert [(c.name, c.args) for c in rec.calls] == [("set_wp_throttled", ("a",))]
    assert q.calls == ["next_quote"]
    assert s.quote == {"quote": "next_quote", "author": None}
    assert s.auto_changed is True


def test_w02_next_at_0_changes():
    """W-02 (INV, :1657-1661): at position 0 → change_wallpaper()."""
    s = _subject.make_engine_subject(used=["a", "b"], position=0)
    rec = _subject.ui(s)
    _subject.record_engine(s, "change_wallpaper", recorder=rec)
    s.next_wallpaper()
    assert [(c.name, c.args, c.kwargs) for c in rec.calls] == [("change_wallpaper", (), {})]
    assert s.position == 0


def test_w03_next_bypass_history():
    """W-03 (INV, :1657-1661): bypass_history → position 0, quotes bypass, change_wallpaper."""
    q = FakeQuotes()
    s = _subject.make_engine_subject(used=["a", "b", "c"], position=2, quotes_engine=q)
    s.options.quotes_enabled = True
    rec = _subject.ui(s)
    _subject.record_engine(s, "change_wallpaper", recorder=rec)
    s.next_wallpaper(bypass_history=True)
    assert s.position == 0
    assert q.calls == ["bypass_history"]
    assert rec.names() == ["change_wallpaper"]


@pytest.mark.parametrize("case", ["back", "end"])
def test_w04_prev(case):
    """W-04 (INV, :1639-1647): position + 1; at the end of history no-op (quote still moves back)."""
    q = FakeQuotes()
    pos = 0 if case == "back" else 2
    s = _subject.make_engine_subject(used=["a", "b", "c"], position=pos, quotes_engine=q)
    s.options.quotes_enabled = True
    rec = _subject.ui(s)
    s.prev_wallpaper()
    assert q.calls == ["prev_quote"]
    if case == "back":
        assert s.position == 1
        assert [(c.name, c.args) for c in rec.calls] == [("set_wp_throttled", ("b",))]
    else:
        assert s.position == 2
        assert rec.calls == []


@pytest.mark.parametrize("case", ["valid", "out_of_range"])
def test_w05_move_to_history_position(case):
    """W-05 (INV, :1670-1679): valid → position set, auto_changed False; out of range → no change."""
    s = _subject.make_engine_subject(used=["a", "b", "c"], position=0, auto_changed=True)
    rec = _subject.ui(s)
    if case == "valid":
        s.move_to_history_position(2)
        assert s.position == 2
        assert s.auto_changed is False
        assert [(c.name, c.args) for c in rec.calls] == [("set_wp_throttled", ("c",))]
    else:
        s.move_to_history_position(3)
        s.move_to_history_position(-1)
        assert s.position == 0
        assert s.auto_changed is True
        assert rec.calls == []


@pytest.mark.parametrize("case", ["back_in_history", "at_0"])
def test_w06_next_image_same_quote(case):
    """W-06 (INV, :1663-1668): position > 0 → position − 1; at 0 → change_wallpaper(keep_quote=True)."""
    q = FakeQuotes()
    s = _subject.make_engine_subject(
        used=["a", "b"], position=1 if case == "back_in_history" else 0, quotes_engine=q)
    s.options.quotes_enabled = True
    rec = _subject.ui(s)
    _subject.record_engine(s, "change_wallpaper", recorder=rec)
    s.next_image_same_quote()
    assert q.calls == []
    if case == "back_in_history":
        assert s.position == 0
        assert [(c.name, c.args) for c in rec.calls] == [("set_wp_throttled", ("a",))]
    else:
        assert [(c.name, c.args, c.kwargs) for c in rec.calls] == [
            ("change_wallpaper", (), {"keep_quote": True})]


# ----------------------------------------------------------- W-07 set_wallpaper


@pytest.fixture
def wp(tmp_path):
    """Readable images a, b, c, d under tmp; metadata patched to none."""
    _subject.patch_metadata({})
    return _files(str(tmp_path / "img"), "a.jpg", "b.jpg", "c.jpg", "d.jpg")


@pytest.mark.parametrize("case", ["truncate", "at_front", "cap_1000", "unreadable",
                                  "current_not_refreshable", "unseen_removed"])
def test_w07_set_wallpaper(case, wp, tmp_path):
    """W-07 (INV, :1784-1816)."""
    a, b, c, d = wp
    timers = _subject.sync_timers(run=False)
    if case == "truncate":
        # Forward history (entries before position) is dropped; the new image goes in front.
        s = _subject.make_engine_subject(used=[a, b, c], position=1)
        rec = _subject.ui(s)
        s.set_wallpaper(d)
        assert s.used == [d, b, c]
        assert s.position == 0
        assert [(x.name, x.args) for x in rec.calls] == [
            ("refresh_thumbs_history", (d, False)), ("set_wp_throttled", (d,))]
    elif case == "at_front":
        s = _subject.make_engine_subject(used=[a, b], position=0)
        rec = _subject.ui(s)
        s.set_wallpaper(a, auto_changed=True)
        assert s.used == [a, b]
        assert rec.names() == ["set_wp_throttled"]
        assert s.auto_changed is True
    elif case == "cap_1000":
        old = ["x%04d.jpg" % i for i in range(1000)]
        s = _subject.make_engine_subject(used=list(old), position=0)
        _subject.ui(s)
        s.set_wallpaper(a)
        assert len(s.used) == 1000
        assert s.used == [a] + old[:999]
    elif case == "unreadable":
        missing = str(tmp_path / "img" / "missing.jpg")
        s = _subject.make_engine_subject(used=[a], position=0)
        rec = _subject.ui(s)
        s.set_wallpaper(missing)
        assert s.used == [a]
        assert rec.calls == []
    elif case == "current_not_refreshable":
        s = _subject.make_engine_subject(used=[b], position=0, current=a)
        rec = _subject.ui(s)
        s.set_wallpaper(a)
        assert s.used == [b]
        assert rec.calls == []
    else:
        missing = str(tmp_path / "img" / "gone.jpg")
        dl = FakeDownloader([a, b, missing])
        s = _subject.make_engine_subject(used=[], position=0, downloaders=[dl])
        _subject.ui(s)
        s.set_wallpaper(a)
        assert dl.state["unseen_downloads"] == [b]
        assert dl.saved == 1
        assert [(e.kind, e.delay, e.func) for e in timers.scheduled] == [
            ("Timer", 2, s.trigger_download)]
    if case != "unseen_removed":
        assert timers.scheduled == []


# --------------------------------------------------------- W-08 change_wallpaper


@pytest.mark.parametrize("case", ["album_next", "prepared", "unseen_draw", "random_fallback",
                                  "none_manual_notifies", "keep_quote"])
def test_w08_change_wallpaper(case, wp, tmp_path):
    """W-08 (INV, :1704-1760)."""
    a, b, c, d = wp
    timers = _subject.sync_timers(run=False)
    q = FakeQuotes()
    if case == "album_next":
        album = {"path": os.path.normpath(os.path.dirname(a)), "images": [a, b, c]}
        s = _subject.make_engine_subject(current=a, albums=[album], prepared=[d])
        rec = _subject.ui(s)
        s.change_wallpaper()
        assert s.used == [b]
        assert s.prepared == [d]
        assert rec.of("set_wp_throttled")[0].args == (b,)
    elif case == "prepared":
        # current and unreadable entries are skipped; the first readable one is taken.
        missing = str(tmp_path / "img" / "missing.jpg")
        _subject.seed_engine_random(1)  # draw 0.134 < 0.9, but no downloaders → no unseen
        s = _subject.make_engine_subject(current=a, prepared=[a, missing, c, d])
        rec = _subject.ui(s)
        s.change_wallpaper()
        assert s.used == [c]
        assert s.prepared == [a, missing, d]
        assert s.prepare_event.is_set()
        assert rec.of("set_wp_throttled")[0].args == (c,)
    elif case == "unseen_draw":
        _subject.seed_engine_random(0)  # first random() 0.844 < download_preference_ratio 0.9
        dl = FakeDownloader([b])
        s = _subject.make_engine_subject(prepared=[c], downloaders=[dl])
        assert s.options.download_preference_ratio == 0.9
        rec = _subject.ui(s)
        s.change_wallpaper()
        assert s.used == [b]
        assert s.prepared == [c]
        assert dl.state["unseen_downloads"] == []
        assert rec.of("set_wp_throttled")[0].args == (b,)
    elif case == "random_fallback":
        folder = os.path.dirname(a)
        s = _subject.make_engine_subject(prepared=[], folders=[folder], individual_images=[])
        _subject.seed_engine_random(3)
        rec = _subject.ui(s)
        s.change_wallpaper()
        assert s.image_count == 4
        assert len(s.used) == 1 and s.used[0] in (a, b, c, d)
        assert rec.of("set_wp_throttled")[0].args == (s.used[0],)
        assert s.prepare_event.is_set()
    elif case == "none_manual_notifies":
        s = _subject.make_engine_subject(prepared=[], folders=[], individual_images=[],
                                         auto_changed=False)
        rec = _subject.ui(s)
        s.change_wallpaper()
        assert [(x.name, x.args) for x in rec.calls] == [
            ("show_notification", ("No more wallpapers", "Please add more image sources"))]
        assert s.used == []
    else:
        s = _subject.make_engine_subject(prepared=[c], quotes_engine=q, quote={"quote": "kept"})
        s.options.quotes_enabled = True
        _subject.seed_engine_random(1)
        _subject.ui(s)
        s.change_wallpaper(keep_quote=True)
        assert s.quote == {"quote": "kept"}
        assert q.calls == []
        assert s.used == [c]
        s.prepared = [d]
        s.change_wallpaper()
        assert q.calls == ["change_quote"]
    if case != "unseen_draw":
        assert timers.scheduled == []


# ------------------------------------------------------------ W-09..W-11 queues


@pytest.mark.parametrize("case", ["file", "folder"])
def test_w09_remove_from_queues(case, tmp_path):
    """W-09 (INV, :2128-2143): position drops by the removed entries before it."""
    if case == "file":
        s = _subject.make_engine_subject(used=["a", "b", "a", "c"], position=3, prepared=["a", "c"])
        s.remove_from_queues("a")
        assert s.used == ["b", "c"]
        assert s.position == 1
        assert s.prepared == ["c"]
    else:
        f = str(tmp_path / "f")
        sib = str(tmp_path / "f2")  # DL-12: f2 is not "in" f
        x, z = os.path.join(f, "x.jpg"), os.path.join(sib, "z.jpg")
        y, w = str(tmp_path / "y.jpg"), str(tmp_path / "w.jpg")
        s = _subject.make_engine_subject(used=[x, y, z, w], position=3, prepared=[x, y, z])
        s.remove_folder_from_queues(f)
        assert s.used == [y, z, w]
        assert s.position == 2
        assert s.prepared == [y, z]


@pytest.mark.parametrize("case", ["ban", "load"])
def test_w10_banned(case):
    """W-10 (INV, :2120-2126, :648-656): ban_url appends to banned.txt; load_banned reads it."""
    s = _subject.make_engine_subject()
    path = os.path.join(s.config_folder, "banned.txt")
    if case == "ban":
        s.ban_url("http://x/1")
        s.ban_url("http://x/2")
        assert s.banned == {"http://x/1", "http://x/2"}
        with open(path, encoding="utf8", newline="") as f:
            # text-mode write: "\r\n" on Windows; upstream reads it back in text mode
            assert f.read() == "http://x/1\r\nhttp://x/2\r\n"
    else:
        with open(path, "w", encoding="utf8") as f:
            f.write("u1\n  u2  \n")
        s.banned = {"stale"}
        s.load_banned()
        assert s.banned == {"u1", "u2"}


def test_w11_clear_prepared_queue():
    """W-11 (INV, :540-547)."""
    s = _subject.make_engine_subject(prepared=["a", "b"], image_count=7, filters_warning_shown=True)
    s.clear_prepared_queue()
    assert s.prepared == []
    assert s.prepared_cleared is True
    assert s.prepare_event.is_set()
    assert s.image_count == -1
    assert s.filters_warning_shown is False


# --------------------------------------------------------- W-12 should_clear_prepared


def _flip_first_source(o):
    o.sources = [list(x) for x in o.sources]
    o.sources[0][0] = not o.sources[0][0]


_W12_CHANGES = {
    "sources": _flip_first_source,
    "size": lambda o: setattr(o, "min_size", o.min_size + 10),
    "safe_mode": lambda o: setattr(o, "safe_mode", not o.safe_mode),
    "color": lambda o: setattr(o, "desired_color", (1, 2, 3)),
    "lightness": lambda o: setattr(o, "lightness_mode", Options.LightnessMode.LIGHT),
    "rating": lambda o: setattr(o, "min_rating", o.min_rating - 1),
    "regex": lambda o: setattr(o, "name_regex", "x.*"),
}


@pytest.mark.parametrize("case", ["no_previous"] + list(_W12_CHANGES))
def test_w12_should_clear_prepared(case):
    """W-12 (INV, :549-590): falsy with no previous options or no change; true per changed group."""
    s = _subject.make_engine_subject()
    if case == "no_previous":
        s.previous_options = None
        assert not s.should_clear_prepared()
        return
    s.previous_options = _subject.make_options()
    assert not s.should_clear_prepared()
    _W12_CHANGES[case](s.options)
    assert s.should_clear_prepared() is True


# ---------------------------------------------------------------- W-13 size_ok


@pytest.mark.parametrize("case", ["min_size", "landscape", "both_off"])
def test_w13_size_ok(case):
    """W-13 (INV, :1932-1942)."""
    s = _subject.make_engine_subject(min_width=1000, min_height=700)
    _filters_off(s.options)
    if case == "min_size":
        s.options.min_size_enabled = True
        assert s.size_ok(1000, 700) is True
        assert s.size_ok(999, 700) is False
        assert s.size_ok(900, 630, fuzziness=1) is True
        assert s.size_ok(899, 630, fuzziness=1) is False
        assert s.size_ok(900, 629, fuzziness=1) is False
    elif case == "landscape":
        s.options.use_landscape_enabled = True
        assert s.size_ok(200, 100) is True
        assert s.size_ok(100, 100) is False  # square is not landscape
        assert s.size_ok(100, 200) is False
    else:
        assert s.size_ok(1, 1) is True


# --------------------------------------------------------------- W-14 image_ok


@pytest.mark.parametrize("case", ["animated_gif", "min_rating", "name_regex", "size_cache_vs_get_size",
                                  "dark", "light", "dark-boundary", "desired_color", "safe_mode",
                                  "exception"])
def test_w14_image_ok(case, tmp_path):
    """W-14 (INV, :1859-1930)."""
    s = _subject.make_engine_subject(min_width=100, min_height=100)
    o = _filters_off(s.options)
    p = lambda n: str(tmp_path / n)  # noqa: E731  (paths need not exist unless read)
    if case == "animated_gif":
        assert s.image_ok(str(_subject.TESTS / "animated.gif"), 0) is False
        assert s.image_ok(str(_subject.TESTS / "not-animated.gif"), 0) is True
    elif case == "min_rating":
        o.min_rating_enabled = True
        o.min_rating = 3
        reads = _subject.patch_rating({p("n.jpg"): None, p("z.jpg"): 0, p("m.jpg"): -1,
                                       p("2.jpg"): 2, p("3.jpg"): 3, p("5.jpg"): 5})
        got = {n: s.image_ok(p(n), 0) for n in ("n.jpg", "z.jpg", "m.jpg", "2.jpg", "3.jpg", "5.jpg")}
        assert got == {"n.jpg": False, "z.jpg": False, "m.jpg": False,
                       "2.jpg": False, "3.jpg": True, "5.jpg": True}
        assert len(reads) == 6
    elif case == "name_regex":
        o.name_regex_enabled = True
        o.name_regex = r"wall\d\.jpg"
        assert s.image_ok(p("wall1.jpg"), 0) is True
        assert s.image_ok(p("mywall1.jpg"), 0) is False  # fullmatch on the basename
        assert s.image_ok(p("wall1.jpg.png"), 0) is False
    elif case == "size_cache_vs_get_size":
        o.min_size_enabled = True
        cached, fresh = p("cached.jpg"), p("fresh.jpg")
        s.image_colors_cache[cached] = _colors(100, w=50, h=50)
        reads = _subject.patch_image_size({cached: (500, 500), fresh: (500, 500)})
        assert s.image_ok(cached, 0) is False  # cache wins over get_size
        assert s.image_ok(fresh, 0) is True
        assert reads == [fresh]
    elif case in ("dark", "light", "dark-boundary"):
        o.lightness_enabled = True
        o.lightness_mode = (Options.LightnessMode.LIGHT if case == "light"
                            else Options.LightnessMode.DARK)
        for n, lum in (("l50", 50), ("l74", 74), ("l75", 75), ("l80", 80), ("l81", 81),
                       ("l174", 174), ("l175", 175), ("l180", 180), ("l181", 181)):
            s.image_colors_cache[p(n)] = _colors(lum)
        ok = lambda n, f: s.image_ok(p(n), f)  # noqa: E731
        if case == "dark":
            assert [ok("l50", 0), ok("l74", 0), ok("l75", 0)] == [True, True, False]
        elif case == "dark-boundary":
            # threshold 75 + 6 * fuzziness: f=1 → 81 is rejected, 80 kept
            assert [ok("l80", 1), ok("l81", 1)] == [True, False]
        else:
            # threshold 180 - 6 * fuzziness
            assert [ok("l181", 0), ok("l180", 0), ok("l175", 1), ok("l174", 1)] == [
                True, False, True, False]
    elif case == "desired_color":
        o.desired_color_enabled = True
        o.desired_color = (200, 10, 10)
        red, blue = p("red.jpg"), p("blue.jpg")
        built = _subject.patch_colors({red: _colors(100, rgb=(200, 10, 10)),
                                       blue: _colors(100, rgb=(0, 0, 250))})
        assert s.image_ok(red, 0) is True
        assert s.image_ok(blue, 0) is False
        assert built == [red, blue]
        assert set(s.image_colors_cache) == {red, blue}  # computed colors are cached
    elif case == "safe_mode":
        o.safe_mode = True
        _subject.patch_metadata({
            p("nsfw.jpg"): {"sfwRating": 50},
            p("kw.jpg"): {"keywords": ["Tree", "Woman"]},
            p("ok.jpg"): {"sfwRating": 100, "keywords": ["tree"]},
        })
        assert s.image_ok(p("nsfw.jpg"), 0) is False
        assert s.image_ok(p("kw.jpg"), 0) is False  # keywords lowercased against the blacklist
        assert s.image_ok(p("ok.jpg"), 0) is True
        assert s.image_ok(p("nometa.jpg"), 0) is True  # None.get raises, swallowed (:1924)
    else:
        o.min_size_enabled = True
        reads = _subject.patch_image_size(
            {p("broken.jpg"): Exception("Not an image or unsupported image format")})
        assert s.image_ok(p("broken.jpg"), 0) is False
        assert reads == [p("broken.jpg")]  # get_size was reached; its Exception was swallowed


# ------------------------------------------------- W-15 determine_favorites_operation


def _w15_subject(tmp_path):
    s = _subject.make_engine_subject()
    (f,) = _files(str(tmp_path / "src"), "pic.jpg")
    return s, f


@pytest.mark.parametrize("case", ["favorite", "not_writable", "unknown"])
def test_w15_determine_favorites_operation(case, tmp_path):
    """W-15 (INV, :2197-2226). [unknown] gives the POSIX result ("copy") on Windows,
    reached through the in-loop default (:2224) since DL-13."""
    s, f = _w15_subject(tmp_path)
    if case == "favorite":
        _files(s.options.favorites_folder, "pic.jpg")
        assert s.determine_favorites_operation(f) == "favorite"
    elif case == "not_writable":
        os.chmod(f, stat.S_IREAD)
        try:
            s.options.favorites_operations = [["Others", "Move"]]
            assert s.determine_favorites_operation(f) == "copy"
        finally:
            os.chmod(f, stat.S_IREAD | stat.S_IWRITE)
    else:
        s.options.favorites_operations = [[os.path.dirname(f), "Shred"]]
        assert s.determine_favorites_operation(f) == "copy"


@pytest.mark.parametrize("case", ["folder_match", "keywords", "others"])
def test_w15_folder_match_defect(case, tmp_path):
    r"""W-15 (INV, Util.py:731-732, VarietyWindow.py:2218; DL-13): the POSIX results on
    Windows paths.
    """
    s, f = _w15_subject(tmp_path)
    if case == "folder_match":
        s.options.favorites_operations = [[os.path.dirname(f), "Move"]]
        assert s.determine_favorites_operation(f) == "move"
    elif case == "keywords":
        (dl,) = _files(s.real_download_folder, "d.jpg")
        (fe,) = _files(s.options.fetched_folder, "e.jpg")
        s.options.favorites_operations = [["Downloaded", "Move"], ["Fetched", "Both"]]
        assert s.determine_favorites_operation(dl) == "move"
        assert s.determine_favorites_operation(fe) == "both"
    else:
        s.options.favorites_operations = [["Others", "Move"]]
        assert s.determine_favorites_operation(f) == "move"



# ---------------------------------------------------------------- W-16 favorites


@pytest.mark.parametrize("case", ["copy", "move"])
def test_w16_to_favorites(case, tmp_path):
    """W-16 (INV, :2145-2184)."""
    _subject.patch_metadata({})
    (f,) = _files(str(tmp_path / "src"), "pic.jpg")
    if case == "copy":
        s = _subject.make_engine_subject()
        rec = _subject.ui(s)
        s.copy_to_favorites(file=f)
        assert os.path.exists(f)
        assert os.path.exists(os.path.join(s.options.favorites_folder, "pic.jpg"))
        assert [(c.name, c.kwargs) for c in rec.calls] == [
            ("update_indicator", {"auto_changed": False})]
    else:
        s = _subject.make_engine_subject(used=["x", f], prepared=[f, "y"], current=f,
                                         no_effects_on=f)
        rec = _subject.ui(s)
        s.move_to_favorites(file=f)
        new = os.path.join(s.options.favorites_folder, "pic.jpg")
        assert not os.path.exists(f) and os.path.exists(new)
        assert s.used == ["x", new]
        assert s.prepared == [new, "y"]
        assert s.current == new
        assert s.no_effects_on == new
        assert [(c.name, c.args) for c in rec.calls] == [("set_wp_throttled", (new,))]


# ------------------------------------------------------- W-17 get_folder_of_source


@pytest.mark.parametrize("case", ["image", "local_path_types", "favorites", "fetched"])
def test_w17_get_folder_of_source(case):
    """W-17 (INV, :607-622)."""
    s = _subject.make_engine_subject()
    if case == "image":
        assert s.get_folder_of_source([True, ST.IMAGE, "C:/x/y.jpg"]) is None
    elif case == "local_path_types":
        for t in (ST.FOLDER, ST.ALBUM_FILENAME, ST.ALBUM_DATE):
            assert s.get_folder_of_source([True, t, "C:/some/where"]) == "C:/some/where"
    elif case == "favorites":
        assert s.get_folder_of_source([True, ST.FAVORITES, "ignored"]) == s.options.favorites_folder
    else:
        assert s.get_folder_of_source([True, ST.FETCHED, "ignored"]) == s.options.fetched_folder


# ------------------------------------------------------ W-18 persistence


@pytest.mark.parametrize("case", ["last_change_time", "history"])
def test_w18_persistence(case):
    """W-18 (INV, :2849-2897)."""
    s = _subject.make_engine_subject()
    if case == "last_change_time":
        t = 1_800_000_000.0
        _subject.patch_time(t)
        s.options.change_interval = 6 * 60 * 60
        s.last_change_time = t - 100.5
        s.save_last_change_time()
        with open(os.path.join(s.config_folder, ".last_change_time")) as f:
            assert f.read() == str(t - 100.5)
        s.last_change_time = 0
        s.load_last_change_time()
        assert s.last_change_time == t - 100.5
        # a persisted time in the future is clamped to now
        s.last_change_time = t + 50
        s.save_last_change_time()
        s.load_last_change_time()
        assert s.last_change_time == t
        # under 6 hours the persisted value is ignored
        s.options.change_interval = 6 * 60 * 60 - 1
        s.last_change_time = t - 100
        s.save_last_change_time()
        s.load_last_change_time()
        assert s.last_change_time == t
    else:
        path = os.path.join(s.config_folder, "history.txt")
        s.used, s.position = ["a", "b", "c"], 1
        s.save_history()
        with open(path, encoding="utf8", newline="") as f:
            assert f.read() == "1\r\na\r\nb\r\nc\r\n"  # text mode: "\r\n" on Windows
        # a window of 100 entries on each side of position
        s.used, s.position = ["f%03d" % i for i in range(300)], 150
        s.save_history()
        with open(path, encoding="utf8") as f:
            lines = f.read().splitlines()
        assert lines[0] == "100"
        assert lines[1:] == ["f%03d" % i for i in range(50, 250)]


# ----------------------------------------------------------- W-19 quotes, effects


@pytest.mark.parametrize("case", ["current_quote_to_text", "toggle_no_effects"])
def test_w19_quote_text_and_no_effects(case):
    """W-19 (INV, :2983-2990, :3059-3061)."""
    s = _subject.make_engine_subject(current="C:/w/cur.jpg")
    if case == "current_quote_to_text":
        s.quote = {"quote": "Q", "author": "A"}
        assert s.current_quote_to_text() == "Q\n-- A\n%\n"
        s.quote = {"quote": "Q", "author": ""}
        assert s.current_quote_to_text() == "Q\n%\n"
        s.quote = None
        assert s.current_quote_to_text() == ""
    else:
        rec = _subject.record_engine(s, "refresh_wallpaper")
        s.toggle_no_effects(True)
        assert s.no_effects_on == "C:/w/cur.jpg"
        s.toggle_no_effects(False)
        assert s.no_effects_on is None
        assert rec.names() == ["refresh_wallpaper", "refresh_wallpaper"]
