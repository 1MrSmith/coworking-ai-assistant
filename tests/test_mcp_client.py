import pytest
from coworking.app import build
from coworking.mcp_client import ReservationMCPClient,MCPError


def test_real_stdio_roundtrip(demo,monday):
    bot,db=demo;r=bot.request_reservation('horizon',monday,'10:00','12:00','Demo','demo@example.com','CAR 1')
    with pytest.raises(MCPError): ReservationMCPClient(db.path).export(r['reference'])
    bot.admin.store.decide(r['reference'],'approve')
    assert ReservationMCPClient(db.path).export(r['reference'])=={'stored':1}
    assert bot.reservation_status(r['reference'])['export_status']=='stored'


def test_failure_and_retry(demo,monday,monkeypatch):
    bot,db=demo;r=bot.request_reservation('horizon',monday,'10:00','12:00','Demo','demo@example.com')
    def fail(*args): raise MCPError('Simulated outage')
    with monkeypatch.context() as m:
        m.setattr(bot.admin.storage,'export',fail)
        result=bot.admin.decide(r['reference'],'approve')
        assert result['status']=='approved' and result['export_status']=='pending'
    bot,_=build(db.path.parent)
    assert bot.reservation_status(r['reference'])['export_status']=='stored'
    assert bot.admin.retry_storage()=={'stored':1}


def test_missing_database(tmp_path):
    with pytest.raises(MCPError): ReservationMCPClient(tmp_path/'missing.db').export()
