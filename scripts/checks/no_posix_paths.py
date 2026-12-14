r"""NP-01 checker (TP-5.4c, `[5.4c]`): no POSIX paths in the Core-boundary list or the shipped
`variety.conf`.

Usage: no_posix_paths.py [PATH ...]

Scans the given files, or with no PATH the Core-boundary list (`boundary_files()` from the
sibling core_boundary.py) plus `variety/data/config/variety.conf`. In `.py` files it reads
string constants (module, class and function docstrings excluded); in other files every line.
A hit is a value holding `/usr/`, `/etc/`, `/home/`, `/tmp/`, `/var/`, `/opt/` or `/bin/` at
its start or after a space, `|`, `=`, `:` or quote, or holding `~/.config`. `EXCLUSIONS` names
the accepted hits by (repo path, constant or line text) with a reason. Prints
`posix: <path>:<line>: <text>` per hit and `scanned <n> file(s), <m> hit(s)`; exit 1 on any
hit, else 0. Stdlib only.
"""

import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_boundary import CLONE, boundary_files  # sibling module (S14 C-49)

CONF = CLONE / "variety" / "data" / "config" / "variety.conf"

POSIX = re.compile(r"(?:^|[\s|=:\"'])/(?:usr|etc|home|tmp|var|opt|bin)/|~/\.config")

# (repo path, exact constant value or line text) -> reason. Each is listed by the S19 [zero]
# run; reviewed by the SWE at S20 (TP-5.4c).
EXCLUSIONS = {
    # variety/plugins/builtin/display_modes/LegacyDisplayModesPlugin.py:23
    ('variety/plugins/builtin/display_modes/LegacyDisplayModesPlugin.py',
     'Display mode is controlled by your OS Appearance settings and by the logic for your desktop environment in ~/.config/variety/scripts/set_wallpaper. Provides compatibility with past Variety versions.'):
        'user-facing description of the legacy OS display mode (Linux set_wallpaper script); text, never opened',
    # variety/profile.py:5
    ('variety/profile.py',
     '~/.config/variety/'):
        'DEFAULT_PROFILE_PATH: upstream default (TP-5.4c); Windows roots come from known_folders() (4.1a)',
    # variety/profile.py:6
    ('variety/profile.py',
     '~/.config/variety-profiles'):
        'DEFAULT_PROFILES_ROOT: upstream default (TP-5.4c); Windows roots come from known_folders() (4.1a)',
    # variety/profile.py:81
    ('variety/profile.py',
     '~/.config/autostart'):
        'Linux .desktop autostart path; Windows autostart is the Run key (5.2a)',
    # variety/Texts.py:82
    ('variety/Texts.py',
     "When you choose to save quotes to Favorites, these are by default saved to {PROFILE_PATH}favorite_quotes.txt. This file is compatible with Variety's local files quote source. If you want to use it - copy it to ~/.config/variety/pluginconfig/quotes/ and enable the Local Files quote source. This file is also compatible with the Unix fortune utility."):
        'user-facing text naming the upstream default location',
    # variety/Util.py:719
    ('variety/Util.py',
     '/home/'):
        'is_home_encrypted ecryptfs probe (Linux); callers: GTK PreferencesVarietyDialog only after D-14b-3',
    # variety/Util.py:719
    ('variety/Util.py',
     '/home/.ecryptfs/'):
        'is_home_encrypted ecryptfs probe (Linux); callers: GTK PreferencesVarietyDialog only after D-14b-3',
    # variety/VarietyOptionParser.py:69
    ('variety/VarietyOptionParser.py',
     'Profile name or full path to the configuration folder Variety should use. If not specified, this is ~/.config/variety/. If just a name is used instead of a full path, the profile folder will be ~/.config/variety-profiles/<name>. Use only when initially starting Variety - changing the profile path requires restart. Several instances of Variety can be started when using different profiles, each with its own separate configuration. This can be used for example to control several different screens or workspaces under desktop environments like XFCE which allow this. To pass commands to a running instance, pass the same --profile argument as the one it was started with in subsequent commands.'):
        '--profile help text naming the upstream default',
    # variety/VarietyOptionParser.py:260
    ('variety/VarietyOptionParser.py',
     "Sets and applies an option. The option names are the same that are used in Variety's config file ~/.config/variety/variety.conf. Multiple options can be set in a single command. Example: 'variety --set-option icon Dark --set-option clock_enabled True'. USE WITH CAUTION: You are changing the settings file directly in an unguarded way."):
        '--set-option help text naming the upstream config file',
    # variety/data/config/variety.conf:213
    ('variety/data/config/variety.conf',
     '# quotes_unix_cmd = /bin/python3 ~/scripts/life_calendar.py'):
        'commented quotes_unix_cmd example for the Unix command quote source (POSIX feature)',
}


def _display(path):
    p = Path(path).resolve()
    try:
        return p.relative_to(CLONE).as_posix()
    except ValueError:
        return str(p)


def _docstring_ids(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _py_hits(text):
    tree = ast.parse(text)
    docs = _docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docs and POSIX.search(node.value):
            yield node.lineno, node.value


def _line_hits(text):
    for n, line in enumerate(text.splitlines(), 1):
        if POSIX.search(line):
            yield n, line


def findings(paths):
    out = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        rel = _display(path)
        hits = _py_hits(text) if str(path).endswith(".py") else _line_hits(text)
        for line, value in hits:
            if (rel, value) not in EXCLUSIONS:
                out.append((rel, line, value))
    return out


def main(argv):
    paths = [Path(a) for a in argv] if argv else list(boundary_files()) + [CONF]
    found = findings(paths)
    for path, line, value in found:
        print("posix: %s:%d: %s" % (path, line, value.strip()[:120]))
    print("scanned %d file(s), %d hit(s)" % (len(paths), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
