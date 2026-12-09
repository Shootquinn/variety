import os

from variety.Util import Util

DEFAULT_PROFILE_PATH = "~/.config/variety/"
DEFAULT_PROFILES_ROOT = "~/.config/variety-profiles"

__profile_path = DEFAULT_PROFILE_PATH
# Roots of the last set_profile_path call (W2-SE2 F-3). A call without keywords restores
# upstream's, so the GTK shell and CHAR keep upstream values; the headless host passes the
# Platform's known_folders() roots.
__default_path = DEFAULT_PROFILE_PATH
__profiles_root = DEFAULT_PROFILES_ROOT


def set_profile_path(profile_path, *, default=None, profiles=None):
    if default is None:
        default = DEFAULT_PROFILE_PATH
    if profiles is None:
        profiles = DEFAULT_PROFILES_ROOT

    if not profile_path:
        profile_path = default

    # D-13-5: a native absolute path, or one holding "/" or os.sep, is a path; anything
    # else is a name, put under the profiles root
    if not (os.path.isabs(profile_path) or "/" in profile_path or os.sep in profile_path):
        profile_path = profiles.rstrip("/\\") + "/" + profile_path

    # make sure profile path has a trailing separator (native separators inside are kept)
    if not profile_path.endswith(("/", "\\")):
        profile_path += "/"

    global __profile_path, __default_path, __profiles_root
    __profile_path = profile_path
    __default_path = default
    __profiles_root = profiles


def get_profile_path(expanded=True):
    global __profile_path
    return os.path.expanduser(__profile_path) if expanded else __profile_path


def get_profile_short_name():
    return os.path.basename(get_profile_path()[:-1])


def get_profile_wm_class():
    return "Variety" + ("" if is_default_profile() else " (Profile: {})".format(get_profile_path()))


def _profile_key(p):
    # The formula of variety.platform.base.profile_key, held here because base.py cannot
    # import this module (Util.py imports variety.platform); PK-01 pins the two equal (S12r)
    return os.path.normcase(os.path.abspath(os.path.expanduser(p)))


def is_default_profile():
    """
    Are we using the default profile or a custom profile?
    """
    return _profile_key(get_profile_path()) == _profile_key(__default_path)


def get_profile_id():
    """
    Returns a dbus-and-filename-friendly identificator of the profile path
    """
    return Util.md5(os.path.normpath(get_profile_path()))[:10]


def get_desktop_file_name():
    if is_default_profile():
        return "variety.desktop"
    else:
        return "variety-{}-{}.desktop".format(get_profile_short_name(), get_profile_id())


def get_autostart_file_path():
    return os.path.join(os.path.expanduser("~/.config/autostart"), get_desktop_file_name())
