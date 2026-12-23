"""QC-01: the Qt test platform (TP-6.3a a1; Manager §4 item 15; SE N-3).

[offscreen] inside a `qt` item the platform is `offscreen`. [marker] a pytester inner run of a
copy of `tests/qt/conftest.py` with one unmarked test in its directory: `-m "not qt"`
deselects it, `-m qt` runs it.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent

_INNER = '''
def test_inner():
    assert True
'''


def test_qc01_offscreen(request):
    """QC-01 [offscreen]: `QGuiApplication.platformName() == "offscreen"` in a `qt` item."""
    from PySide6.QtGui import QGuiApplication

    assert request.node.get_closest_marker("qt") is not None
    assert QGuiApplication.platformName() == "offscreen", QGuiApplication.platformName()


def test_qc01_marker(pytester):
    """QC-01 [marker]: the copied conftest marks its directory's items `qt` by directory."""
    conftest = (HERE / "conftest.py").read_text(encoding="utf-8")
    pytester.makeini("[pytest]\nmarkers =\n    qt: needs a Qt application (offscreen)\n")
    sub = pytester.mkpydir("qtdir")
    (sub / "conftest.py").write_text(conftest, encoding="utf-8")
    (sub / "test_inner.py").write_text(_INNER, encoding="utf-8")
    r = pytester.runpytest_subprocess("-m", "not qt", "-p", "no:cacheprovider")
    r.assert_outcomes(passed=0)
    assert "1 deselected" in r.stdout.str(), r.stdout.str()
    r = pytester.runpytest_subprocess("-m", "qt", "-p", "no:cacheprovider")
    r.assert_outcomes(passed=1)
