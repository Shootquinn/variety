"""AL-01: `QtUIPort.alert` (TP-6.3a a1; `VarietyWindow.py:2068` WARNING, `:2446` INFO;
`tests/core/method_allocation.csv:113`, `:139`). `QMessageBox` is replaced on
`variety.qt.ui_port` by a recorder; no dialog is shown."""

import pytest

from tests.qt.test_ui_port import _Box, port  # noqa: F401 (fixture)


@pytest.mark.parametrize("case", ["warning", "info"])
def test_al01_alert(case, port):  # noqa: F811
    """AL-01 [warning] `alert("Copy failed", "m", warning=True)` → one `warning` call with
    that title and text; [info] → one `information` call."""
    port.alert("Copy failed", "m", warning=(case == "warning"))
    kind = "warning" if case == "warning" else "information"
    assert [c[0] for c in _Box.calls] == [kind], _Box.calls
    args = list(_Box.calls[0][1]) + list(_Box.calls[0][2].values())
    assert "Copy failed" in args and "m" in args, _Box.calls
