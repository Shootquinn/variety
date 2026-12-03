"""B-02 known-bad (not collected; parsed by test_adapter_boundary.py): expect_violation("gi"), rule 4."""


def body(expect_violation):
    with expect_violation("gi"):
        pass
