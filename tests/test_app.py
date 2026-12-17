import json,threading,urllib.request,urllib.error
from http.server import ThreadingHTTPServer
import pytest
from coworking.app import make_handler

@pytest.fixture
def server(demo):
    s=ThreadingHTTPServer(('127.0.0.1',0),make_handler(*demo));t=threading.Thread(target=s.serve_forever,daemon=True);t.start();yield f'http://127.0.0.1:{s.server_port}';s.shutdown();s.server_close();t.join()
def post(server,path,data):
    req=urllib.request.Request(server+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'});return json.load(urllib.request.urlopen(req))
def test_chat_http(server): assert post(server,'/api/chat',{'message':'parking'})['route']=='rag'
def test_private_route_missing(server):
    with pytest.raises(urllib.error.HTTPError) as e: urllib.request.urlopen(server+'/api/reservations')
    assert e.value.code==404
def test_booking_http(server,monday):
    s={'room':'horizon','day':monday,'start':'10:00','end':'12:00'};assert post(server,'/api/quote',s)['total']==50
    r=post(server,'/api/reserve',{**s,'name':'Demo User','email':'demo@example.com'});assert r['reference'] and 'email' not in r
