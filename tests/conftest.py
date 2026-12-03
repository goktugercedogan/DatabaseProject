from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def read_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def read_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def fixture_bytes():
    return read_bytes


@pytest.fixture
def fixture_text():
    return read_text


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", default=False,
                     help="also run tests that contact tff.org and Wikipedia")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--live"):
        return
    skip = pytest.mark.skip(reason="needs --live (contacts real websites)")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
