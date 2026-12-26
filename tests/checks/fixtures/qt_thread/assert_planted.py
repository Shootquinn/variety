"""TA-10 [no_assert] control: an `assert` statement in a function no thread runs is
reported (`python -O` removes it). Never imported."""


def helper(value):
    assert value is not None  # hit: assert
    return value
