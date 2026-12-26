import sys,os,threading,subprocess,http.server,tempfile
import numpy as np, av
page,out,chrome=sys.argv[1:4]; done=threading.Event(); st={}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        n={'/':page,'/model.glb':os.path.join(os.path.dirname(page),'lion-cub.glb')}.get(self.path)
        if not n: self.send_response(404); self.end_headers(); return
        b=open(n,'rb').read(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8' if self.path=='/' else 'model/gltf-binary'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        b=self.rfile.read(int(self.headers['Content-Length'])); p=self.path
        if p=='/frame':
            s=int((len(b)/4)**.5); a=np.frombuffer(b,np.uint8).reshape(s,s,4)[::-1,:,:3]
            if 'c' not in st:
                c=st['c']=av.open(out,'w',options={'movflags':'+faststart'}); v=st['v']=c.add_stream('libx264',rate=30); v.width=v.height=s; v.pix_fmt='yuv420p'; v.options={'crf':'15','preset':'slow'}
            for q in st['v'].encode(av.VideoFrame.from_ndarray(np.ascontiguousarray(a),format='rgb24')): st['c'].mux(q)
        elif p=='/file': open(out,'wb').write(b); print('file',len(b))
        elif p=='/log': print(b.decode())
        self.send_response(200); self.send_header('Content-Length','0'); self.end_headers()
        if p=='/done': done.set()
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
pr=subprocess.Popen([chrome,'--headless=new','--user-data-dir='+os.path.join(os.path.dirname(page),'prof_run'),'--use-angle=d3d11','--window-size=900,900','http://127.0.0.1:%d/'%s.server_port],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
ok=done.wait(400); pr.terminate()
if 'c' in st:
    for q in st['v'].encode(): st['c'].mux(q)
    st['c'].close(); print('video',os.path.getsize(out))
print('done' if ok else 'TIMEOUT')