import io

import pytest

from diff_gremlin.github import DiffTooLarge, read_bounded


def test_read_bounded_returns_data_within_limit():
    assert read_bounded(io.BytesIO(b"abc"), 3) == b"abc"


def test_read_bounded_rejects_data_over_limit():
    with pytest.raises(DiffTooLarge):
        read_bounded(io.BytesIO(b"abcd"), 3)
