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

"""Test harness pytest plugin.

Loaded by tests/conftest.py (`pytest_plugins`) and by pytester inner runs with
`-p tests._harness.plugin`. Provides:

- the network guard, installed at configure time for every run; under
  --run-network it is lifted only for the call phase of items marked
  `network`;
- the desktop guard, installed at configure time for every
  run; under --run-live it is lifted for an item marked `live_windows` across
  its setup, call and teardown (`desktopguard.desktop_allowed`);
- the child lift token: for that same lifted item the plugin writes a
  fresh `secrets.token_hex(16)` to `<session base temp>/lift/<uuid>.tok` at the start of its
  setup and sets `VARIETY_TEST_LIFT=<file>|<token>`; at the end of its teardown it deletes the
  file and the variable (`tests/_harness/child.py` lifts only on a live file); a
  `VARIETY_TEST_LIFT` inherited at configure is removed;
- the host-roots layer: writes under `<LOCALAPPDATA>/variety`,
  `<APPDATA>/variety`, `<APPDATA>/variety-profiles` raise `LiveBlocked`; installed at
  configure, never lifted;
- PIP_NO_INDEX=1 in os.environ from configure, so pip in a test's subprocess
  cannot reach an index; removed only while the guard is lifted;
- opt-in flags --run-network, --run-live, --run-irreversible and the pure
  decision function skip_reason(markers, flags);
- --min-passed N: the run fails when fewer than N tests pass;
- the violation phase wrappers: a test whose violation log is non-empty at the
  end of its setup, call or teardown phase fails (call) or errors (setup,
  teardown) with HarnessViolation, even if upstream swallowed the exception;
  the log is cleared only at a phase end;
- the fixture expect_violation(kind);
- class-map application for upstream items (tests/upstream_classes.csv), then the
  by-node-id xfail marks of `NODE_XFAILS` (upstream defects);
- a module-scoped cwd restore (TestUtil.setUpClass chdirs and never returns);
- the `Options.folders_provider` fixture: the run plays the host that sets it;
- exclusion of the helper tests.TestDownloader.test_download_one_for.
"""

import contextlib
import os
import secrets
import uuid
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

from tests._harness import desktopguard, hostroots, netguard, violations
from tests._harness.class_map import CLASSES, as_dict, load_map

MAP_RELPATH = Path("tests") / "upstream_classes.csv"
HELPER = ("tests.TestDownloader", "test_download_one_for")
# Upstream test with a known defect: the body stays unedited; the node is marked xfail.
NET1_NODE = "tests/TestWallhavenDownloader.py::TestWallhavenDownloader::test_download_one"
NET1_REASON = (
    "upstream defect: tests/TestDownloader.py:23 imports the module variety.Util and :44 "
    "calls Util.is_image, a method of the class Util (AttributeError after a download); without "
    "a download the MagicMock source's max_downloads_per_hour of 1 fails it at 'Tried "
    "download_one 5 times' (AssertionError)")
NODE_XFAILS = {NET1_NODE: {"raises": (AttributeError, AssertionError), "reason": NET1_REASON}}


def add_node_xfails(items, table=None):
    """Add `xfail(strict=True, raises=..., reason=...)` to each item whose node id is in
    `table` (default `NODE_XFAILS`)."""
    table = NODE_XFAILS if table is None else table
    for item in items:
        spec = table.get(item.nodeid)
        if spec is not None:
            item.add_marker(pytest.mark.xfail(strict=True, raises=spec["raises"],
                                              reason=spec["reason"]))

PIP_ENV = "PIP_NO_INDEX"
_ENV_ABSENT = object()
_PIPKEY = pytest.StashKey[object]()
_DESKTOPKEY = pytest.StashKey[bool]()


# ------------------------------------------------------------------ options


def pytest_addoption(parser):
    g = parser.getgroup("variety-harness", "Variety harness")
    g.addoption("--run-network", action="store_true", default=False,
                help="run `network` tests; the network guard is lifted for those items only")
    g.addoption("--run-live", action="store_true", default=False,
                help="run `live_windows` tests (changes the real desktop)")
    g.addoption("--run-irreversible", action="store_true", default=False,
                help="with --run-live, run `live_irreversible` tests")
    g.addoption("--min-passed", type=int, default=None, metavar="N",
                help="fail the run when fewer than N tests pass")


def _flags(config):
    return {
        "run_network": bool(config.getoption("--run-network")),
        "run_live": bool(config.getoption("--run-live")),
        "run_irreversible": bool(config.getoption("--run-irreversible")),
    }


def skip_reason(markers, flags):
    """None if a test with these marker names runs under these flags, else why not."""
    m = set(markers)
    if "live_irreversible" in m and not (flags.get("run_live") and flags.get("run_irreversible")):
        return "live_irreversible: needs --run-live and --run-irreversible"
    if "live_windows" in m and not flags.get("run_live"):
        return "live_windows: needs --run-live"
    if "network" in m and not flags.get("run_network"):
        return "network: needs --run-network"
    return None


LIFT_ENV = "VARIETY_TEST_LIFT"


def pytest_configure(config):
    # A lift token is valid only as issued by this session's plugin for
    # a live item; one inherited from a parent session or a shell is dropped.
    os.environ.pop(LIFT_ENV, None)
    netguard.install()
    hostroots.install()  # never lifted
    # An in-process inner run (pytester) finds the guard installed and leaves it to the outer run.
    config.stash[_DESKTOPKEY] = not desktopguard.installed()
    desktopguard.install()
    config.stash[_PIPKEY] = os.environ.get(PIP_ENV, _ENV_ABSENT)
    os.environ[PIP_ENV] = "1"
    config.pluginmanager.register(_Recorder(config), "variety-recorder")
    config.pluginmanager.register(_PhaseGuard(), "variety-phase-guard")


def pytest_unconfigure(config):
    # Leave the socket module and environment as found (matters only for
    # in-process runs).
    netguard.uninstall()
    if config.stash.get(_DESKTOPKEY, False):
        desktopguard.uninstall()
    if _PIPKEY in config.stash:
        prev = config.stash[_PIPKEY]
        if prev is _ENV_ABSENT:
            os.environ.pop(PIP_ENV, None)
        else:
            os.environ[PIP_ENV] = prev


def network_allowed(item):
    """True only for an item marked `network` in a run given --run-network."""
    return (bool(item.config.getoption("--run-network"))
            and item.get_closest_marker("network") is not None)


@contextlib.contextmanager
def _network_lifted():
    """Guard off and PIP_NO_INDEX unset inside; both back on exit."""
    prev = os.environ.pop(PIP_ENV, _ENV_ABSENT)
    netguard.uninstall()
    try:
        yield
    finally:
        netguard.install()
        if prev is not _ENV_ABSENT:
            os.environ[PIP_ENV] = prev


# ------------------------------------------------------------------ collection


def is_upstream(path, rootpath):
    """Upstream test file: <rootpath>/tests/Test*.py (case-sensitive) or test_lint.py."""
    path = Path(path)
    if path.parent != Path(rootpath) / "tests":
        return False
    return fnmatchcase(path.name, "Test*.py") or path.name == "test_lint.py"


@pytest.hookimpl(tryfirst=True)
def pytest_pycollect_makeitem(collector, name, obj):
    # tests/TestDownloader.py:39 is a helper; it is imported into 9 modules.
    if (getattr(obj, "__module__", None), getattr(obj, "__name__", None)) == HELPER:
        return []
    return None


def pytest_collection_modifyitems(session, config, items):
    rootpath = config.rootpath
    upstream = [it for it in items if is_upstream(it.path, rootpath)]
    if not upstream:
        return
    map_path = rootpath / MAP_RELPATH
    if not map_path.is_file():
        raise pytest.UsageError("class map missing: %s" % map_path)
    try:
        classes = as_dict(load_map(map_path))
    except ValueError as e:
        raise pytest.UsageError("class map invalid: %s" % e)
    missing = [it.nodeid for it in upstream if it.nodeid not in classes]
    if missing:
        raise pytest.UsageError(
            "upstream tests missing from %s:\n  %s" % (MAP_RELPATH.as_posix(), "\n  ".join(missing)))
    # HX-01: a class marker in source must equal the map class.
    source_classes = set(CLASSES) - {"offline"}
    conflicts = []
    for it in upstream:
        cls = classes[it.nodeid]
        src = {m.name for m in it.iter_markers()} & source_classes
        if src and src != {cls}:
            conflicts.append("%s: source markers %s, map class %r"
                             % (it.nodeid, ", ".join(sorted(src)), cls))
    if conflicts:
        raise pytest.UsageError(
            "upstream class markers conflict with %s:\n  %s"
            % (MAP_RELPATH.as_posix(), "\n  ".join(conflicts)))
    for it in upstream:
        cls = classes[it.nodeid]
        if cls == "offline":
            continue
        it.add_marker(getattr(pytest.mark, cls))
        if cls == "posix_path":
            it.add_marker(pytest.mark.xfail(
                strict=True, reason="posix_path: assumes POSIX paths (5.4)"))
    add_node_xfails(upstream)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """Desktop guard lift: setup, call and teardown of a `live_windows` item under
    --run-live; the wrapper under test restores the desktop in teardown."""
    allowed = desktopguard.desktop_allowed({m.name for m in item.iter_markers()},
                                           _flags(item.config))
    token_file = None
    if allowed:
        desktopguard.lift()
        token_file = _issue_lift_token(item.config)
    try:
        return (yield)
    finally:
        if allowed:
            _clear_lift_token(token_file)
            desktopguard.restore()



def _issue_lift_token(config):
    """Child lift token: token file under the session base temp; VARIETY_TEST_LIFT names it."""
    folder = Path(config._tmp_path_factory.getbasetemp()) / "lift"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("%s.tok" % uuid.uuid4().hex)
    token = secrets.token_hex(16)
    path.write_text(token, encoding="ascii")
    os.environ[LIFT_ENV] = "%s|%s" % (path, token)
    return path


def _clear_lift_token(path):
    os.environ.pop(LIFT_ENV, None)
    if path is not None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    reason = skip_reason({m.name for m in item.iter_markers()}, _flags(item.config))
    if reason:
        pytest.skip(reason)


# ------------------------------------------------------------------ violations


def _take():
    """Return the log and clear it."""
    found = violations.entries()
    violations.clear()
    return found


def _violation(when, found):
    return violations.HarnessViolation(
        "violation(s) logged during the %s (swallowed by the code under test?): " % when
        + "; ".join("%s: %s" % e for e in found))


def _checked_phase(when):
    """Body of the setup/teardown wrappers: fail the phase on a non-empty log at its end.

    Nothing is cleared at a phase start, so an entry logged between phases (a
    late thread, collection) fails the next phase checked. A skip passes
    through untouched and leaves the log for the next check.
    """
    try:
        result = yield
    except pytest.skip.Exception:
        raise
    except BaseException as exc:
        found = _take()
        if found:
            raise _violation(when, found) from exc
        raise
    found = _take()
    if found:
        raise _violation(when, found)
    return result


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    lift = _network_lifted() if network_allowed(item) else contextlib.nullcontext()
    try:
        with lift:
            result = yield
    except BaseException:
        # The test already fails (or xfails on the raised violation); keep its exception.
        _take()
        raise
    found = _take()
    if found:
        raise _violation("call", found)
    return result


class _PhaseGuard:
    """Setup/teardown wrappers (registered at configure; the module already has a
    plain pytest_runtest_setup for flag skips)."""

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_setup(self, item):
        return (yield from _checked_phase("setup"))

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_teardown(self, item, nextitem):
        return (yield from _checked_phase("teardown"))


@pytest.fixture
def expect_violation():
    """Context manager factory: `with expect_violation("network"): ...`.

    Consumes only the entries of `kind` logged inside the block and fails if
    there are none. It does not catch the exception; nest pytest.raises.
    """

    @contextlib.contextmanager
    def _expect(kind):
        if kind not in violations.KINDS:
            raise ValueError("unknown violation kind %r" % (kind,))
        start = violations.size()
        try:
            yield
        finally:
            taken = violations.consume(kind, start)
        if not taken:
            pytest.fail("expected a %r violation inside the block; none was logged" % kind)

    return _expect


# ------------------------------------------------------------------ cwd restore


@pytest.fixture(scope="module", autouse=True)
def harness_cwd_restore():
    """Module scope: TestUtil's own tests rely on the chdir in setUpClass."""
    cwd = os.getcwd()
    yield
    if os.getcwd() != cwd:
        os.chdir(cwd)


# ------------------------------------------------------------------ Options folders


@pytest.fixture(autouse=True)
def options_folders_provider():
    """Tests play the host, which sets `Options.folders_provider` (`variety.host.run`).
    The provider asks `get_platform()` at each call, so an item reads its own FakePlatform
    folders (CHAR `_subject.make_options` unchanged). Restored after the item.
    In this plugin so pytester inner runs with `-p tests._harness.plugin` get it too."""
    import variety.platform as platform_pkg
    from variety.Options import Options

    previous = Options.folders_provider
    Options.folders_provider = lambda: platform_pkg.get_platform().known_folders()
    yield
    Options.folders_provider = previous


# ------------------------------------------------------------------ reporting


class _Recorder:
    """Counts call-phase passes (--min-passed)."""

    def __init__(self, config):
        self.config = config
        self.passed = 0

    def pytest_runtest_logreport(self, report):
        if report.when == "call" and report.passed and not hasattr(report, "wasxfail"):
            self.passed += 1


def _recorder(config):
    return config.pluginmanager.get_plugin("variety-recorder")


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    rec = _recorder(config)
    left = _take()
    if left:
        msg = "violation(s) logged after the last teardown: " + "; ".join("%s: %s" % e for e in left)
        tr = config.pluginmanager.get_plugin("terminalreporter")
        if tr is not None:
            tr.write_line("")
            tr.write_line(msg, red=True, bold=True)
        else:
            print(msg)
        if session.exitstatus == 0:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
    floor = config.getoption("--min-passed")
    if floor is None:
        return
    if rec.passed < floor:
        msg = "--min-passed %d: only %d tests passed (floor not met)" % (floor, rec.passed)
        tr = config.pluginmanager.get_plugin("terminalreporter")
        if tr is not None:
            tr.write_line("")  # ends a pending progress line
            tr.write_line(msg, red=True, bold=True)
        else:
            print(msg)
        if session.exitstatus == 0:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
