import sys, os, re, json, inspect, mimetypes, time, threading
sys.path.insert(0,'/tmp/stub2'); sys.path.insert(0,'/tmp/plattest'); os.chdir('/tmp/plattest')
os.environ.update({"FW_SEGS":"/tmp/w/segs_real.json","FW_ESPERA":"0.5","FW_PASSOS":"6","FW_ATRASO":"0.02","FW_DEVICE":"cpu","FW_LOG":"/tmp/fw_log.txt"})
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from fastapi import HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel
from config import BASE_DIR
os.environ.setdefault('OLLAMA_HOST','127.0.0.1:11999')
import rotas_plataforma, rotas_conhecimento, rotas_ia, storage, whisper_modelos
ESTADO={"comp":False}
whisper_modelos._tem_componente=lambda: ESTADO["comp"]
def _inst(): time.sleep(2.0); ESTADO["comp"]=True
whisper_modelos._instalar_componente=_inst
class ProgReq(BaseModel):
    video_id: str = ""; segundos: float = 0; duracao: float = 0
def dados(): return storage.carregar_dados()
def progresso(req: ProgReq): return {"status":"ok","progresso":storage.atualizar_progresso(req.video_id,req.segundos,req.duracao)}
extra=[("GET","/api/playlist/dados",dados),("POST","/api/progresso",progresso)]
rotas=[]
for m,p,f in list(rotas_plataforma.router.routes)+list(rotas_ia.router.routes)+[r for r in rotas_conhecimento.router.routes if r[1] in ("/api/tec/importar","/api/aula/{video_id}/status","/api/aula/{video_id}/preparar")]+extra:
    rx=re.sub(r"\{(\w+):path\}",r"(?P<\1>.+)",p); rx=re.sub(r"\{(\w+)\}",r"(?P<\1>[^/]+)",rx); rotas.append((m,re.compile("^"+rx+"$"),f))
class H(BaseHTTPRequestHandler):
    def _send(self,code,body,ctype,headers=None):
        self.send_response(code); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body)))
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def _run(self,metodo):
        u=urlparse(self.path); path=unquote(u.path); q={k:v[0] for k,v in parse_qs(u.query).items()}
        if metodo=='GET' and path.startswith('/output/'):
            f=(BASE_DIR/path.lstrip('/')).resolve()
            return self._send(200,f.read_bytes(),mimetypes.guess_type(str(f))[0] or 'application/octet-stream') if f.is_file() else self._send(404,b'x','text/plain')
        corpo=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0)) or 0) or b'{}') if metodo=='POST' else {}
        for m,rx,f in rotas:
            mt=rx.match(path)
            if m==metodo and mt:
                kw={}; bg=None
                for nome,par in inspect.signature(f).parameters.items():
                    ann=par.annotation
                    if nome in mt.groupdict(): kw[nome]=mt.group(nome)
                    elif ann is BackgroundTasks: bg=kw[nome]=BackgroundTasks()
                    elif inspect.isclass(ann) and issubclass(ann,BaseModel): kw[nome]=ann(**corpo)
                    elif nome in q: kw[nome]=q[nome]
                    elif par.default is not inspect._empty: kw[nome]=par.default
                try: res=f(**kw)
                except HTTPException as e: return self._send(e.status_code,json.dumps({"detail":e.detail}).encode(),'application/json')
                except Exception as e: return self._send(500,json.dumps({"detail":repr(e)}).encode(),'application/json')
                if bg:
                    for fn,a,k in bg.tarefas: threading.Thread(target=fn,args=a,kwargs=k,daemon=True).start()   # como o FastAPI: roda depois de responder
                if isinstance(res,FileResponse): return self._send(200,open(res.path,'rb').read(),mimetypes.guess_type(res.path)[0] or 'application/octet-stream',res.headers)
                return self._send(200,json.dumps(res,ensure_ascii=False,default=str).encode(),'application/json')
        self._send(404,b'{"detail":"nao encontrado"}','application/json')
    def do_GET(self): self._run('GET')
    def do_POST(self): self._run('POST')
    def log_message(self,*a): pass
ThreadingHTTPServer(('127.0.0.1',8767),H).serve_forever()
