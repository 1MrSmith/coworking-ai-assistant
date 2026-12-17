from concurrent.futures import ThreadPoolExecutor
import pytest
from coworking.database import BookingError
from coworking.app import build


def submit(bot, day, start='10:00', end='12:00'):
    return bot.request_reservation('horizon',day,start,end,'Demo User','demo@example.com')


def test_pending_does_not_book(demo,monday):
    bot,db=demo;r=submit(bot,monday)
    assert r['status']=='pending' and 'email' not in r
    with db.connect() as c: assert c.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]==0


def test_approved_atomic_and_idempotent(demo,monday):
    bot,db=demo;r=submit(bot,monday);ref=r['reference']
    result=bot.admin.decide(ref,'approve');assert result['status']=='approved'
    assert bot.admin.decide(ref,'approve')==result
    with db.connect() as c: assert c.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]==1
    with pytest.raises(BookingError): bot.admin.decide(ref,'refuse')


def test_refusal_releases_slot(demo,monday):
    bot,db=demo;r=submit(bot,monday);assert bot.admin.decide(r['reference'],'refuse')['status']=='refused'
    assert db.quote('horizon',monday,'10:00','12:00')['total']==50


def test_conflicting_approvals(demo,monday):
    bot,db=demo;refs=[submit(bot,monday)['reference'] for _ in range(2)]
    def approve(ref):
        try: return bot.admin.decide(ref,'approve')['status']
        except BookingError: return 'conflict'
    with ThreadPoolExecutor(2) as pool: assert sorted(pool.map(approve,refs))==['approved','conflict']
    assert len(bot.admin.inbox())==1


def test_price_change(demo,monday):
    bot,db=demo;ref=submit(bot,monday)['reference']
    with db.connect() as c:c.execute("UPDATE rooms SET rate=30 WHERE id='horizon'")
    with pytest.raises(BookingError,match='Price changed'): bot.admin.decide(ref,'approve')
    assert bot.reservation_status(ref)['status']=='pending'


def test_persists_after_restart(tmp_path,monday):
    bot,_=build(tmp_path);ref=submit(bot,monday)['reference'];bot,_=build(tmp_path)
    assert bot.admin.inbox()[0]['reference']==ref
    assert bot.admin.decide(ref,'refuse')['status']=='refused'


def test_bad_contact(demo,monday):
    with pytest.raises(BookingError):demo[0].request_reservation('horizon',monday,'10:00','12:00','User','bad')
