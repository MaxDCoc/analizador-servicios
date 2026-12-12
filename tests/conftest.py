import pytest

from servicios.repositorio import Repositorio


@pytest.fixture
def repo(tmp_path):
    return Repositorio(tmp_path / "servicios.db")
