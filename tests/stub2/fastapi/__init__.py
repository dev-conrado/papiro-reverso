import threading
class HTTPException(Exception):
    def __init__(self, status_code, detail=None): self.status_code, self.detail = status_code, detail
class BackgroundTasks:
    def __init__(self): self.tarefas = []
    def add_task(self, f, *a, **k): self.tarefas.append((f, a, k))
class APIRouter:
    def __init__(self): self.routes = []
    def _reg(self, m, p):
        def deco(f): self.routes.append((m, p, f)); return f
        return deco
    def get(self, p): return self._reg("GET", p)
    def post(self, p): return self._reg("POST", p)
class FastAPI(APIRouter):
    def __init__(self, **kw): super().__init__(); self.mounts = []
    def mount(self, path, app, name=None): self.mounts.append(path)
    def include_router(self, r): self.routes.extend(r.routes)
