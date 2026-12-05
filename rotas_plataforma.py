"""Rotas da plataforma: pagina, configuracoes, mapa mental (+ imagens), material da aula, modelos do Whisper e IA local."""
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import banco
import ingestor
import apostila_dados
import downloads_aula
import mapa_mental
import mapa_texto
import questoes_aula
from downloader import sanitizar_nome
import plataforma_config
import whisper_modelos
from config import BASE_DIR, DIR_IA_LOCAL, DIR_TEC_INBOX

router = APIRouter()
STATIC_DIR = BASE_DIR / "static"
LIMITE_MATERIAL = 25 * 1024 * 1024
EXT_MATERIAL = {".html", ".htm", ".txt", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def _erro(e: Exception, codigo: int = 400):
    raise HTTPException(codigo, str(e))


def _erro_inesperado(o_que: str, e: Exception):
    """Erro de verdade (nao de uso): mostra o motivo na tela e grava o detalhe tecnico em logs/erros.txt."""
    import time
    import traceback
    try:
        pasta = Path(__file__).resolve().parent / "logs"
        pasta.mkdir(exist_ok=True)
        with open(pasta / "erros.txt", "a", encoding="utf-8") as f:
            f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} | {o_que}\n{traceback.format_exc()}")
    except OSError:
        pass
    raise HTTPException(500, f"Não consegui gerar {o_que}: {type(e).__name__}: {str(e)[:220]}. "
                             "O detalhe técnico ficou em logs/erros.txt (envie esse arquivo para o suporte).")


@router.get("/plataforma")
def pagina():
    return FileResponse(str(STATIC_DIR / "plataforma.html"))


# --------------------------------------------------------------- config
class ConfigReq(BaseModel):
    config: dict = {}


@router.get("/api/plataforma/config")
def get_config():
    return plataforma_config.carregar()


@router.post("/api/plataforma/config")
def set_config(req: ConfigReq):
    return plataforma_config.salvar(req.config)


# ------------------------------------------------------------ mapa mental
@router.get("/api/aula/{video_id}/mapa")
def get_mapa(video_id: str, fonte: str = "auto", titulo: Optional[str] = None):
    try:
        return mapa_mental.montar_mapa(video_id, titulo, fonte)
    except ValueError as e:
        _erro(e)


class ImagemReq(BaseModel):
    nome: str = "imagem"
    dataurl: str = ""


class PassosReq(BaseModel):
    passos: list = []


class DetectarReq(BaseModel):
    titulos: list = []


@router.get("/api/aula/{video_id}/mapa/imagens")
def listar_imagens(video_id: str):
    try:
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa/imagens")
def adicionar_imagem(video_id: str, req: ImagemReq):
    try:
        mapa_mental.salvar_imagem(video_id, req.nome, req.dataurl)
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa/imagens/{img_id}/passos")
def salvar_passos(video_id: str, img_id: str, req: PassosReq):
    try:
        mapa_mental.salvar_passos(video_id, img_id, req.passos)
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa/imagens/{img_id}/ativar")
def ativar_imagem(video_id: str, img_id: str):
    try:
        mapa_mental.ativar_imagem(video_id, None if img_id == "nenhuma" else img_id)
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa/imagens/{img_id}/excluir")
def excluir_imagem(video_id: str, img_id: str):
    try:
        mapa_mental.excluir_imagem(video_id, img_id)
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa/imagens/{img_id}/detectar")
def detectar(video_id: str, img_id: str, req: DetectarReq):
    """Opcional: o Gemini localiza cada passo na imagem (precisa de GEMINI_API_KEY e internet)."""
    try:
        mapa_mental.detectar_regioes_gemini(video_id, img_id, req.titulos)
        return {"imagens": mapa_mental.listar_imagens(video_id)}
    except ValueError as e:
        _erro(e)
    except Exception as e:  # noqa: BLE001
        _erro(Exception(f"Falha na deteccao automatica: {str(e).splitlines()[0][:160]}"))


@router.get("/midia/mapas/{video_id}/{arquivo}")
def midia_mapa(video_id: str, arquivo: str):
    try:
        alvo = mapa_mental.caminho_imagem(video_id, arquivo)
    except ValueError:
        alvo = None
    if not alvo:
        raise HTTPException(404)
    return FileResponse(str(alvo), headers={"X-Content-Type-Options": "nosniff"})


# -------------------------------------------------------- material da aula
class VinculoReq(BaseModel):
    tec_id: int = 0


class ArquivoReq(BaseModel):
    nome: str = "material.html"
    dataurl: str = ""


@router.get("/api/aula/{video_id}/material")
def get_material(video_id: str, titulo: Optional[str] = None):
    aula = banco.aula_por_youtube(video_id)
    if not aula and titulo:
        banco.garantir_aula(video_id, titulo)
        aula = banco.aula_por_youtube(video_id)
    vinc = banco.obter_tec_da_aula(aula["id"]) if aula else None
    tr = banco.obter_transcricao(aula["id"]) if aula else None
    return {
        "vinculado": ({"id": vinc["id"], "titulo": vinc["titulo"], "materia": vinc["materia"], "origem": vinc["origem"],
                       "questoes": len(vinc["questoes"])} if vinc else None),
        "transcricao": ({"origem": tr["origem"], "modelo": tr["modelo"], "segmentos": len(tr["segmentos"])} if tr else None),
        "disponiveis": [{"id": t["id"], "titulo": t["titulo"], "materia": t["materia"], "aula_id": t["aula_id"]}
                        for t in banco.listar_tec()],
    }


@router.post("/api/aula/{video_id}/material")
def vincular_material(video_id: str, req: VinculoReq):
    aula = banco.aula_por_youtube(video_id)
    if not aula or not banco.obter_tec(req.tec_id):
        raise HTTPException(404, "Aula ou material nao encontrado.")
    banco.vincular_tec(req.tec_id, aula["id"], "manual")
    return {"status": "ok"}


@router.post("/api/aula/{video_id}/material/arquivo")
def enviar_material(video_id: str, req: ArquivoReq):
    """Recebe HTML, PDF (com texto) ou imagem (precisa de OCR), importa e liga a esta aula."""
    aula = banco.aula_por_youtube(video_id)
    if not aula:
        raise HTTPException(404, "Aula nao encontrada. Carregue a playlist primeiro.")
    ext = Path(req.nome).suffix.lower()
    if ext not in EXT_MATERIAL:
        raise HTTPException(400, "Use HTML, PDF (com texto), TXT ou imagem.")
    try:
        _, dados = mapa_mental.decodificar_dataurl(req.dataurl)
        if len(dados) > LIMITE_MATERIAL:
            raise ValueError("O arquivo passa de 25 MB.")
        pasta = DIR_TEC_INBOX / "_uploads"
        pasta.mkdir(parents=True, exist_ok=True)
        seguro = re.sub(r"[^\w .()-]", "", Path(req.nome).stem)[:60] or "material"
        destino = pasta / f"{uuid.uuid4().hex[:6]}_{seguro}{ext}"
        destino.write_bytes(dados)
        r = ingestor.importar_arquivo(destino, conta="plataforma")
        banco.vincular_tec(r["tec_id"], aula["id"], "manual")
        return {"tec_id": r["tec_id"], "titulo": r.get("titulo"), "caracteres": r.get("caracteres")}
    except (ValueError, RuntimeError) as e:
        _erro(e)
    except ImportError as e:
        _erro(Exception(f"Falta um componente para ler este tipo de arquivo: {e}"))


# ----------------------------------------------------------------- whisper
class ModeloReq(BaseModel):
    modelo: str = ""


@router.get("/api/whisper/modelos")
def whisper_estado():
    return whisper_modelos.estado()


@router.post("/api/whisper/instalar")
def whisper_instalar(req: ModeloReq):
    try:
        return whisper_modelos.instalar(req.modelo)
    except ValueError as e:
        _erro(e)


@router.post("/api/whisper/remover")
def whisper_remover(req: ModeloReq):
    try:
        return whisper_modelos.remover(req.modelo)
    except ValueError as e:
        _erro(e)


@router.post("/api/whisper/ativar")
def whisper_ativar(req: ModeloReq):
    try:
        return whisper_modelos.ativar(req.modelo)
    except ValueError as e:
        _erro(e)


# ---------------------------------------------------------------- ia local
@router.get("/api/ia-local")
def ia_local():
    leia = DIR_IA_LOCAL / "LEIA-ME.txt"
    return {"pasta": str(DIR_IA_LOCAL), "disponivel": False,
            "texto": leia.read_text(encoding="utf-8") if leia.exists() else "",
            "arquivos": sorted(p.name for p in DIR_IA_LOCAL.iterdir())}


# ----------------------------------------------- mapa mental em arquivo de texto
class TextoReq(BaseModel):
    texto: str = ""
    titulo: Optional[str] = None


class AbrirTextoReq(BaseModel):
    alvo: str = "arquivo"                  # "arquivo" (Bloco de Notas) ou "pasta" (Explorer)
    titulo: Optional[str] = None


def _titulo_aula(video_id: str, titulo: Optional[str]) -> str:
    if titulo:
        return titulo
    return mapa_mental._titulo_duracao(video_id, banco.aula_por_youtube(video_id))[0]


def _estado_texto(video_id: str, titulo: str) -> dict:
    arq = mapa_texto.arquivo_do_video(video_id)
    if arq is None or not arq.exists():
        return {"existe": False, "texto": "", "modelo": mapa_texto.modelo_inicial(titulo), "avisos": [], "nos": 0,
                "pasta": None, "arquivo": None, "versao": "0"}
    r = mapa_texto.carregar(video_id, titulo)
    return {"existe": True, "texto": r["texto"], "avisos": r["avisos"], "nos": r["nos"], "arquivo": r["arquivo"],
            "pasta": str(arq.parent), "versao": r["versao"], "tem_tempo": r["tem_tempo"]}


def _garantir_arquivo(video_id: str, titulo: str):
    arq = mapa_texto.arquivo_do_video(video_id, titulo, criar_pasta=True)
    if not arq.exists():
        arq.write_text(mapa_texto.modelo_inicial(titulo), encoding="utf-8-sig")
    return arq


@router.get("/api/aula/{video_id}/mapa-texto")
def get_mapa_texto(video_id: str, titulo: Optional[str] = None):
    try:
        return _estado_texto(video_id, _titulo_aula(video_id, titulo))
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa-texto")
def salvar_mapa_texto(video_id: str, req: TextoReq):
    try:
        t = _titulo_aula(video_id, req.titulo)
        arq = mapa_texto.arquivo_do_video(video_id, t, criar_pasta=True)
        if len(req.texto) > 300_000:
            raise ValueError("O texto esta grande demais (limite de 300 mil caracteres).")
        arq.write_text(req.texto, encoding="utf-8-sig")                # com BOM: o Bloco de Notas antigo tambem le certo
        return _estado_texto(video_id, t)
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa-texto/validar")
def validar_mapa_texto(video_id: str, req: TextoReq):
    """Confere o texto sem salvar: devolve avisos com numero de linha e quantos itens ele cria."""
    try:
        mapa_texto.pasta_do_video(video_id)                            # so valida o identificador
        r = mapa_texto.interpretar(req.texto, _titulo_aula(video_id, req.titulo))
        return {"avisos": r["avisos"], "nos": r["nos"], "tem_tempo": r["tem_tempo"]}
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa-texto/criar")
def criar_mapa_texto(video_id: str, req: TextoReq):
    try:
        t = _titulo_aula(video_id, req.titulo)
        _garantir_arquivo(video_id, t)
        return _estado_texto(video_id, t)
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/mapa-texto/abrir")
def abrir_mapa_texto(video_id: str, req: AbrirTextoReq):
    """Cria a pasta/arquivo (com o modelo) se ainda nao existirem e abre no Bloco de Notas ou no Explorer (Windows)."""
    try:
        arq = _garantir_arquivo(video_id, _titulo_aula(video_id, req.titulo))
    except ValueError as e:
        _erro(e)
    aberto = False
    if sys.platform.startswith("win"):
        try:
            if req.alvo == "pasta":
                os.startfile(str(arq.parent))                          # noqa: S606
            else:
                subprocess.Popen(["notepad.exe", str(arq)])
            aberto = True
        except OSError:
            aberto = False
    return {"pasta": str(arq.parent), "arquivo": str(arq), "aberto": aberto}


@router.get("/api/aula/{video_id}/mapa/versao")
def versao_mapa(video_id: str):
    """Barato de consultar: a plataforma pergunta a cada ~2 s se o mapa.txt foi salvo de novo."""
    try:
        return {"versao": mapa_texto.versao(video_id)}
    except ValueError as e:
        _erro(e)


# ------------------------------------------------- baixar video/audio, apostila, anki
class DownloadReq(BaseModel):
    tipo: str = "video"                    # "video" ou "audio"
    opcao: str = "720p"                    # video: 1080p | 720p | 480p      audio: 192k | 64k
    titulo: Optional[str] = None


class NomeArquivoReq(BaseModel):
    nome: str = ""
    titulo: Optional[str] = None


class ApostilaReq(BaseModel):
    titulo: Optional[str] = None
    banca: str = "CEBRASPE (Certo/Errado)"


@router.get("/api/aula/{video_id}/arquivos")
def listar_arquivos(video_id: str, titulo: Optional[str] = None):
    t = _titulo_aula(video_id, titulo)
    return {"arquivos": downloads_aula.arquivos(t), "mb_por_min": downloads_aula.MB_POR_MIN, "estado": downloads_aula.estado(video_id)}


@router.post("/api/aula/{video_id}/download")
def baixar(video_id: str, req: DownloadReq):
    try:
        mapa_texto.pasta_do_video(video_id)                              # so valida o identificador
        return downloads_aula.iniciar(video_id, _titulo_aula(video_id, req.titulo), req.tipo, req.opcao)
    except ValueError as e:
        _erro(e)


@router.get("/api/aula/{video_id}/download/status")
def status_download(video_id: str):
    return downloads_aula.estado(video_id)


@router.post("/api/aula/{video_id}/arquivos/excluir")
def excluir_arquivo(video_id: str, req: NomeArquivoReq):
    try:
        return downloads_aula.excluir(_titulo_aula(video_id, req.titulo), req.nome)
    except ValueError as e:
        _erro(e, 404)


def _dados_do_estudo(video_id: str, req: ApostilaReq):
    titulo = _titulo_aula(video_id, req.titulo)
    dados = apostila_dados.montar(video_id, req.banca, titulo)
    if not dados["conceitos"] and not dados["questoes"]:
        raise ValueError("Ainda não há conteúdo para esta aula: adicione o texto da aula (HTML/PDF), escreva o mapa em texto "
                         "ou transcreva a aula, e tente de novo.")
    return titulo, dados


@router.post("/api/aula/{video_id}/apostila")
def gerar_apostila(video_id: str, req: ApostilaReq):
    """Apostila em PDF a partir do mapa e das questoes reais da aula (nao precisa de IA)."""
    try:
        from pdf_builder import gerar_pdf_aula
    except ImportError:
        _erro(Exception("Falta o componente fpdf2. Dê dois cliques em Iniciar.bat para instalar."))
    try:
        titulo, dados = _dados_do_estudo(video_id, req)
        caminho = Path(gerar_pdf_aula(dados, f"Apostila_{sanitizar_nome(titulo)}.pdf"))
        return {"nome": caminho.name, "url": f"/output/apostilas_pdf/{quote(caminho.name)}",
                "conceitos": len(dados["conceitos"]), "questoes": len(dados["questoes"])}
    except ValueError as e:
        _erro(e)
    except Exception as e:  # noqa: BLE001
        _erro_inesperado("a apostila em PDF", e)


@router.post("/api/aula/{video_id}/anki")
def gerar_anki(video_id: str, req: ApostilaReq):
    """Flashcards do Anki (.apkg) com os conceitos do mapa e as questoes da aula."""
    try:
        from anki_exporter import exportar_para_anki
    except ImportError:
        _erro(Exception("Falta o componente genanki. Dê dois cliques em Iniciar.bat para instalar."))
    try:
        titulo, dados = _dados_do_estudo(video_id, req)
        r = exportar_para_anki(dados, f"Flashcards_{sanitizar_nome(titulo)}")
        apkg = Path(r["apkg"]).name
        return {"nome": apkg, "url": f"/output/anki/{quote(apkg)}", "total_cards": r["total_cards"]}
    except ValueError as e:
        _erro(e)
    except Exception as e:  # noqa: BLE001
        _erro_inesperado("os flashcards do Anki", e)


# ---------------------------------------------------------------- questoes (pop-ups)
class RespostaReq(BaseModel):
    qid: str = ""
    letra: str = ""
    certo: bool = False


@router.get("/api/aula/{video_id}/questoes")
def get_questoes(video_id: str, banca: str = "", titulo: Optional[str] = None):
    try:
        return questoes_aula.listar(video_id, banca, _titulo_aula(video_id, titulo) if titulo else None)
    except ValueError as e:
        _erro(e)


@router.post("/api/aula/{video_id}/questoes/resposta")
def responder_questao(video_id: str, req: RespostaReq):
    try:
        return questoes_aula.registrar(video_id, req.qid, req.letra, req.certo)
    except ValueError as e:
        _erro(e)
