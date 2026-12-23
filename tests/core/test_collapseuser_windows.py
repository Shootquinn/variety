r"""CU-01: M5, `Util.collapseuser` with a native Windows home (TP-4.1a; D-13-1/2; W2-SE2 N-6).

Behavior under test (`[4.1a] M5`): the pattern is `^` + the home split on `/` and `\`, each
part `re.escape`d, joined by `[\\/]`, then `([\\/])`; the match is replaced by `~` + the
matched separator. A path equal to the home, or one whose prefix only resembles it, comes
back unchanged (upstream requires the separator after the home).

The home is set the way `_subject.set_home` sets it: USERPROFILE (read by
`ntpath.expanduser`) and HOME, restored by monkeypatch.
"""

import pytest

from variety.Util import Util

HOME = r"C:\Users\u"
REGEX_HOME = r"C:\Users\a.b+c(1)"

# case id → (home, [(path, expected), ...])
CASES = {
    "native_home": (HOME, [(r"C:\Users\u\.config\variety", r"~\.config\variety")]),
    "mixed_sep": (HOME, [("C:/Users/u/x", "~/x")]),
    "regex_chars": (REGEX_HOME, [(r"C:\Users\aXb+c(1)\x", r"C:\Users\aXb+c(1)\x"),
                                 (r"C:\Users\a.b+c(1)\x", r"~\x")]),
    "prefix_only": (HOME, [(r"C:\Users\u2\x", r"C:\Users\u2\x")]),
    "home_itself": (HOME, [(HOME, HOME)]),
}


@pytest.mark.parametrize("case", list(CASES))
def test_cu01_collapseuser_native_home(case, monkeypatch):
    """CU-01 (RED-B: every case raises `re.error` on the unescaped native home today)."""
    home, pairs = CASES[case]
    monkeypatch.setenv("USERPROFILE", home)
    monkeypatch.setenv("HOME", home)
    got = [(path, Util.collapseuser(path)) for path, _ in pairs]
    assert got == pairs
