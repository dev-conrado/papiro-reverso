"""
Baixar o video (1080p / 720p / 480p, com audio) ou so o audio (192k / 64k) de uma aula, com progresso real,
e listar / excluir os arquivos que ja existem (video, audio, apostila PDF, flashcards Anki).
"""
import glob
import re
import threading
import urllib.parse
from pathlib import Path
from config import DIR_VIDEOS, DIR_AUDIO, DIR_PDFS, DIR_ANKI
from downloader import sanitizar_nome

VIDEO = {"1080p": 1080, "720p": 720, "480p": 480}
AUDIO = {"192k": "192", "64k": "64"}
MB_POR_MIN = {"1080p": 18.0, "720p": 9.0, "480p": 4.5, "192k": 1.5, "64k": 0.5}      # estimativa mostrada antes de baixar
EM_ANDAMENTO = ("preparando", "baixando", "juntando")
_JOBS: dict = {}
_LOCK = threading.Lock()


def _chave(video_id: str, tipo: str) -> str:
    return f"{video_id}:{tipo}"


def _publico(j):
    return None if j is None else {k: v for k, v in j.items() if not k.startswith("_")}


def estado(video_id: str) -> dict:
    return {t: _publico(_JOBS.get(_chave(video_id, t))) for t in ("video", "audio")}


def _opcoes_yt(titulo: str, tipo: str, opcao: str, job: dict) -> dict:
    nome = sanitizar_nome(titulo)

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            baixado = d.get("downloaded_bytes") or 0
            job.update(estado="baixando", baixado=int(baixado), total=int(total), vel=int(d.get("speed") or 0),
                       eta=d.get("eta"), pct=min(99, int(baixado / total * 100)) if total else None,
                       arquivo=Path(d.get("filename") or "").name)
        elif d.get("status") == "finished":
            job["parte"] = min(job.get("partes", 1), job.get("parte", 1) + 1)

    def pos(d):
        if d.get("status") == "started":
            job.update(estado="juntando", pct=None)

    base = {"quiet": True, "no_warnings": True, "noprogress": True, "progress_hooks": [hook], "postprocessor_hooks": [pos]}
    if tipo == "video":
        alt = VIDEO[opcao]
        return {**base, "format": f"bestvideo[height<={alt}]+bestaudio/best[height<={alt}]/best",
                "outtmpl": str(DIR_VIDEOS / f"{nome}_{opcao}.%(ext)s"), "merge_output_format": "mp4"}
    kbps = AUDIO[opcao]
    return {**base, "format": "bestaudio/best", "outtmpl": str(DIR_AUDIO / f"{nome}_{kbps}k.%(ext)s"),
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": kbps}]}


def _rodar(k: str, video_id: str, titulo: str, tipo: str, opcao: str):
    job = _JOBS[k]
    try:
        from yt_dlp import YoutubeDL
        with YoutubeDL(_opcoes_yt(titulo, tipo, opcao, job)) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
        job.update(estado="pronto", pct=100, eta=0, vel=0)
    except ImportError:
        job.update(estado="erro", erro="Falta o componente yt-dlp. Dê dois cliques em Iniciar.bat para instalar.")
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "ffmpeg" in msg.lower() or "ffprobe" in msg.lower():
            msg = "Falta o ffmpeg (junta o vídeo com o áudio). Instale com:  winget install ffmpeg   e abra o programa de novo."
        elif "resolve" in msg.lower() or "connection" in msg.lower() or "urlopen" in msg.lower():
            msg = "Sem conexão com o YouTube. Verifique a internet e tente de novo."
        else:
            msg = (msg.splitlines() or [msg])[-1][:200]
        job.update(estado="erro", erro=msg)


def iniciar(video_id: str, titulo: str, tipo: str, opcao: str) -> dict:
    if tipo == "video" and opcao not in VIDEO or tipo == "audio" and opcao not in AUDIO or tipo not in ("video", "audio"):
        raise ValueError("Escolha uma opção válida (vídeo: 1080p, 720p ou 480p; áudio: 192k ou 64k).")
    k = _chave(video_id, tipo)
    with _LOCK:
        if (_JOBS.get(k) or {}).get("estado") in EM_ANDAMENTO:
            return {"status": "ja_em_andamento"}
        _JOBS[k] = {"estado": "preparando", "tipo": tipo, "opcao": opcao, "pct": None, "baixado": 0, "total": 0, "vel": 0,
                    "eta": None, "parte": 1, "partes": 2 if tipo == "video" else 1, "arquivo": "", "erro": None}
    threading.Thread(target=_rodar, args=(k, video_id, titulo, tipo, opcao), daemon=True).start()
    return {"status": "iniciado"}


# ------------------------------------------------------------------ arquivos
def _pastas(titulo: str):
    n = glob.escape(sanitizar_nome(titulo))
    return [("video", DIR_VIDEOS, "videos", f"{n}_*.mp4"), ("audio", DIR_AUDIO, "audios", f"{n}*.mp3"),
            ("pdf", DIR_PDFS, "apostilas_pdf", f"Apostila_{n}*.pdf"), ("anki", DIR_ANKI, "anki", f"Flashcards_{n}*.apkg")]


def arquivos(titulo: str) -> list:
    saida = []
    for tipo, pasta, sub, padrao in _pastas(titulo):
        for f in sorted(pasta.glob(padrao)):
            saida.append({"tipo": tipo, "nome": f.name, "bytes": f.stat().st_size, "pasta": sub,
                          "url": f"/output/{sub}/{urllib.parse.quote(f.name)}"})
    return saida


def excluir(titulo: str, nome: str) -> dict:
    for a in arquivos(titulo):
        if a["nome"] == nome:
            dir_ = next(p for t, p, s, _ in _pastas(titulo) if s == a["pasta"])
            (dir_ / nome).unlink()
            return {"status": "excluido", "liberado": a["bytes"]}
    raise ValueError("Arquivo não encontrado.")
