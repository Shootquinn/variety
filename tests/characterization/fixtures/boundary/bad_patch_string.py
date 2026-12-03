"""B-02 known-bad (not collected; parsed by test_adapter_boundary.py): string patch target."""

from unittest.mock import patch


def body():
    with patch("variety.VarietyWindow.subprocess"):
        pass
