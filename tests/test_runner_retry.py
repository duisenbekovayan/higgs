"""The runner's transient-classifier catches the right errors.

We do not actually invoke the agent here — we just validate the
classification. Asserting this once in a unit test is much cheaper than
occasionally debugging it live.
"""

from drleval.runner import _is_transient


def test_transient_http():
    assert _is_transient(Exception("APIStatusError: 429 Too Many Requests"))
    assert _is_transient(Exception("504 Gateway Timeout"))
    assert _is_transient(Exception("anthropic.APIConnectionError"))
    assert _is_transient(Exception("Overloaded"))


def test_not_transient_assertion():
    # A python AssertionError (e.g. from bad tool args) must NOT be retried.
    assert not _is_transient(AssertionError("final_answer should contain 2012"))
    assert not _is_transient(ValueError("not a URL"))
