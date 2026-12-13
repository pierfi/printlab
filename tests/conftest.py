"""Shared pytest configuration."""

from pathlib import Path

import pytest
from hypothesis import settings

# Determinism (CLAUDE.md): hypothesis explores the same examples on every run.
settings.register_profile("default", derandomize=True, deadline=None, print_blob=True)
settings.load_profile("default")

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT
