"""Pytest configuration and shared fixtures."""

import pytest
from pytest_mock import MockerFixture


@pytest.fixture
def mock_deterministic_session(mocker: MockerFixture) -> str:
    """Mock secrets.choice to yield a deterministic session token for tests."""
    fixed_token = "FixedSession123"
    mocker.patch("secrets.choice", side_effect=list(fixed_token * 10))
    return fixed_token
