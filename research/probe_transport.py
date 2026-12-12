"""Exercise official Harness against a local fake SSE endpoint. No external model or credentials."""
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .common import ROOT, read, write


def main():
    requests = []
    answer = json.dumps({'hypothesis':'Local mock transport test', 'expected_effect':'No task experiment',
                         'source':'def solve(data):\n    return {"colorings": []}\n'})

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append({'path':self.path, 'model':body.get('model'),
                             'tool_names':[t.get('name', t.get('function',{}).get('name')) for t in body.get('tools',[])],
                             'stream':body.get('stream')})
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.send_header('Connection','close');self.end_headers()
            if self.path.endswith('/messages'):
                events=[
                    ('message_start', {'type':'message_start','message':{'id':'local-mock','type':'message',
                        'role':'assistant','model':'deepseek-flash','content':[],'stop_reason':None,
                        'stop_sequence':None,'usage':{'input_tokens':10,'output_tokens':0}}}),
                    ('content_block_start', {'type':'content_block_start','index':0,'content_block':{'type':'text','text':''}}),
                    ('content_block_delta', {'type':'content_block_delta','index':0,'delta':{'type':'text_delta','text':answer}}),
                    ('content_block_stop', {'type':'content_block_stop','index':0}),
                    ('message_delta', {'type':'message_delta','delta':{'stop_reason':'end_turn','stop_sequence':None},
                                       'usage':{'output_tokens':10}}),
                    ('message_stop', {'type':'message_stop'})]
                for event,item in events:
                    self.wfile.write(('event: '+event+'\ndata: '+json.dumps(item)+'\n\n').encode())
                self.wfile.flush();return
            for delta,finish in [({'role':'assistant','content':''},None),({'content':answer},None),({},'stop')]:
                item={'id':'local-mock','object':'chat.completion.chunk','created':0,'model':'deepseek-flash',
                      'choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                if finish:item['usage']={'prompt_tokens':10,'completion_tokens':10,'total_tokens':20}
                self.wfile.write(('data: '+json.dumps(item)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n');self.wfile.flush()

    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder=ROOT/'.runtime'/('transport-'+stamp);folder.mkdir(parents=True)
    (folder/'prompt.txt').write_text('Return the requested JSON only; use no tools.',encoding='utf-8')
    env=os.environ.copy()
    env['DEEPSEEK_API_KEY']='local-mock-not-a-real-key'
    env['DEEPSEEK_BASE_URL']=f'http://127.0.0.1:{server.server_port}'
    try:
        proc=subprocess.run([sys.executable,'-m','research.harness_worker','--call-dir',str(folder),
                             '--protocol',str(ROOT/'research/protocol.smoke.json')],cwd=ROOT,env=env,
                            capture_output=True,text=True,encoding='utf-8',timeout=90)
        (folder/'stderr.txt').write_text(proc.stderr,encoding='utf-8')
        write(folder/'captured_request_metadata.json',requests)
        if proc.returncode:
            print(proc.stderr);raise SystemExit(proc.returncode)
        if len(requests)!=1 or requests[0]['tool_names']:
            raise AssertionError('Expected exactly one model request with no advertised tools: '+repr(requests))
        assert json.loads((folder/'response.txt').read_text())['hypothesis']=='Local mock transport test'
        print('PASS: official Harness completed one local mock SSE request, advertised zero tools, and returned JSON.')
        print('Evidence:',folder)
    finally:
        server.shutdown();server.server_close()


if __name__=='__main__':main()
