import importlib.util
import pytest
from coworking.app import build
from coworking.database import BookingError


def test_notification_contains_only_booking_details(demo,monday):
    bot,_=demo;r=bot.request_reservation('horizon',monday,'10:00','12:00','Private Name','private@example.com')
    notice=bot.admin.notify(r['reference']);assert 'Approval requested' in notice['message']
    assert 'private@example.com' not in str(notice) and 'Private Name' not in str(notice)
    assert bot.admin.inbox()[0]['reference']==r['reference']


def test_invalid_decision_and_reference(demo):
    bot,_=demo
    with pytest.raises(BookingError):bot.admin.decide('unknown','approve')
    with pytest.raises(BookingError):bot.admin.decide('unknown','yes')
    with pytest.raises(BookingError):bot.reservation_status(None)


def test_langchain_backend(tmp_path,monday):
    if importlib.util.find_spec('langchain_core') is None: pytest.skip('LangChain not installed in offline environment')
    bot,_=build(tmp_path,require_langchain=True);assert bot.admin.backend=='langchain-core'
    r=bot.request_reservation('horizon',monday,'10:00','12:00','Demo','demo@example.com')
    assert bot.admin.inbox()[0]['reference']==r['reference']
    assert bot.admin.decide(r['reference'],'approve')['status']=='approved'
    assert bot.reservation_status(r['reference'])['status']=='approved'
