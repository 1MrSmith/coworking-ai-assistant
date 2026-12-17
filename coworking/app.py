"""Local HTTP application with two agents and token-protected human approval."""
import argparse
import json
import os
import secrets
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .database import Database, BookingError
from .vector_store import VectorStore
from .generator import GroundedGenerator
from .chatbot import Chatbot
from .approval_store import ApprovalStore
from .admin_agent import AdministratorAgent
from .mcp_client import MCPError

ROOT=Path(__file__).resolve().parents[1]

def build(data_dir,model='',require_langchain=False):
    path=Path(data_dir); db=Database(path/'coworking.db'); store=VectorStore(path/'vectors.db')
    store.index(json.loads((ROOT/'data/knowledge.json').read_text(encoding='utf-8')))
    admin=AdministratorAgent(ApprovalStore(db),require_langchain)
    with db.connect() as c:
        has_approved=c.execute("SELECT 1 FROM approval_requests WHERE status='approved' LIMIT 1").fetchone()
    if has_approved:
        try: admin.retry_storage()
        except MCPError: pass
    return Chatbot(store,db,GroundedGenerator(model),admin),db

def make_handler(bot,db,admin_token=None):
    admin_token = admin_token or secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass # Do not log chat or contact data.
        def send_json(self,obj,status=200):
            body=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
        def authorized(self):
            return hmac.compare_digest(self.headers.get('Authorization','').encode(), ('Bearer '+admin_token).encode())
        def do_GET(self):
            if self.path in ('/','/admin'):
                body=(ROOT/'coworking'/('admin.html' if self.path=='/admin' else 'index.html')).read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
            elif self.path=='/api/rooms': self.send_json(db.rooms())
            elif self.path=='/api/admin/requests':
                if not self.authorized(): self.send_json({'error':'Administrator authorization required'},401); return
                self.send_json({'requests':bot.admin.inbox(),'backend':bot.admin.backend})
            else: self.send_json({'error':'Not found'},404)
        def do_POST(self):
            try:
                if self.path.startswith('/api/admin/') and not self.authorized():
                    self.send_json({'error':'Administrator authorization required'},401); return
                if self.headers.get_content_type()!='application/json': raise ValueError()
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise ValueError()
                payload=json.loads(self.rfile.read(size))
                if not isinstance(payload,dict): raise ValueError()
                if self.path=='/api/chat': self.send_json(bot.ask(payload.get('message')))
                elif self.path in ('/api/quote','/api/reserve'):
                    args=[payload.get(key) for key in ('room','day','start','end')]
                    result=db.quote(*args) if self.path=='/api/quote' else bot.request_reservation(*args,payload.get('name'),payload.get('email'),payload.get('car_number'))
                    self.send_json(result)
                elif self.path=='/api/status': self.send_json(bot.reservation_status(payload.get('reference')))
                elif self.path=='/api/admin/storage/retry': self.send_json(bot.admin.retry_storage())
                elif self.path=='/api/admin/decision': self.send_json(bot.admin.decide(payload.get('reference'),payload.get('decision')))
                else: self.send_json({'error':'Not found'},404)
            except MCPError: self.send_json({'error':'Storage unavailable; retry later'},503)
            except BookingError as e: self.send_json({'error':str(e)},400)
            except (ValueError,TypeError): self.send_json({'error':'Invalid request'},400)
    return Handler

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8000); parser.add_argument('--data-dir',default=str(ROOT/'data/runtime')); parser.add_argument('--ollama-model',default=os.getenv('OLLAMA_MODEL','')); parser.add_argument('--require-langchain',action='store_true'); args=parser.parse_args()
    bot,db=build(args.data_dir,args.ollama_model,args.require_langchain)
    token=os.getenv("NORTHSTAR_ADMIN_TOKEN") or secrets.token_urlsafe(24)
    print(f"Administrator: http://127.0.0.1:{args.port}/admin | token: {token} | backend: {bot.admin.backend}",flush=True)
    print(f'Northstar Coworking: http://127.0.0.1:{args.port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),make_handler(bot,db,token)).serve_forever()

if __name__=='__main__': main()
