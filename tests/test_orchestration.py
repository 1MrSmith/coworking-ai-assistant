import importlib.util
import pytest
from coworking.app import build
from coworking.database import BookingError
from coworking.mcp_client import MCPError


def payload(day, room='horizon'):
    return dict(room=room, day=day, start='10:00', end='12:00', name='Synthetic Guest',
                email='demo@example.com', car_number='DEMO 123')


def test_chat_quote_and_status_routes(demo, monday):
    graph = demo[0].orchestration
    assert graph.invoke('chat', {'message':'parking'})['trace'] == ['user_interaction']
    assert graph.run('quote', payload(monday))['total'] == 50
    with pytest.raises(BookingError): graph.run('status', {'reference':'unknown'})


def test_graph_full_approval(demo, monday):
    bot, db = demo
    graph = bot.orchestration
    submitted = graph.invoke('reserve', payload(monday))
    ref = submitted['result']['reference']
    assert submitted['trace'] == ['submit_request','notify_administrator']
    assert graph.run('inbox')['requests'][0]['reference'] == ref
    assert not (db.path.parent/'private/confirmed_reservations.txt').exists()
    approved = graph.invoke('decision', {'reference':ref,'decision':'approve'})
    assert approved['trace'] == ['administrator_approval','record_data']
    assert approved['result']['export_status'] == 'stored'
    assert 'Synthetic Guest | DEMO 123 |' in (db.path.parent/'private/confirmed_reservations.txt').read_text()
    assert graph.run('status', {'reference':ref})['status'] == 'approved'


def test_refusal_never_calls_mcp(demo, monday, monkeypatch):
    bot, db = demo
    graph = bot.orchestration
    ref = graph.run('reserve', payload(monday))['reference']
    def forbidden(*args): pytest.fail('Refusal invoked MCP')
    monkeypatch.setattr(bot.admin.storage,'export',forbidden)
    result = graph.invoke('decision', {'reference':ref,'decision':'refuse'})
    assert result['trace'] == ['administrator_approval']
    assert result['result']['status'] == 'refused'
    assert not (db.path.parent/'private/confirmed_reservations.txt').exists()


def test_durable_resume_and_recovery(tmp_path, monday, monkeypatch):
    bot, db = build(tmp_path)
    ref = bot.orchestration.run('reserve', payload(monday))['reference']
    bot, db = build(tmp_path)  # Human can respond after server restart.
    def unavailable(*args): raise MCPError('Simulated outage')
    with monkeypatch.context() as m:
        m.setattr(bot.admin.storage,'export',unavailable)
        result = bot.orchestration.run('decision', {'reference':ref,'decision':'approve'})
        assert result['status'] == 'approved' and result['export_status'] == 'pending'
    assert bot.orchestration.run('retry') == {'stored':1}
    assert bot.orchestration.run('decision', {'reference':ref,'decision':'approve'})['export_status'] == 'stored'
    assert len((tmp_path/'private/confirmed_reservations.txt').read_text().splitlines()) == 1


def test_real_langgraph_pipeline(tmp_path, monday):
    if importlib.util.find_spec('langgraph') is None: pytest.skip('LangGraph unavailable locally')
    bot, _ = build(tmp_path, require_langgraph=True, require_langchain=True)
    graph = bot.orchestration
    assert graph.backend == 'langgraph' and graph.graph is not None
    assert graph.invoke('chat', {'message':'parking'})['trace'] == ['user_interaction']
    ref = graph.run('reserve', payload(monday))['reference']
    assert graph.invoke('decision', {'reference':ref,'decision':'approve'})['trace'] == ['administrator_approval','record_data']
    assert graph.run('status', {'reference':ref})['export_status'] == 'stored'
    ref = graph.run('reserve', payload(monday,'summit'))['reference']
    assert graph.invoke('decision', {'reference':ref,'decision':'refuse'})['trace'] == ['administrator_approval']


def test_unknown_event(demo):
    with pytest.raises(BookingError): demo[0].orchestration.invoke('unknown')
