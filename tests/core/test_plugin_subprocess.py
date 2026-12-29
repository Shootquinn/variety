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

"""PU-01: the two quote plugins pass `Util.subprocess_kwargs()` to `subprocess.check_output`
(`FortuneSource.py:48`, `CustomUnixCommand.py:42` at
`7826928`).

`Util.subprocess_kwargs()` returns `get_platform().subprocess_kwargs()`; the session
FakePlatform's `subprocess_kwargs` is patched to `{"creationflags": 0x08000000}`. Each plugin
module's `subprocess` is replaced by a recorder (patched by attribute) whose `check_output`
records `(argv, kwargs)` and returns bytes; nothing is spawned. `CliSource` is built without
its `__init__` (which reads the profile's Options) and given `options.quotes_unix_cmd`.
"""

import importlib
import subprocess
from types import SimpleNamespace

import pytest

from variety.platform import get_platform

CREATE_NO_WINDOW = 0x08000000


class _CheckOutput:
    def __init__(self, out):
        self.out = out
        self.calls = []

    def check_output(self, cmd, *args, **kwargs):
        self.calls.append((list(cmd), dict(kwargs)))
        return self.out

    def __getattr__(self, name):
        return getattr(subprocess, name)


@pytest.mark.parametrize("case", ["fortune", "custom"])
def test_pu01_plugin_subprocess_kwargs(case, monkeypatch):
    """PU-01: [fortune] `FortuneSource().get_random()` → one
    `check_output` call with `["fortune"]` and `creationflags` 0x08000000; [custom]
    `CliSource` (`CustomUnixCommand.py`) with `quotes_unix_cmd` `["x"]` → one call with
    `["x"]` and the kwargs."""
    monkeypatch.setattr(get_platform(), "subprocess_kwargs",
                        lambda: {"creationflags": CREATE_NO_WINDOW})
    if case == "fortune":
        # FT-01: the plugin runs the path `tool_path("fortune")` gives;
        # the fake gives the bare name here, the argv of both forms
        monkeypatch.setitem(get_platform()._tools, "fortune", "fortune")
        mod = importlib.import_module("variety.plugins.builtin.quotes.FortuneSource")
        rec = _CheckOutput(b"A quote -- Someone")
        monkeypatch.setattr(mod, "subprocess", rec)
        mod.FortuneSource().get_random()
        want = ["fortune"]
    else:
        mod = importlib.import_module("variety.plugins.builtin.quotes.CustomUnixCommand")
        rec = _CheckOutput(b"output")
        monkeypatch.setattr(mod, "subprocess", rec)
        src = mod.CliSource.__new__(mod.CliSource)
        src.options = SimpleNamespace(quotes_unix_cmd=["x"])
        src.get_random()
        want = ["x"]
    assert rec.calls == [(want, {"creationflags": CREATE_NO_WINDOW})], rec.calls


FORTUNE_TOOL = "C:/tools/fortune/fortune.exe"


@pytest.mark.parametrize("case", ["path", "none"])
def test_ft01_fortune_tool_path(case, monkeypatch):
    """FT-01 (upstream runs the bare name at `FortuneSource.py:49`).
    `FortuneSource.get_random` runs the path `Platform.tool_path("fortune")` returns
    (`variety/platform/base.py:304`; `variety/platform/fake.py:171`). [path] the session
    FakePlatform gives `FORTUNE_TOOL` → one `check_output` call whose argv is that path
    alone, with the `subprocess_kwargs()` of the platform, and the quote and author of the
    output. [none] the fake gives None → `[]` and no subprocess call."""
    platform = get_platform()
    monkeypatch.setattr(platform, "subprocess_kwargs",
                        lambda: {"creationflags": CREATE_NO_WINDOW})
    if case == "path":
        monkeypatch.setitem(platform._tools, "fortune", FORTUNE_TOOL)
    else:
        monkeypatch.delitem(platform._tools, "fortune", raising=False)
    assert platform.tool_path("fortune") == (FORTUNE_TOOL if case == "path" else None)
    mod = importlib.import_module("variety.plugins.builtin.quotes.FortuneSource")
    rec = _CheckOutput(b"A quote -- Someone")
    monkeypatch.setattr(mod, "subprocess", rec)
    got = mod.FortuneSource().get_random()
    if case == "path":
        assert rec.calls == [([FORTUNE_TOOL], {"creationflags": CREATE_NO_WINDOW})], rec.calls
        assert [(q["quote"], q["author"]) for q in got] == [("A quote", "Someone")], got
    else:
        assert (got, rec.calls) == ([], []), (got, rec.calls)
