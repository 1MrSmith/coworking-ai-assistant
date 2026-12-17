"""Trusted local MCP client; bounded request time, no shell or external API."""
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path


class MCPError(RuntimeError): pass


class ReservationMCPClient:
    def __init__(self, db_path, timeout=8):
        self.db_path=Path(db_path).resolve(); self.timeout=timeout

    def export(self, reference=None):
        try:
            with subprocess.Popen([sys.executable,'-m','coworking.mcp_server','--db',str(self.db_path)],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                  text=True,encoding='utf-8',cwd=Path(__file__).resolve().parents[1]) as proc:
                responses=queue.Queue()
                def read():
                    for line in proc.stdout: responses.put(line)
                    responses.put(None)
                worker=threading.Thread(target=read,daemon=True); worker.start()
                def send(method,params=None,ident=None):
                    msg={'jsonrpc':'2.0','method':method,'params':params or {}}
                    if ident is not None: msg['id']=ident
                    proc.stdin.write(json.dumps(msg)+'\n'); proc.stdin.flush()
                    if ident is None: return None
                    line=responses.get(timeout=self.timeout)
                    if line is None: raise MCPError('Storage server exited.')
                    r=json.loads(line)
                    if r.get('id')!=ident or 'error' in r: raise MCPError('MCP request rejected.')
                    return r['result']
                try:
                    init=send('initialize',{'protocolVersion':'2025-11-25','capabilities':{},'clientInfo':{'name':'northstar','version':'1.0'}},1)
                    if init['protocolVersion']!='2025-11-25': raise MCPError('Unexpected protocol version.')
                    send('notifications/initialized')
                    listing=send('tools/list',{},2)
                    name='write_confirmed_reservations'
                    if name not in [t['name'] for t in listing['tools']]: raise MCPError('Export tool unavailable.')
                    result=send('tools/call',{'name':name,'arguments':{} if reference is None else {'reference':reference}},3)
                    if result.get('isError'): raise MCPError('Storage write rejected.')
                    return json.loads(result['content'][0]['text'])
                finally:
                    proc.kill() if proc.poll() is None else None
                    worker.join(timeout=1)
        except (OSError,ValueError,KeyError,IndexError,queue.Empty) as exc:
            raise MCPError('Storage unavailable; retry later.') from exc
