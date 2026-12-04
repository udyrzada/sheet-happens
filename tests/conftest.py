import pytest

from sheet_happens.demo import DemoSheets, example_snapshot
from sheet_happens.services.history import History
from sheet_happens.services.service import RentalService


@pytest.fixture
def gateway():
    return DemoSheets(example_snapshot())


@pytest.fixture
def service(gateway, tmp_path):
    return RentalService(gateway, History(tmp_path / "history.sqlite3"))
