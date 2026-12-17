import datetime as dt
import pytest
from coworking.app import build

@pytest.fixture
def demo(tmp_path): return build(tmp_path)

@pytest.fixture
def monday():
    today=dt.date.today(); return (today+dt.timedelta(days=(7-today.weekday())%7 or 7)).isoformat()
