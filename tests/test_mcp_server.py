from coworking.mcp_server import MCPServer, TOOL


def req(server,method,params=None): return server.handle({'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})


def ready(server):
    assert req(server,'initialize')['result']['protocolVersion']=='2025-11-25'
    assert server.handle({'jsonrpc':'2.0','method':'notifications/initialized'}) is None


def test_handshake_and_tool_schema(demo):
    s=MCPServer(demo[1].path); assert 'error' in req(s,'tools/list'); ready(s)
    assert req(s,'tools/list')['result']['tools']==[TOOL]
    assert 'error' in req(s,'unknown')


def test_reject_arbitrary_path_and_unapproved(demo,monday):
    bot,db=demo;s=MCPServer(db.path);ready(s)
    r=bot.request_reservation('horizon',monday,'10:00','12:00','Demo','demo@example.com','D1')
    assert 'error' in req(s,'tools/call',{'name':TOOL['name'],'arguments':{'path':'../../secret'}})
    assert req(s,'tools/call',{'name':TOOL['name'],'arguments':{'reference':r['reference']}})['result']['isError']
    assert not (db.path.parent/'private/confirmed_reservations.txt').exists()


def test_malformed_rpc(demo):
    s=MCPServer(demo[1].path)
    assert s.handle([])['error']['code']==-32600
    assert req(s,'initialize',[])['result']['protocolVersion']=='2025-11-25' # helper uses empty object
    assert s.handle({'jsonrpc':'2.0','id':3,'method':'tools/list','params':[]})['error']['code']==-32602
