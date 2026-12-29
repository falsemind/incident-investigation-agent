from pathlib import Path

import pytest

from evaluations.replay import Bundle, load_bundle

ROOT = Path(__file__).resolve().parents[1]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--require-reviewed", action="store_true", help="Fail if the private replay inputs are missing")


@pytest.fixture(scope="session")
def bundle(pytestconfig: pytest.Config) -> Bundle:
    if not (ROOT / "datasets/private").exists() and not pytestconfig.getoption("--require-reviewed"):
        pytest.skip("Redis integration checks require the reviewed private evaluator bundle")
    return load_bundle(ROOT)
