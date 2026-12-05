"""Rotas da IA do computador: detectar, escolher modelo, testar, baixar modelo (Ollama) e o Professor IA de cada aula."""
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import ia_estudo
import ia_provedores
import plataforma_config

router = APIRouter()


def _erro(e: Exception, codigo: int = 400):
    raise HTTPException(codigo, str(e))


class IAConfigReq(BaseModel):
    provedor: Optional[str] = None
    modelo: Optional[str] = None


class ModeloReq(BaseModel):
    modelo: str = ""


class GerarReq(BaseModel):
    banca: str = "CEBRASPE (Certo/Errado)"
    questoes: int = 6


@router.get("/api/ia/status")
def ia_status():
    return ia_provedores.detectar()


@router.post("/api/ia/config")
def ia_config(req: IAConfigReq):
    try:
        plataforma_config.salvar({"ia": {"provedor": req.provedor or "auto", "modelo": req.modelo or None}})
    except (ValueError, KeyError) as e:
        _erro(e)
    return ia_provedores.detectar()


@router.post("/api/ia/testar")
def ia_testar():
    try:
        return ia_provedores.testar()
    except ia_provedores.SemIA as e:
        _erro(e)
    except Exception as e:  # noqa: BLE001
        _erro(e, 502)


@router.post("/api/ia/ligar-ollama")
def ia_ligar_ollama():
    try:
        return ia_provedores.ligar_ollama()
    except RuntimeError as e:
        _erro(e)


@router.post("/api/ia/baixar-modelo")
def ia_baixar(req: ModeloReq):
    try:
        return ia_provedores.baixar_modelo(req.modelo)
    except (ValueError, RuntimeError) as e:
        _erro(e)


@router.get("/api/ia/baixar-modelo/status")
def ia_baixar_status():
    return ia_provedores.estado_pull()


@router.post("/api/aula/{video_id}/ia/gerar")
def ia_gerar(video_id: str, req: GerarReq):
    try:
        return ia_estudo.iniciar(video_id, req.banca, req.questoes)
    except (ValueError, ia_provedores.SemIA) as e:
        _erro(e)


@router.get("/api/aula/{video_id}/ia/status")
def ia_gerar_status(video_id: str):
    est = ia_estudo.carregar(video_id)
    return {"job": ia_estudo.estado(video_id),
            "pronto": None if not est else {"questoes": len(est["questoes"]), "conceitos": len(est["conceitos"]), "modelo": est["modelo"],
                                            "banca": est["banca"], "gerado_em": est["gerado_em"], "falhas": est.get("falhas", 0)},
            "ia": ia_provedores.ativo()}


@router.post("/api/aula/{video_id}/ia/limpar")
def ia_limpar(video_id: str):
    return {"apagado": ia_estudo.excluir(video_id)}
