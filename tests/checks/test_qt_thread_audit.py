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

"""TA-10: the Qt thread audit; rule letters and Discovery numbers are those of the docstring
of `scripts/checks/qt_thread_audit.py`.

Interface this suite fixes: `scripts/checks/qt_thread_audit.py
[ROOT]`, run through `tests/_harness/child.py`. ROOT is a folder or one `.py` file, default
`variety/qt`. Output, one line each:
- `<path>:<line>: <function>: <name>` per hit; `<name>` is `<receiver>.<method>` for a call
  on a GUI name (rule (a)), for a `.list(` argument of another form (Discovery (iv)) and for
  a `.start(` argument the audit cannot class (`<receiver>.start`, Discovery (vii));
  `QRunnable.create`; and `emit`, `invokeMethod`, `QTimer`, `assert`, `call_soon`, `target`,
  `tryStart`, `submit`, `Timer`, `moveToThread`, `start_new_thread` or `QtConcurrent`
  otherwise (the last six and `QRunnable.create` are Discovery (vi));
- `allowed: <path>:<line>: <function>: <name> (<reason>)` per hit of the script's `ALLOW`;
- `worker: <path>: <function>` per worker function found, sorted;
- `gui names: <n>`, `workers: <n>`, `hits: <n>`.
Paths are relative to the clone, posix. Exit 1 with any hit, else 0. The script holds
`ALLOW`, a literal dict `{(function, receiver text, name): reason}`; `ALLOW_TRIPLES` below
pins its keys, and every key is used by a hit of the tree.

Fixtures: `tests/checks/fixtures/qt_thread_bad.py` and the folder
`tests/checks/fixtures/qt_thread/`. A line that must be reported ends with `# hit: <name>`;
the expected hits of a fixture file are its marked lines, and each case also fixes how many
marks its file holds. No fixture is imported.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

CLONE = Path(__file__).resolve().parents[2]
PY = sys.executable
CHILD = CLONE / "tests" / "_harness" / "child.py"
AUDIT = CLONE / "scripts" / "checks" / "qt_thread_audit.py"
FIXTURES = CLONE / "tests" / "checks" / "fixtures"
BAD = FIXTURES / "qt_thread_bad.py"
FOLDER = FIXTURES / "qt_thread"
REL = "tests/checks/fixtures/qt_thread/"

# The pinned worker list: 12 names, the base `validate` (whose body raises
# `NotImplementedError`) included. A new worker changes this list in review.
WORKERS = [
    ("variety/core/thumbs.py", "list_downloads"),
    ("variety/core/thumbs.py", "list_sources"),
    ("variety/qt/dialogs/add_by_query.py", "AbstractAddByQueryDialog._validate"),
    ("variety/qt/dialogs/add_by_query.py", "AbstractAddByQueryDialog.validate"),
    ("variety/qt/dialogs/add_configurable.py", "AddConfigurableDialog.validate"),
    ("variety/qt/dialogs/add_wallhaven.py", "AddWallhavenDialog.validate"),
    ("variety/qt/thumbs/loader.py", "DecodeJob.run"),
    ("variety/qt/thumbs/loader.py", "ListJob.run"),
    ("variety/qt/thumbs/loader.py", "Loader.current"),
    ("variety/qt/thumbs/loader.py", "Loader.decode"),
    ("variety/qt/thumbs/loader.py", "Loader.post"),
    ("variety/qt/thumbs/loader.py", "_scaled"),
]

# The allow-list: hits on an object that is no GUI object, as (function, receiver text,
# name) with the reason. The first four are the dialog and loader calls on non-GUI objects.
# The four `start` triples (Discovery (vii)) are the GUI-thread `.start(` calls of the tree
# whose argument is no job: a `QTimer` interval and three `ThumbsWindow.start` file lists.
# The `Loader.post` `cancel` triple: the post cancels its own stale handle through
# `Scheduler.cancel`, which takes the queue's lock (`variety/core/scheduler.py:178`).
ALLOW_TRIPLES = [
    ("AbstractAddByQueryDialog._validate", "self", "validate"),   # the dialog's own method
    ("AddConfigurableDialog.validate", "self.source", "validate"),  # a source plugin
    ("AddWallhavenDialog.validate", "self.source", "validate"),   # a source plugin
    ("Loader.post", "self._handles", "append"),                   # a collections.deque
    ("Loader.post", "self.scheduler", "cancel"),                  # Scheduler.cancel
    ("QtScheduler._run_due", "self._waker.timer", "start"),       # a QTimer interval
    ("Shell.thumbs_add", "self._thumbs_show('history')", "start"),  # ThumbsWindow.start
    ("Shell.thumbs_toggle", "self._thumbs_show(kind)", "start"),  # ThumbsWindow.start
    ("Shell.thumbs_repaint", "new", "start"),                     # ThumbsWindow.start
]
GUI_NAMES_FLOOR = 1500   # 2,076 with PySide6 6.12.1; 498 is a lazy module dict

_HIT = re.compile(r"^(?P<path>[^:]+\.py):(?P<line>\d+): (?P<function>[^:]+): (?P<name>.+)$")
_MARK = re.compile(r"\S  # hit: (\S+)$")   # a code line that ends with the mark
_runs = {}


def _command(root):
    return [PY, str(CHILD), str(AUDIT), str(root)]


def _audit(root):
    """One child run per root a session: (exit code, hits, allowed, workers, counts)."""
    assert AUDIT.is_file(), "scripts/checks/qt_thread_audit.py missing"
    key = str(root)
    if key not in _runs:
        r = subprocess.run(_command(root), capture_output=True, text=True, timeout=120,
                           cwd=str(CLONE))
        assert r.returncode in (0, 1), (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
        hits, allowed, workers, counts = [], [], [], {}
        for line in r.stdout.splitlines():
            if line.startswith("worker: "):
                path, function = line[len("worker: "):].split(": ", 1)
                workers.append((path, function))
            elif line.startswith("allowed: "):
                m = _HIT.match(line[len("allowed: "):].rsplit(" (", 1)[0])
                assert m, line
                allowed.append((m["path"], int(m["line"]), m["function"], m["name"]))
            elif re.match(r"^(gui names|workers|hits): \d+$", line):
                counts[line.split(":")[0]] = int(line.split(": ")[1])
            else:
                m = _HIT.match(line)
                assert m, "unread audit line: %r" % line
                hits.append((m["path"], int(m["line"]), m["function"], m["name"]))
        assert counts.get("hits") == len(hits) and counts.get("workers") == len(workers), (
            counts, hits, workers)
        _runs[key] = (r.returncode, hits, allowed, workers, counts)
    return _runs[key]


def _marks(path):
    """[(clone-relative path, line, name)] of the `# hit: <name>` lines of a fixture."""
    rel = path.relative_to(CLONE).as_posix()
    found = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = _MARK.search(line)
        if m:
            found.append((rel, number, m[1]))
    return found


def _of(rows, *files):
    return sorted(r for r in rows if r[0] in [REL + f for f in files])


def _fixture(files, marks, workers):
    """The fixture folder's run, cut to `files`: the hits equal the marked lines (`marks` of
    them) and the workers found equal `workers` ((file, function))."""
    _code, hits, allowed, found, _counts = _audit(FOLDER)
    want = sorted(m for f in files for m in _marks(FOLDER / f))
    assert len(want) == marks, (files, want)
    got = _of(hits, *files)
    assert [(p, n, name) for p, n, _function, name in got] == want, (got, want)
    assert _of(allowed, *files) == [], _of(allowed, *files)
    assert _of(found, *files) == sorted((REL + f, w) for f, w in workers), _of(found, *files)
    return got


def _script_allow():
    """The keys of the script's literal `ALLOW`, with their reasons, read by AST."""
    tree = ast.parse(AUDIT.read_text(encoding="utf-8"), filename=str(AUDIT))
    values = [n.value for n in tree.body if isinstance(n, ast.Assign)
              and [getattr(t, "id", None) for t in n.targets] == ["ALLOW"]]
    assert len(values) == 1, "qt_thread_audit.py: one module-level ALLOW literal expected"
    return ast.literal_eval(values[0])


@pytest.mark.parametrize("case", ["zero", "known_bad", "indirect", "allowed", "hand_off",
                                  "thread_kinds", "no_assert", "override", "callable_arg"])
def test_ta10_thread_audit(case):
    """TA-10. [zero] `variety/qt/**`: exit 0, 0 hits, the workers found equal
    `WORKERS`, the script's `ALLOW` keys equal `ALLOW_TRIPLES`, each with a reason and each
    used by a hit of the tree, and the GUI name set holds at least `GUI_NAMES_FLOOR` names;
    `variety/qt/bridge.py` is absent and no `.py` under `variety/` holds the name `UiBridge`;
    [known_bad] `qt_thread_bad.py`: one hit on the marked `self.label.setText` line in
    `Job.run`, exit 1; [indirect] the helper's line, and in `attribute.py` the line of a
    method reached through `self.<attribute>` (Discovery (iii)), and in `cross/` the three
    lines of `helpers.py` that `job.py` reaches through `from .helpers import touch`,
    `from . import helpers` and the imported class `Loader` (Discovery (v), (iii));
    [allowed] a `QImageReader`
    local, its
    `size()` and `read()`, a module logger and a guarded `call_soon`: 0 hits; [hand_off]
    `emit`, `invokeMethod`, `QTimer`, a bare `call_soon`: one hit each, the guarded
    `call_soon`: none; [thread_kinds] a `Thread` target, a pool `start` argument and a
    `QThread.run` are found, and in `entries.py` seven entry names and two unclassed pool
    `start` arguments are one hit each while `pool.start(Job())` is none (Discovery (vi),
    (vii)); [no_assert] the tree holds no `assert` and the planted one is
    reported; [override] a subclass override in a second module is found and its
    `currentIndex` line is the one hit, and a base method whose body is
    `raise NotImplementedError` is found; [callable_arg] a bound method and a lambda handed to
    `.list(` are one hit each, and `functools.partial(core_thumbs.list_downloads, ...)` is
    none, with `list_downloads` in the found list."""
    if case == "zero":
        code, hits, allowed, workers, counts = _audit(CLONE / "variety" / "qt")
        assert hits == [] and code == 0, (code, hits)
        assert workers == WORKERS, sorted(set(workers) ^ set(WORKERS))
        allow = _script_allow()
        assert sorted(allow) == sorted(ALLOW_TRIPLES), sorted(set(allow) ^ set(ALLOW_TRIPLES))
        assert all(isinstance(reason, str) and reason.strip() for reason in allow.values())
        used = {(function, *name.rsplit(".", 1)) for _p, _n, function, name in allowed}
        assert used == set(ALLOW_TRIPLES), sorted(used ^ set(ALLOW_TRIPLES))
        assert counts["gui names"] >= GUI_NAMES_FLOOR, counts
        assert not (CLONE / "variety" / "qt" / "bridge.py").exists()
        named = sorted(p.relative_to(CLONE).as_posix()
                       for p in (CLONE / "variety").rglob("*.py")
                       if "UiBridge" in p.read_text(encoding="utf-8"))
        assert named == [], named
    elif case == "known_bad":
        code, hits, allowed, workers, _counts = _audit(BAD)
        marks = _marks(BAD)
        assert len(marks) == 1 and marks[0][2] == "self.label.setText", marks
        assert hits == [(marks[0][0], marks[0][1], "Job.run", "self.label.setText")], hits
        assert code == 1 and allowed == [], (code, allowed)
        assert workers == [(marks[0][0], "Job.run")], workers
    elif case == "indirect":
        got = _fixture(["indirect.py"], 1, [("indirect.py", "Job.run"),
                                            ("indirect.py", "_show")])
        assert got[0][2] == "_show", got
        got = _fixture(["attribute.py"], 1, [("attribute.py", "Job.run"),
                                             ("attribute.py", "Loader.work")])
        assert got[0][2] == "Loader.work", got
        got = _fixture(["cross/job.py", "cross/helpers.py"], 3,
                       [("cross/job.py", "Job.run"), ("cross/helpers.py", "touch"),
                        ("cross/helpers.py", "mark"), ("cross/helpers.py", "Loader.work")])
        assert sorted(h[2] for h in got) == ["Loader.work", "mark", "touch"], got
        assert {h[0] for h in got} == {REL + "cross/helpers.py"}, got
    elif case == "allowed":
        _fixture(["allowed.py"], 0, [("allowed.py", "Job.run")])
    elif case == "hand_off":
        got = _fixture(["hand_off.py"], 4, [("hand_off.py", c + ".run") for c in (
            "Emits", "Invokes", "PostsBare", "PostsGuarded", "Timed")])
        assert sorted((function, name) for _p, _n, function, name in got) == [
            ("Emits.run", "emit"), ("Invokes.run", "invokeMethod"),
            ("PostsBare.run", "call_soon"), ("Timed.run", "QTimer")], got
    elif case == "thread_kinds":
        _fixture(["thread_kinds.py"], 0, [("thread_kinds.py", "Reader.run"),
                                          ("thread_kinds.py", "f"),
                                          ("thread_kinds.py", "work")])
        got = _fixture(["entries.py"], 9, [("entries.py", "Job.run")])
        assert sorted(h[3] for h in got) == [
            "QRunnable.create", "QtConcurrent", "Timer", "moveToThread", "pool.start",
            "pool.start", "start_new_thread", "submit", "tryStart"], got
    elif case == "no_assert":
        _code, hits, _allowed, _workers, _counts = _audit(CLONE / "variety" / "qt")
        assert [h for h in hits if h[3] == "assert"] == [], hits
        got = _fixture(["assert_planted.py"], 1, [])
        assert (got[0][2], got[0][3]) == ("helper", "assert"), got
        assert _audit(FOLDER)[0] == 1
    elif case == "override":
        got = _fixture(["override/base.py", "override/sub.py"], 1,
                       [("override/base.py", "Base._check_all"),
                        ("override/base.py", "Base.check"),
                        ("override/base.py", "Base._gather"),
                        ("override/sub.py", "Sub.check")])
        assert got[0][0] == REL + "override/sub.py" and got[0][2] == "Sub.check", got
    else:
        got = _fixture(["callable_arg.py"], 2, [])
        assert sorted(h[2] for h in got) == ["Window.bad_lambda", "Window.bad_method"], got
        assert ("variety/core/thumbs.py", "list_downloads") in _audit(FOLDER)[3]
