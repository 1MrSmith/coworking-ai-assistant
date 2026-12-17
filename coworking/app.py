"""Local HTTP application. No external API key or third-party runtime dependency."""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .database import Database, BookingError
from .vector_store import VectorStore
from .generator import GroundedGenerator
from .chatbot import Chatbot

ROOT=Path(__file__).resolve().parents[1]

def build(data_dir,model=''):
    path=Path(data_dir); db=Database(path/'coworking.db'); store=VectorStore(path/'vectors.db')
    store.index(json.loads((ROOT/'data/knowledge.json').read_text(encoding='utf-8')))
    return Chatbot(store,db,GroundedGenerator(model)),db

def make_handler(bot,db):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass # Do not log chat or contact data.
        def send_json(self,obj,status=200):
            body=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path=='/':
                body=(ROOT/'coworking/index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
            elif self.path=='/api/rooms': self.send_json(db.rooms())
            else: self.send_json({'error':'Not found'},404)
        def do_POST(self):
            try:
                if self.headers.get_content_type()!='application/json': raise ValueError()
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192: raise ValueError()
                payload=json.loads(self.rfile.read(size))
                if not isinstance(payload,dict): raise ValueError()
                if self.path=='/api/chat': self.send_json(bot.ask(payload.get('message')))
                elif self.path in ('/api/quote','/api/reserve'):
                    args=[payload.get(key) for key in ('room','day','start','end')]
                    result=db.quote(*args) if self.path=='/api/quote' else db.reserve(*args,payload.get('name'),payload.get('email'))
                    self.send_json(result)
                else: self.send_json({'error':'Not found'},404)
            except BookingError as e: self.send_json({'error':str(e)},400)
            except (ValueError,TypeError): self.send_json({'error':'Invalid request'},400)
    return Handler

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8000); parser.add_argument('--data-dir',default=str(ROOT/'data/runtime')); parser.add_argument('--ollama-model',default=os.getenv('OLLAMA_MODEL','')); args=parser.parse_args()
    bot,db=build(args.data_dir,args.ollama_model)
    print(f'Northstar Coworking: http://127.0.0.1:{args.port}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),make_handler(bot,db)).serve_forever()

if __name__=='__main__': main()
