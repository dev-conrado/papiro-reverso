"""
Rotas da Etapa 1: transcricao precisa + aula do TEC + analise em blocos com cache.
Incluidas no server.py com app.include_router(router).
"""
import threading
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel
from yt_dlp import YoutubeDL

import banco
import ingestor
from config import DIR_AUDIO, BANCA_PADRAO
from downloader import sanitizar_nome
from transcriber import transcrever_com_segmentos, salvar_transcricao
from pipeline_analise import analisar_aula
from ai_processor import IAIndisponivel

router = APIRouter()
JOBS: dict = {}
_TRAVA = threading.Lock()


# ------------------------------------------------------------------ util
def achar_audio(titulo: str):
    achados = sorted(DIR_AUDIO.glob(f"*{sanitizar_nome(titulo)[:25]}*.mp3"))
    return achados[0] if achados else None


def _baixar_audio(video_id: str, titulo: str):
    opts = {"format": "bestaudio/best", "outtmpl": str(DIR_AUDIO / f"{sanitizar_nome(titulo)}.%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "128"}],
            "quiet": True, "no_warnings": True}
    try:
        with YoutubeDL(opts) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "ffmpeg" in msg.lower() or "ffprobe" in msg.lower():
            raise RuntimeError("Falta o ffmpeg, que extrai o áudio do vídeo. Instale com:  winget install ffmpeg   "
                               "(feche e abra o programa depois) e tente de novo.")
        raise RuntimeError("Não consegui baixar o áudio do YouTube: " + (msg.splitlines() or [msg])[-1][:160])
    return achar_audio(titulo)


def _job(video_id, etapa=None, msg=None, erro=None, fim=False):
    j = JOBS.setdefault(video_id, {"etapa": "", "log": [], "erro": None, "concluido": False})
    if etapa:
        j["etapa"] = etapa
    if msg:
        j["log"].append(msg)
        j["log"] = j["log"][-60:]
    if erro:
        j["erro"] = erro
    if fim:
        j["concluido"] = True


def _mm(b) -> str:
    return f"{b / 1e9:.2f} GB".replace(".", ",") if b >= 1e9 else f"{b / 1e6:.0f} MB"


def _hms(s) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def transcrever_aula(aula_id: int, video_id: str, titulo: str, log=print, modelo: str = None, progresso=None):
    """Baixa o modelo do Whisper sozinho (se faltar), baixa o audio, transcreve e salva. 'progresso(texto)' mostra o andamento."""
    import whisper_modelos
    from config import WHISPER_MOTOR
    progresso = progresso or (lambda m: None)
    escolhido = modelo or whisper_modelos.modelo_para_usar()
    if WHISPER_MOTOR != "openai" and not whisper_modelos.instalado(escolhido):
        nome = next((m["nome"] for m in whisper_modelos.CATALOGO if m["id"] == escolhido), escolhido)
        log(f'Baixando automaticamente o modelo do Whisper "{nome}"...')

        def andamento(est):
            if est["fase"] == "componente":
                progresso("Instalando o componente de transcrição (só na primeira vez)…")
            elif est["fase"] == "baixando":
                vel = f" · {est['velocidade'] / 1e6:.1f} MB/s" if est["velocidade"] else ""
                progresso(f'Baixando o modelo Whisper "{nome}": {est["progresso"] or 0}% ({_mm(est["bytes"])} de {_mm(est["total"])}{vel})')
            else:
                progresso("Preparando o download do modelo…")
        whisper_modelos.garantir(escolhido, andamento)
        log(f'Modelo "{nome}" pronto.')
    modelo = escolhido
    tec = banco.obter_tec_da_aula(aula_id)
    audio = achar_audio(titulo)
    if not audio:
        progresso("Baixando o áudio da aula do YouTube…")
        log("Audio nao encontrado: baixando do YouTube...")
        audio = _baixar_audio(video_id, titulo)
    if not audio:
        raise RuntimeError("Não foi possível obter o áudio da aula.")
    progresso("Carregando o modelo de transcrição…")

    def andamento_transcricao(feito, total):
        progresso(f"Transcrevendo: {int(feito / total * 100)}% ({_hms(feito)} de {_hms(total)})")
    r = transcrever_com_segmentos(
        str(audio), titulo, glossario=(tec or {}).get("glossario"),
        texto_tec=(tec or {}).get("texto", ""), materia=(tec or {}).get("materia", ""), modelo_whisper=modelo,
        progresso=andamento_transcricao)
    banco.salvar_transcricao(aula_id, r["segmentos"], r["origem"], r["modelo"], r["correcoes"])
    salvar_transcricao(titulo, " ".join(s["texto"] for s in r["segmentos"]))
    log(f"Transcricao pronta: {len(r['segmentos'])} segmentos, {len(r['correcoes'])} correcao(oes) com o TEC.")


def preparar_aula(video_id: str, titulo: str, banca: str, retranscrever: bool = False, reanalisar: bool = False,
                  modelo: str = None):
    """Roda em segundo plano: transcreve (se preciso) e analisa a aula inteira."""
    try:
        with _TRAVA:                                    # um job pesado por vez (Whisper/Ollama)
            aula = banco.aula_por_youtube(video_id)
            aula_id = aula["id"] if aula else banco.garantir_aula(video_id, titulo)
            if retranscrever or not banco.obter_transcricao(aula_id):
                _job(video_id, "transcrevendo")
                transcrever_aula(aula_id, video_id, titulo, log=lambda m: _job(video_id, msg=m), modelo=modelo,
                                 progresso=lambda m: _job(video_id, etapa=m))
            _job(video_id, "Montando o mapa mental a partir da transcrição…")
            try:
                final = analisar_aula(aula_id, banca, forcar=reanalisar, log=lambda m: _job(video_id, msg=m))
                try:
                    import mapa_mental
                    mapa_mental.salvar_mapa_ia(video_id, final)    # o mapa da plataforma passa a usar a analise da IA
                except Exception as e:  # noqa: BLE001
                    _job(video_id, msg=f"(mapa nao salvo: {e})")
            except IAIndisponivel:
                # sem IA a aula NAO falha: a transcricao ja esta salva e o mapa e montado sozinho a partir dela
                _job(video_id, msg="Sem IA (Ollama/Gemini): o mapa foi montado automaticamente a partir da transcricao.")
            _job(video_id, "pronto", fim=True)
    except Exception as e:  # noqa: BLE001
        _job(video_id, erro=str(e), fim=True)


# ------------------------------------------------------------------ rotas
class PrepararReq(BaseModel):
    titulo: Optional[str] = None
    banca: str = BANCA_PADRAO
    retranscrever: bool = False
    reanalisar: bool = False
    modelo: Optional[str] = None          # modelo do Whisper so para esta aula (senao usa o padrao)


@router.post("/api/aula/{video_id}/preparar")
def preparar(video_id: str, req: PrepararReq, bg: BackgroundTasks):
    aula = banco.aula_por_youtube(video_id)
    titulo = req.titulo or (aula["titulo"] if aula else None)
    if not titulo:
        raise HTTPException(400, "Informe o titulo ou carregue a playlist antes.")
    JOBS[video_id] = {"etapa": "na fila", "log": [], "erro": None, "concluido": False}
    bg.add_task(preparar_aula, video_id, titulo, req.banca, req.retranscrever, req.reanalisar, req.modelo)
    return {"status": "iniciado"}


@router.get("/api/aula/{video_id}/status")
def status(video_id: str):
    aula = banco.aula_por_youtube(video_id)
    tr = banco.obter_transcricao(aula["id"]) if aula else None
    tec = banco.obter_tec_da_aula(aula["id"]) if aula else None
    return {
        "cadastrada": bool(aula),
        "transcrita": bool(tr),
        "transcricao": ({"origem": tr["origem"], "modelo": tr["modelo"], "segmentos": len(tr["segmentos"]),
                         "correcoes": len(tr["correcoes"])} if tr else None),
        "tec": ({"id": tec["id"], "titulo": tec["titulo"], "conta": tec["conta"],
                 "questoes_reais": len(tec["questoes"])} if tec else None),
        "job": JOBS.get(video_id),
    }


class TecImportReq(BaseModel):
    conteudo_html: str
    nome_aula: Optional[str] = None
    conta: Optional[str] = None
    video_id: Optional[str] = None


@router.post("/api/tec/importar")
def tec_importar(req: TecImportReq):
    try:
        r = ingestor.importar_html(req.conteudo_html, conta=req.conta, origem="colado", titulo=req.nome_aula)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if req.video_id:
        aula = banco.aula_por_youtube(req.video_id)
        if aula:
            banco.vincular_tec(r["tec_id"], aula["id"], "manual")
            r["vinculo"] = {"vinculado": True, "aula": aula["titulo"], "youtube_id": req.video_id}
    return r


@router.post("/api/tec/varrer")
def tec_varrer():
    return {"resultados": ingestor.varrer_inbox()}


@router.get("/api/tec/lista")
def tec_lista(pendentes: bool = False):
    return {"tec": banco.listar_tec(pendentes=pendentes)}


class VinculoReq(BaseModel):
    tec_id: int
    video_id: str


@router.post("/api/tec/vincular")
def tec_vincular(req: VinculoReq):
    aula = banco.aula_por_youtube(req.video_id)
    if not aula or not banco.obter_tec(req.tec_id):
        raise HTTPException(404, "Aula ou texto do TEC nao encontrado.")
    banco.vincular_tec(req.tec_id, aula["id"], "manual")
    return {"status": "ok"}
