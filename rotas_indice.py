"""Rotas do Indice do TEC: arvore de aulas, viewer (video + HTML/PDF/PNG), contas e robo."""
import subprocess
import sys
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import banco
import tec_contas
import tec_indice
import tec_biblioteca
from config import BASE_DIR, DIR_CONTAS

router = APIRouter()
STATIC_DIR = BASE_DIR / "static"
LOG_ROBO = BASE_DIR / "tec_robo.log"
_robo = {"proc": None}


@router.get("/indice")
def pagina_indice():
    return FileResponse(str(STATIC_DIR / "indice.html"))


@router.get("/api/indice")
def api_indice(conta: Optional[str] = None):
    return {"arvore": tec_indice.arvore(conta), "contagem": tec_indice.contagem(conta)}


@router.get("/api/indice/no/{chave}")
def api_no(chave: str, conta: Optional[str] = None):
    d = tec_indice.detalhes(chave, conta)
    if not d:
        raise HTTPException(404, "Item do indice nao encontrado.")
    return d


class HtmlReq(BaseModel):
    html: str


@router.post("/api/indice/importar")
def api_importar_indice(req: HtmlReq):
    try:
        return tec_indice.importar_indice_html(req.html)
    except ValueError as e:
        raise HTTPException(400, str(e))


class VideoReq(BaseModel):
    url: str


@router.post("/api/indice/no/{chave}/video")
def api_video(chave: str, req: VideoReq):
    try:
        return tec_indice.definir_video(chave, req.url.strip())
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- arquivos
_EXT = {".html", ".htm", ".png", ".jpg", ".jpeg", ".webp", ".pdf"}


@router.get("/arquivos/{conta}/{pasta}/{nome}")
def arquivo(conta: str, pasta: str, nome: str):
    """Serve SOMENTE contas/<conta>/aulas/<pasta>/<arquivo> (nunca credenciais nem sessao)."""
    if any(Path(x).name != x or x in ("", ".", "..") for x in (conta, pasta, nome)):
        raise HTTPException(404)
    base = (DIR_CONTAS / conta / "aulas" / pasta).resolve()
    alvo = (base / nome).resolve()
    if base not in alvo.parents or alvo.suffix.lower() not in _EXT or not alvo.is_file():
        raise HTTPException(404)
    cab = {"X-Content-Type-Options": "nosniff"}
    if alvo.suffix.lower() in (".html", ".htm"):
        cab["Content-Security-Policy"] = "sandbox"          # pagina salva do site nao executa scripts aqui
    return FileResponse(str(alvo), headers=cab)


# ------------------------------------------------------------------ contas
class ContaReq(BaseModel):
    usuario: str
    senha: str


@router.get("/api/tec/contas")
def api_contas():
    return {"contas": tec_contas.listar_contas()}          # nunca devolve a senha


@router.post("/api/tec/contas")
def api_criar_conta(req: ContaReq):
    try:
        return tec_contas.criar_conta(req.usuario, req.senha)
    except ValueError as e:
        raise HTTPException(400, str(e))


class SyncReq(BaseModel):
    conta: str


@router.post("/api/tec/contas/sincronizar")
def api_sincronizar(req: SyncReq):
    if req.conta not in [c["pasta"] for c in tec_contas.listar_contas()]:
        raise HTTPException(404, "Conta nao encontrada.")
    return tec_biblioteca.sincronizar_conta(req.conta)


class RoboReq(BaseModel):
    conta: Optional[str] = None
    visivel: bool = False


@router.post("/api/tec/robo/rodar")
def api_robo(req: RoboReq):
    if _robo["proc"] and _robo["proc"].poll() is None:
        raise HTTPException(409, "O robo ja esta rodando.")
    cmd = [sys.executable, "tec_robo.py"] + (["--visivel"] if req.visivel else []) + \
          (["--conta", req.conta] if req.conta else [])
    _robo["proc"] = subprocess.Popen(cmd, cwd=str(BASE_DIR), stdout=open(LOG_ROBO, "w", encoding="utf-8"),
                                     stderr=subprocess.STDOUT)
    return {"status": "iniciado"}


@router.get("/api/tec/robo/log")
def api_robo_log():
    rodando = bool(_robo["proc"] and _robo["proc"].poll() is None)
    texto = LOG_ROBO.read_text(encoding="utf-8", errors="ignore")[-4000:] if LOG_ROBO.exists() else ""
    return {"rodando": rodando, "log": texto}
