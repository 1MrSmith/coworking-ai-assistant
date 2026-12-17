from concurrent.futures import ThreadPoolExecutor
import os
import pytest
from coworking.reservation_export import clean_car, clean_name, ExportError, export_approved
from coworking.database import BookingError


def test_validate_fields():
    assert clean_car('demo 123')=='DEMO 123' and clean_car(None)=='NO CAR'
    for value in ['A|B','A\nB','A/B']:
        with pytest.raises(ExportError): clean_car(value)
    for value in ['A|B','A\nB','A\u202eB']:
        with pytest.raises(ExportError): clean_name(value)


def test_exact_file_approved_only(demo,monday):
    bot,db=demo
    def submit(room,car): return bot.request_reservation(room,monday,'10:00','12:00','Synthetic Guest','test@example.com',car)
    a=submit('horizon','demo 123'); b=submit('summit','NO CAR'); submit('focus','demo 456')
    bot.admin.decide(b['reference'],'refuse')
    assert not (db.path.parent/'private/confirmed_reservations.txt').exists()
    r=bot.admin.decide(a['reference'],'approve')
    f=db.path.parent/'private/confirmed_reservations.txt'
    assert f.read_text()==f"Synthetic Guest | DEMO 123 | {monday} 10:00-12:00 | {r['decided_at']}\n"
    assert r['export_status']=='stored' and 'email' not in r and 'car_number' not in r
    if os.name=='posix': assert f.stat().st_mode & 0o777==0o600
    bot.admin.decide(a['reference'],'approve'); assert len(f.read_text().splitlines())==1
    with pytest.raises(ExportError): export_approved(db.path,b['reference'])


def test_parallel_approvals_no_lost_lines(demo,monday):
    bot,db=demo
    refs=[bot.request_reservation(room,monday,'10:00','12:00','Demo','test@example.com',car)['reference'] for room,car in [('horizon','A1'),('summit','B2')]]
    with ThreadPoolExecutor(2) as pool: list(pool.map(lambda ref:bot.admin.decide(ref,'approve'),refs))
    assert len((db.path.parent/'private/confirmed_reservations.txt').read_text().splitlines())==2


def test_bad_input_rejected(demo,monday):
    with pytest.raises(BookingError): demo[0].request_reservation('horizon',monday,'10:00','12:00','A|B','a@b.com','123')
