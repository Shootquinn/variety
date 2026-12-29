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

r"""LH-01: live hooks on this host (`live_windows`, --run-live; zero: each hook echoes its
args). No desktop item is touched; the autouse `desktop_state`
fixture still wraps each case. `.ps1` runs `powershell.exe` under the live lift only.

Each fixture hook writes its argv and the four `VARIETY_*` values to `<tmp>\out.json`. The hook
folder is `<tmp>\h k\` (a space in the path). The `.bat` / `.cmd` hook copies `%~1`..`%~4`
into variables and has this interpreter write the JSON; the `.ps1` hook uses `$args` and
`ConvertTo-Json`; the `.py` hook uses `sys.argv`.

Arg 3 is `a&b %PATH% x^y "q"`. `"` and `^` reach a batch hook intact only through `VARIETY_*`,
so [bat] and [cmd] assert args 1, 2, 4 positionally and all four `VARIETY_*` values,
and print the received `%~3`; [ps1] and [py] assert all four both ways. [timeout]
runs a `.bat` with `ping -n 12 127.0.0.1` (loopback only) at `timeout=2`.
"""

import json
import sys
import time

import pytest

pytestmark = pytest.mark.live_windows

VARS = ("VARIETY_WALLPAPER", "VARIETY_AUTO", "VARIETY_ORIGINAL", "VARIETY_DISPLAY_MODE")

# No `%` in the text cmd.exe reads: it would expand it.
_DUMP = ("import json, os; json.dump({{'argv': [os.environ['A' + str(i)] for i in range(1, 5)], "
         "'env': {{k: os.environ.get(k) for k in {0!r}}}}}, open(r'{1}', 'w', encoding='utf-8'))")


def _hook(folder, ext, out):
    path = folder / ("set_wallpaper" + ext)
    if ext in (".bat", ".cmd"):
        dump = _DUMP.format(VARS, out)
        assert "%" not in dump, dump
        text = ("@echo off\r\n"
                'set "A1=%~1"\r\nset "A2=%~2"\r\nset "A3=%~3"\r\nset "A4=%~4"\r\n'
                + '"' + sys.executable + '" -c "' + dump + '"\r\n')
    elif ext == ".ps1":
        names = ", ".join("'%s'" % k for k in VARS)
        text = ("$envs = @{}; foreach ($k in @(%s)) { $envs[$k] = [Environment]::GetEnvironmentVariable($k) }\r\n"
                "@{ argv = @($args); env = $envs } | ConvertTo-Json -Depth 3 | "
                "Set-Content -Encoding utf8 -LiteralPath '%s'\r\n" % (names, out))
    else:
        text = ("import json, os, sys\n"
                "json.dump({'argv': sys.argv[1:], 'env': {k: os.environ.get(k) for k in %r}}, "
                "open(r'%s', 'w', encoding='utf-8'))\n" % (VARS, out))
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("ext", [".bat", ".cmd", ".ps1", ".py", "timeout"])
def test_lh01_live_hook_args(ext, tmp_path):
    """LH-01: args `[<tmp>\\a b.jpg, "true", 'a&b %PATH% x^y "q"', "zoom"]` through
    `WindowsPlatform().run_hook` → rc 0 within 10 s; the four `VARIETY_*` values equal the
    args; [bat], [cmd] args 1, 2, 4 equal and `%~3` printed; [ps1], [py] all four argv equal.
    [timeout] `.bat` with `ping -n 12 127.0.0.1`, `timeout=2` → `HookResult(None, "", True)`
    within 6 s."""
    from variety.platform.base import HookResult
    from variety.platform.windows import WindowsPlatform

    folder = tmp_path / "h k"
    folder.mkdir()
    if ext == "timeout":
        hook = folder / "set_wallpaper.bat"
        hook.write_text("@echo off\r\nping -n 12 127.0.0.1 > nul\r\n", encoding="utf-8")
        t = time.monotonic()
        r = WindowsPlatform().run_hook(str(hook), [], timeout=2)
        elapsed = time.monotonic() - t
        print("LH-01 [timeout] %r after %.2f s" % (r, elapsed), flush=True)
        assert r == HookResult(None, "", True) and elapsed < 6, (r, elapsed)
        return
    out = tmp_path / "out.json"
    hook = _hook(folder, ext, out)
    args = [str(tmp_path / "a b.jpg"), "true", 'a&b %PATH% x^y "q"', "zoom"]
    t = time.monotonic()
    r = WindowsPlatform().run_hook(str(hook), args, timeout=10)
    assert time.monotonic() - t < 10, r
    assert (r.rc, r.timed_out) == (0, False), r
    data = json.loads(out.read_text(encoding="utf-8-sig"))
    print("LH-01 [%s] argv %r env %r" % (ext, data["argv"], data["env"]), flush=True)
    assert [data["env"][k] for k in VARS] == args, data
    if ext in (".bat", ".cmd"):
        got = data["argv"]
        assert [got[0], got[1], got[3]] == [args[0], args[1], args[3]], data
    else:
        assert data["argv"] == args, data
