r"""SPC-01: the PyInstaller spec `packaging/windows/variety.spec` (TP-9.1b; D9-2, D9-3; U9-2).

The spec text runs under `exec` with stub `Analysis`, `PYZ`, `EXE`, `COLLECT` and `SPECPATH` in
its namespace and a stub `PyInstaller.utils.hooks.collect_submodules`; each stub records its
arguments. Interface fixed by this red stage (DECLARED, S3): the spec imports nothing from
PyInstaller except `collect_submodules` from `PyInstaller.utils.hooks`; it passes `datas`,
`hiddenimports`, `excludes`, `optimize`, `name`, `console` and `upx` as keyword arguments;
`datas` sources are absolute or relative to `SPECPATH`.
"""

import sys
import types
from pathlib import Path

CLONE = Path(__file__).resolve().parents[2]
SPEC = CLONE / "packaging" / "windows" / "variety.spec"
DATAS = ("variety/data", "variety/locale", "variety/plugins/builtin")


class _Obj:
    def __init__(self, kind, args, kwargs):
        self.kind, self.args, self.kwargs = kind, args, kwargs
        self.pure, self.scripts, self.binaries, self.datas, self.zipfiles = [], [], [], [], []
        self.zipped_data, self.dependencies = [], []


def _run_spec(monkeypatch):
    calls = []

    def stub(kind):
        def make(*args, **kwargs):
            obj = _Obj(kind, args, kwargs)
            calls.append(obj)
            return obj
        return make

    def collect_submodules(package, *a, **k):
        return [package, package + ".stub_sub"]

    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_submodules = collect_submodules
    utils = types.ModuleType("PyInstaller.utils")
    utils.hooks = hooks
    root = types.ModuleType("PyInstaller")
    root.utils = utils
    monkeypatch.setitem(sys.modules, "PyInstaller", root)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils", utils)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)
    ns = {"__name__": "__main__", "__file__": str(SPEC), "SPECPATH": str(SPEC.parent),
          "Analysis": stub("Analysis"), "PYZ": stub("PYZ"), "EXE": stub("EXE"),
          "COLLECT": stub("COLLECT")}
    text = SPEC.read_text(encoding="utf-8")
    exec(compile(text, str(SPEC), "exec"), ns)
    return calls


def _of(calls, kind):
    return [c for c in calls if c.kind == kind]


def _exe(calls, name):
    found = [c for c in _of(calls, "EXE") if c.kwargs.get("name") == name]
    assert len(found) == 1, [c.kwargs.get("name") for c in _of(calls, "EXE")]
    return found[0]


def test_spc01_collect(monkeypatch):
    """[collect] one COLLECT named `Variety`, `upx=False`."""
    calls = _run_spec(monkeypatch)
    collects = _of(calls, "COLLECT")
    assert len(collects) == 1, len(collects)
    assert collects[0].kwargs.get("name") == "Variety", collects[0].kwargs
    assert collects[0].kwargs.get("upx") is False, collects[0].kwargs


def test_spc01_datas(monkeypatch):
    """[datas] each Analysis carries the three folder pairs, source = destination path."""
    calls = _run_spec(monkeypatch)
    analyses = _of(calls, "Analysis")
    assert analyses, "no Analysis"
    for a in analyses:
        pairs = set()
        for src, dest in a.kwargs.get("datas", []):
            src_path = Path(src) if Path(src).is_absolute() else SPEC.parent / src
            pairs.add((src_path.resolve(), dest.replace("\\", "/").strip("/")))
        for rel in DATAS:
            assert ((CLONE / rel).resolve(), rel) in pairs, (rel, sorted(pairs))


def test_spc01_flags(monkeypatch):
    """[flags] every Analysis `optimize=0`; EXE `Variety` `console=False`, `upx=False`."""
    calls = _run_spec(monkeypatch)
    for a in _of(calls, "Analysis"):
        assert a.kwargs.get("optimize") == 0, a.kwargs.get("optimize")
    exe = _exe(calls, "Variety")
    assert exe.kwargs.get("console") is False, exe.kwargs
    assert exe.kwargs.get("upx") is False, exe.kwargs


def test_spc01_hidden(monkeypatch):
    """[hidden] `hiddenimports` holds both `collect_submodules` results; `excludes` holds
    `gi`, `cairo`, `dbus`."""
    calls = _run_spec(monkeypatch)
    for a in _of(calls, "Analysis"):
        hidden = set(a.kwargs.get("hiddenimports", []))
        for name in ("variety", "variety.stub_sub", "jumble", "jumble.stub_sub"):
            assert name in hidden, (name, sorted(hidden))
        assert {"gi", "cairo", "dbus"} <= set(a.kwargs.get("excludes", [])), a.kwargs


def test_spc01_two_exes(monkeypatch):
    """[two_exes] (`[9.1b1]`, review §S4 R-2) EXE `variety-cli` `console=True`; both EXEs in
    the one COLLECT."""
    calls = _run_spec(monkeypatch)
    gui, cli = _exe(calls, "Variety"), _exe(calls, "variety-cli")
    assert cli.kwargs.get("console") is True, cli.kwargs
    assert cli.kwargs.get("upx") is False, cli.kwargs
    collects = _of(calls, "COLLECT")
    assert len(collects) == 1, len(collects)
    held = [x for x in collects[0].args if isinstance(x, _Obj)]
    assert any(x is gui for x in held) and any(x is cli for x in held), [x.kind for x in held]
