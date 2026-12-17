import pytest
from coworking.database import BookingError
from concurrent.futures import ThreadPoolExecutor

def test_quote_price(demo,monday): assert demo[1].quote('horizon',monday,'10:00','12:00')['total']==50
def test_booking_no_private_fields(demo,monday):
    r=demo[1].reserve('horizon',monday,'10:00','12:00','Test Person','test@example.com'); assert r['reference'].startswith('NS-') and 'email' not in r and 'name' not in r
    with pytest.raises(BookingError,match='already reserved'): demo[1].quote('horizon',monday,'11:00','13:00')
def test_back_to_back(demo,monday):
    db=demo[1];db.reserve('horizon',monday,'10:00','12:00','Test','test@example.com'); assert db.quote('horizon',monday,'12:00','13:00')['total']==25
@pytest.mark.parametrize('start,end',[('07:00','09:00'),('12:00','10:00'),('99:99','12:00')])
def test_invalid_times(demo,monday,start,end):
    with pytest.raises(BookingError): demo[1].quote('horizon',monday,start,end)
def test_concurrent_conflict(demo,monday):
    db=demo[1]
    def reserve(_):
        try: db.reserve('horizon',monday,'10:00','12:00','Test','test@example.com'); return True
        except BookingError: return False
    with ThreadPoolExecutor(2) as pool: assert sum(pool.map(reserve,range(2)))==1
def test_invalid_email(demo,monday):
    with pytest.raises(BookingError): demo[1].reserve('horizon',monday,'10:00','12:00','Test','bad')
def test_sql_parameterization(demo,monday):
    with pytest.raises(BookingError): demo[1].quote("horizon' OR 1=1 --",monday,'10:00','12:00')
