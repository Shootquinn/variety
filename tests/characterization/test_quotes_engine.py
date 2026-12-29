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

"""Quotes engine (13 cases). All INV.

The engine comes from `_subject.make_quotes_engine` (fake parent, fake quote
sources, threads never started). Randomness is fixed by a single candidate or
by `_subject.seed_random`.
"""

import pytest

from tests.characterization import _subject

Fake = _subject.FakeQuoteSource


def _options(**values):
    opts = _subject.make_options()
    opts.quotes_enabled = True
    for k, v in values.items():
        setattr(opts, k, v)
    return opts


def _engine(sources=(), **option_values):
    return _subject.make_quotes_engine(_options(**option_values), list(sources))


def _notifications(engine):
    return [c.args for c in engine.parent.recorder.of("show_notification")]


# ------------------------------------------------------------------ Q-01 (2)


def test_q01_change_quote_inserts_front_resets_position():
    e = _engine()
    e.used, e.position, e.quote, e.prepared = ["a", "b"], 1, "a", ["x"]
    assert e.change_quote() == "x"
    assert (e.used, e.position, e.prepared, e.prepare_event.is_set()) == (["x", "b"], 0, [], True)


def test_q01_change_quote_used_capped_at_200():
    e = _engine()
    used = ["q%d" % i for i in range(200)]
    e.used, e.position, e.quote, e.prepared = list(used), 0, "q0", ["new"]
    e.change_quote()
    assert (len(e.used), e.used[0], e.used[-1]) == (200, "new", "q198")


# ------------------------------------------------------------------ Q-02 (2)


def test_q02_prev_quote_steps_back():
    e = _engine()
    e.used, e.position, e.quote = ["a", "b", "c"], 0, "a"
    assert (e.prev_quote(), e.prev_quote(), e.position) == ("b", "c", 2)


def test_q02_prev_quote_past_end_chooses_and_appends():
    e = _engine()
    e.used, e.position, e.quote, e.prepared = ["a", "b"], 1, "b", ["p"]
    assert e.prev_quote() == "p"
    assert (e.used, e.position, e.prepared) == (["a", "b", "p"], 2, [])


# ------------------------------------------------------------------ Q-03 (2)


def test_q03_next_quote_steps_forward():
    e = _engine()
    e.used, e.position, e.quote = ["a", "b", "c"], 2, "c"
    assert (e.next_quote(), e.position) == ("b", 1)


def test_q03_next_quote_bypass_history_changes():
    e = _engine()
    e.used, e.position, e.quote, e.prepared = ["a", "b", "c"], 2, "c", ["p"]
    assert e.next_quote(bypass_history=True) == "p"
    assert (e.used, e.position) == (["p", "a", "b", "c"], 0)


# ------------------------------------------------------------------ Q-04 (1)


def test_q04_choose_prefers_prepared_excluding_current():
    e = _engine()
    e.used, e.quote, e.prepared = ["u1"], "cur", ["cur", "p1"]
    assert e.choose_some_quote() == "p1"
    assert (e.prepared, e.used, e.prepare_event.is_set()) == (["cur"], ["u1"], True)


# ------------------------------------------------------------------ Q-05 (5)


def test_q05_no_plugins_notifies_and_raises():
    e = _engine()
    with pytest.raises(Exception, match="^No quote plugins$"):
        e.get_one_quote()
    assert [n[0] for n in _notifications(e)] == ["No suitable quote plugins"]


def test_q05_internet_disabled_drops_needs_internet():
    net = Fake("Net", ["from net"], needs_internet=True)
    local = Fake("Local", ["from local"], needs_internet=False)
    e = _engine([net, local], internet_enabled=False)
    assert e.get_one_quote()["quote"] == "from local"
    assert (net.calls, local.calls) == ([], [("Local", "get_random", None)])


def test_q05_tags_use_search_plugins_and_keyword_category():
    plain = Fake("Plain", ["random one"], supports_search=False)
    search = Fake("Search", supports_search=True, keyword=lambda k: [{"quote": "kw:" + k}])
    e = _engine([plain, search], quotes_tags="cats")
    assert e.get_one_quote()["quote"] == "kw:cats"
    assert (plain.calls, search.calls) == ([], [("Search", "get_for_keyword", "cats")])
    assert e.cache["Search"]["keyword"]["cats"] == {}


def test_q05_quotes_at_max_length_filtered():
    src = Fake("Src", ["short", "x" * 10, "y" * 20])
    e = _engine([src], quotes_max_length=10)
    assert e.get_one_quote()["quote"] == "short"
    assert e.cache["Src"]["random"][""] == {}


def test_q05_raising_plugin_dropped_next_used():
    bad = Fake("Bad", raises=RuntimeError("service down"))
    good = Fake("Good", ["fine"])
    e = _engine([bad, good])
    _subject.seed_random(SEED_BAD_FIRST)
    assert e.get_one_quote()["quote"] == "fine"
    assert (bad.calls, good.calls) == ([("Bad", "get_random", None)], [("Good", "get_random", None)])
    assert _notifications(e) == []


# ------------------------------------------------------------------ Q-06 (1)


def test_q06_update_plugins_activation():
    a, b = Fake("A", ["a"]), Fake("B", ["b"])
    e = _engine([a, b])
    before = (a.is_active(), b.is_active(), [p["info"]["name"] for p in e.plugins])
    e.parent.options.quotes_disabled_sources = ["B"]
    e.update_plugins()
    after = (a.is_active(), b.is_active(), [p["info"]["name"] for p in e.plugins])
    assert (before, after) == ((True, True, ["A", "B"]), (True, False, ["A"]))


# random.choice([bad, good]) picks `bad` first under this seed.
SEED_BAD_FIRST = 1
