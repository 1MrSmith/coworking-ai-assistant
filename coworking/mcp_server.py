"""Minimal MCP 2025-11-25 tools server using newline-delimited JSON-RPC/stdio.

Local child process only; no listening socket. The trusted launcher chooses the
DB path. Only an approved reference can trigger the fixed-path export.
"""
import argparse
import json
import sys
from .reservation_export import export_approved, ExportError

VERSION = '2025-11-25'
TOOL = {'name':'write_confirmed_reservations', 'description':'Persist approved reservations to the private text file; optionally validate a specific approved reference.',
        'inputSchema':{'type':'object','properties':{'reference':{'type':'string','pattern':'^NS-[0-9a-f]{32}$'}},'additionalProperties':False}}


class MCPServer:
    def __init__(self, db_path):
        self.db_path = db_path
        self.initialized = False
        self.ready = False

    def handle(self, msg):
        ident = msg.get('id') if isinstance(msg, dict) else None
        def reply(result): return {'jsonrpc':'2.0','id':ident,'result':result}
        def error(code, message): return {'jsonrpc':'2.0','id':ident,'error':{'code':code,'message':message}}
        if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0' or not isinstance(msg.get('method'),str):
            return error(-32600,'Invalid request')
        method = msg['method']; params = msg.get('params',{})
        if 'id' not in msg:
            if method == 'notifications/initialized' and self.initialized: self.ready = True
            return None
        if not isinstance(params,dict): return error(-32602,'Invalid params')
        if method == 'initialize':
            self.initialized = True
            return reply({'protocolVersion':VERSION,'capabilities':{'tools':{}},'serverInfo':{'name':'northstar-reservation-storage','version':'1.0.0'}})
        if method == 'ping': return reply({})
        if not self.ready: return error(-32000,'Initialize first')
        if method == 'tools/list': return reply({'tools':[TOOL]})
        if method == 'tools/call':
            if params.get('name') != TOOL['name']: return error(-32602,'Unknown tool')
            args = params.get('arguments',{})
            if not isinstance(args,dict) or set(args)-{'reference'} or ('reference' in args and not isinstance(args['reference'],str)):
                return error(-32602,'Invalid tool arguments')
            try:
                result = export_approved(self.db_path, **args)
                return reply({'content':[{'type':'text','text':json.dumps(result)}],'isError':False})
            except ExportError as exc:
                return reply({'content':[{'type':'text','text':str(exc)}],'isError':True})
            except Exception:
                return reply({'content':[{'type':'text','text':'Storage unavailable; retry later.'}],'isError':True})
        return error(-32601,'Method not found')


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--db',required=True); args=parser.parse_args()
    server=MCPServer(args.db)
    for line in sys.stdin.buffer:
        try:
            if len(line)>16384: raise ValueError()
            result=server.handle(json.loads(line))
        except (ValueError,UnicodeError):
            result={'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Invalid JSON'}}
        if result is not None: print(json.dumps(result),flush=True)


if __name__=='__main__': main()
