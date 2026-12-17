"""Reproducible local HTTP/component load exercise, synthetic data only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import statistics
import tempfile
import threading
import time
import urllib.request
import secrets
from coworking.app import build, make_handler


def measure(label, jobs, worker, concurrency):
    def timed(job):
        start = time.perf_counter()
        try:
            worker(job)
            error = None
        except Exception as exc:
            error = type(exc).__name__
        return (time.perf_counter()-start)*1000, error
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        outcomes = list(pool.map(timed, jobs))
    elapsed = time.perf_counter()-start
    times = sorted(x[0] for x in outcomes)
    errors = [x[1] for x in outcomes if x[1]]
    import math
    return {'component':label,'operations':len(times),'concurrency':concurrency,
            'successes':len(times)-len(errors),'errors':errors,
            'mean_ms':round(statistics.mean(times),2),'p95_ms':round(times[math.ceil(.95*len(times))-1],2),
            'throughput_per_s':round(len(times)/elapsed,2)}


def run(concurrency=4, require_langgraph=False):
    with tempfile.TemporaryDirectory() as path:
        bot, db = build(path, require_langchain=require_langgraph,require_langgraph=require_langgraph)
        token=secrets.token_urlsafe(24)
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(bot,db,token))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def post(path, data, admin=False):
            headers={'Content-Type':'application/json'}
            if admin: headers['Authorization']='Bearer '+token
            with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(data).encode(),headers=headers),timeout=30) as resp:
                return json.load(resp)
        def require(condition):
            if not condition: raise RuntimeError('Unexpected workflow response')
        def reservation(i):
            day=date.today()+timedelta(days=7+7*i)
            if day.weekday()==6:day+=timedelta(days=1)
            return dict(room='horizon',day=day.isoformat(),start='10:00',end='11:00',name='Synthetic Guest',email='demo@example.com',car_number='DEMO 123')
        try:
            questions=['Is parking free?','What are your prices?','What are your opening hours?','How do I book?']
            def chat(i):
                for q in questions: require(bool(post('/api/chat',{'message':q})['answer']))
            rows=[measure('Chat: four-turn dialogue script',range(20),chat,concurrency)]
            refs=[post('/api/reserve',reservation(i))['reference'] for i in range(24)]
            def decision(i):
                approve=i%2==0
                r=post('/api/admin/decision',{'reference':refs[i],'decision':'approve' if approve else 'refuse'},True)
                require(r['status']==('approved' if approve else 'refused'))
                if approve: require(r['export_status']=='stored')
            rows.append(measure('Administrator decision HTTP (includes MCP for approvals)',range(24),decision,concurrency))
            def mcp(i): require(bot.admin.storage.export(refs[2*i])['stored']==12)
            rows.append(measure('MCP subprocess export (12 approved rows)',range(12),mcp,concurrency))
            def pipeline(i):
                r=post('/api/reserve',reservation(i+24));require(r['status']=='pending')
                ref=r['reference']; r=post('/api/admin/decision',{'reference':ref,'decision':'approve'},True)
                require(r['export_status']=='stored'); require(post('/api/status',{'reference':ref})['status']=='approved')
            rows.append(measure('End-to-end HTTP submit / approve / status',range(12),pipeline,concurrency))
            lines=(Path(path)/'private/confirmed_reservations.txt').read_text().splitlines()
            with db.connect() as conn:
                bookings=conn.execute('SELECT COUNT(*) FROM reservations').fetchone()[0]
                refused=conn.execute("SELECT COUNT(*) FROM approval_requests WHERE status='refused'").fetchone()[0]
            return {'graph_backend':bot.orchestration.backend,'agent_backend':bot.admin.backend,
                    'rows':rows,'integrity':{'stored_lines':len(lines),'bookings':bookings,'refused':refused,
                    'expected_bookings':24,'expected_refused':12,'passed':len(lines)==bookings==24 and refused==12}}
        finally:
            server.shutdown();server.server_close();thread.join()


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='evaluation/load-results.json');p.add_argument('--concurrency',type=int,default=4);p.add_argument('--require-langgraph',action='store_true');args=p.parse_args()
    if not 1<=args.concurrency<=8:p.error('concurrency must be 1–8')
    result=run(args.concurrency,args.require_langgraph);print(json.dumps(result,indent=2));Path(args.output).write_text(json.dumps(result,indent=2)+'\n')
    if not result['integrity']['passed'] or any(r['errors'] for r in result['rows']):raise SystemExit(1)

if __name__=='__main__':main()
