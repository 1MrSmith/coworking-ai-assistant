import json,threading,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
import pytest
from coworking.app import make_handler

@pytest.fixture
def server(demo):
    s=ThreadingHTTPServer(('127.0.0.1',0),make_handler(*demo,admin_token='test-admin-token'));t=threading.Thread(target=s.serve_forever,daemon=True);t.start();yield f'http://127.0.0.1:{s.server_port}';s.shutdown();s.server_close();t.join()
def post(server,path,data):
    req=urllib.request.Request(server+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'});return json.load(urllib.request.urlopen(req))
def test_chat_http(server): assert post(server,'/api/chat',{'message':'parking'})['route']=='rag'
def test_private_route_missing(server):
    with pytest.raises(urllib.error.HTTPError) as e: urllib.request.urlopen(server+'/api/reservations')
    assert e.value.code==404
def test_booking_http(server,monday):
    s={'room':'horizon','day':monday,'start':'10:00','end':'12:00'};assert post(server,'/api/quote',s)['total']==50
    r=post(server,'/api/reserve',{**s,'name':'Demo User','email':'demo@example.com'});assert r['reference'] and 'email' not in r


def admin_post(server,path,data):
    req=urllib.request.Request(server+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer test-admin-token'});return json.load(urllib.request.urlopen(req))


def test_http_full_handoff(server,monday):
    s={'room':'horizon','day':monday,'start':'10:00','end':'12:00','name':'Demo User','email':'demo@example.com'}
    r=post(server,'/api/reserve',s);ref=r['reference'];assert r['status']=='pending'
    req=urllib.request.Request(server+'/api/admin/requests',headers={'Authorization':'Bearer test-admin-token'})
    queue=json.load(urllib.request.urlopen(req));assert queue['requests'][0]['reference']==ref and 'email' not in str(queue)
    assert admin_post(server,'/api/admin/decision',{'reference':ref,'decision':'approve'})['status']=='approved'
    assert post(server,'/api/status',{'reference':ref})['status']=='approved'


def test_http_admin_auth(server,monday):
    s={'room':'horizon','day':monday,'start':'10:00','end':'12:00','name':'Demo User','email':'demo@example.com'}
    ref=post(server,'/api/reserve',s)['reference']
    with pytest.raises(urllib.error.HTTPError) as e: post(server,'/api/admin/decision',{'reference':ref,'decision':'approve'})
    assert e.value.code==401
    with pytest.raises(urllib.error.HTTPError) as e: urllib.request.urlopen(server+'/api/admin/requests')
    assert e.value.code==401
    assert post(server,'/api/status',{'reference':ref})['status']=='pending'


def test_http_refuse(server,monday):
    r=post(server,'/api/reserve',{'room':'horizon','day':monday,'start':'10:00','end':'12:00','name':'Demo User','email':'demo@example.com'})
    assert admin_post(server,'/api/admin/decision',{'reference':r['reference'],'decision':'refuse'})['status']=='refused'
    assert post(server,'/api/status',{'reference':r['reference']})['status']=='refused'


def test_http_mcp_export_and_retry(server,monday):
    r=post(server,'/api/reserve',{'room':'horizon','day':monday,'start':'10:00','end':'12:00','name':'Demo User','email':'demo@example.com','car_number':'DEMO 123'})
    result=admin_post(server,'/api/admin/decision',{'reference':r['reference'],'decision':'approve'})
    assert result['export_status']=='stored' and 'car_number' not in str(result)
    assert admin_post(server,'/api/admin/storage/retry',{})=={'stored':1}


def test_http_mcp_retry_requires_auth(server):
    with pytest.raises(urllib.error.HTTPError) as e: post(server,'/api/admin/storage/retry',{})
    assert e.value.code==401
    with pytest.raises(urllib.error.HTTPError) as e: urllib.request.urlopen(server+'/private/confirmed_reservations.txt')
    assert e.value.code==404
