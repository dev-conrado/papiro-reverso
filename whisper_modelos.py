"""
Modelos do Whisper: escolher, baixar (com progresso real), ter varios instalados, remover e definir o padrao.

Ficam em modelos/whisper/ (formato faster-whisper). Se o componente faster-whisper nao estiver instalado,
o botao Baixar instala ele sozinho primeiro (a fase aparece na barra).
"""
import importlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from config import DIR_MODELOS_WHISPER as DIR, WHISPER_MODEL
import plataforma_config

# id, nome, tamanho aproximado (MB), repositorio no Hugging Face, destaque, descricao
CATALOGO = [
    {"id": "base", "nome": "Leve", "mb": 145, "repo": "Systran/faster-whisper-base", "opcao": 1,
     "nota": "Pequeno e rápido: roda em qualquer computador, mas erra mais termos técnicos."},
    {"id": "small", "nome": "Médio", "mb": 480, "repo": "Systran/faster-whisper-small", "opcao": 2, "recomendado": True,
     "nota": "Bom equilíbrio entre velocidade e precisão. Recomendado para começar."},
    {"id": "medium", "nome": "Grande", "mb": 1530, "repo": "Systran/faster-whisper-medium", "opcao": 3,
     "nota": "O mais preciso dos três com termos jurídicos e gramaticais; mais lento sem placa de vídeo."},
    {"id": "tiny", "nome": "Mínimo", "mb": 78, "repo": "Systran/faster-whisper-tiny", "nota": "Muito pequeno, só para testes."},
    {"id": "large-v3-turbo", "nome": "Extra: Turbo", "mb": 1620, "repo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
     "nota": "Quase a precisão do Large, bem mais rápido."},
    {"id": "large-v3", "nome": "Extra: Máximo", "mb": 3090, "repo": "Systran/faster-whisper-large-v3",
     "nota": "O mais preciso de todos. Pesado: ideal com placa de vídeo."},
]
IDS = {m["id"] for m in CATALOGO}
ORDEM_PREFERIDA = ["small", "medium", "base", "large-v3-turbo", "large-v3", "tiny"]
_JOBS: dict = {}
_LOCK = threading.Lock()
EM_ANDAMENTO = ("preparando", "componente", "baixando")


def _pastas(modelo: str) -> list:
    padrao = re.compile(rf"^models--[^/]+--faster-whisper-{re.escape(modelo)}$")
    return [p for p in DIR.iterdir() if p.is_dir() and padrao.match(p.name)] if DIR.exists() else []


def instalado(modelo: str) -> bool:
    return any(list(p.glob("snapshots/*/model.bin")) for p in _pastas(modelo))


def _bytes_baixados(modelo: str) -> int:
    """Bytes ja baixados. Mede 'blobs' (inclui .incomplete) e, no Windows sem links simbolicos, os arquivos de 'snapshots'."""
    melhor = 0
    for p in _pastas(modelo):
        for sub in ("blobs", "snapshots"):
            total = 0
            for raiz, _, arqs in os.walk(p / sub):
                for a in arqs:
                    f = os.path.join(raiz, a)
                    try:
                        if not os.path.islink(f):
                            total += os.path.getsize(f)
                    except OSError:
                        pass
            melhor = max(melhor, total)
    return melhor


def modelo_ativo() -> str:
    """Padrao escolhido no painel (ou o da variavel WHISPER_MODEL)."""
    escolhido = plataforma_config.carregar()["whisper"]["ativo"]
    return escolhido if escolhido in IDS else WHISPER_MODEL


def modelo_para_usar() -> str:
    """O que a transcricao usa de fato: o padrao se estiver instalado; senao algum instalado; senao o padrao (baixa na hora)."""
    ativo = modelo_ativo()
    if instalado(ativo):
        return ativo
    return next((m for m in ORDEM_PREFERIDA if instalado(m)), ativo)


def estado() -> dict:
    ativo = modelo_ativo()
    itens = []
    for m in CATALOGO:
        job = _JOBS.get(m["id"]) or {}
        item = {**m, "instalado": instalado(m["id"]), "ativo": m["id"] == ativo, "baixando": False, "fase": None,
                "bytes": 0, "total": m["mb"] * 1_000_000, "total_exato": False, "velocidade": 0, "progresso": None, "erro": None, "ocupa": 0}
        if item["instalado"]:
            item["ocupa"] = _bytes_baixados(m["id"])                  # peso real no disco: o usuario ve o que libera ao excluir
        if job.get("estado") in EM_ANDAMENTO:
            baixados = _bytes_baixados(m["id"]) if job["estado"] == "baixando" else 0
            total = job.get("total") or item["total"]
            agora = time.time()
            am = job.setdefault("amostras", [])
            am.append((agora, baixados))
            del am[:-12]
            antigo = next((a for a in am if agora - a[0] >= 1.5), None)
            vel = (baixados - antigo[1]) / (agora - antigo[0]) if antigo and baixados >= antigo[1] else 0
            item.update({"baixando": True, "fase": job["estado"], "bytes": baixados, "total": total,
                         "total_exato": bool(job.get("total_exato")), "velocidade": int(vel),
                         "progresso": min(99, int(baixados / total * 100)) if total and job["estado"] == "baixando" else None})
        elif job.get("estado") == "erro":
            item["erro"] = job.get("erro")
        itens.append(item)
    return {"modelos": itens, "ativo": ativo, "pasta": str(DIR), "ativo_instalado": instalado(ativo),
            "em_uso": modelo_para_usar()}


# ------------------------------------------------------------------ download
def _tem_componente() -> bool:
    importlib.invalidate_caches()
    return importlib.util.find_spec("faster_whisper") is not None


def _instalar_componente():
    if sys.version_info[:2] > (3, 13):
        raise RuntimeError("O Whisper ainda nao funciona no Python 3.14 ou mais novo (faltam pacotes). Instale o Python 3.13 e "
                           "abra o programa de novo com Iniciar.bat: ele escolhe o 3.13 sozinho.")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "faster-whisper>=1.1.0", "av<14"],
                       capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not _tem_componente():
        ultima = (r.stderr or r.stdout or "").strip().splitlines()
        raise RuntimeError("Não consegui instalar o componente faster-whisper (" + (ultima[-1][:120] if ultima else "sem detalhes")
                           + "). Confira a internet e tente de novo.")


def _total_exato(repo: str):
    """Tamanho real do modelo (soma dos arquivos no Hugging Face). None se nao der para consultar."""
    try:
        from huggingface_hub import HfApi
        info = HfApi().model_info(repo, files_metadata=True)
        total = sum((s.size or 0) for s in info.siblings)
        return total or None
    except Exception:  # noqa: BLE001
        return None


def _baixar(modelo: str):
    """Baixa o modelo para modelos/whisper/ (precisa de internet)."""
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        from faster_whisper import download_model
    except ImportError:
        from faster_whisper.utils import download_model
    download_model(modelo, cache_dir=str(DIR))


def _rodar(modelo: str):
    job = _JOBS[modelo]
    repo = next(m["repo"] for m in CATALOGO if m["id"] == modelo)
    try:
        if not _tem_componente():
            job["estado"] = "componente"
            _instalar_componente()
        job["estado"] = "preparando"
        exato = _total_exato(repo)
        if exato:
            job["total"], job["total_exato"] = exato, True
        job["estado"] = "baixando"
        _baixar(modelo)
        if not instalado(modelo):
            raise RuntimeError("O download terminou, mas o modelo não apareceu na pasta. Tente de novo.")
        if not instalado(modelo_ativo()):                     # primeiro modelo instalado vira o padrao
            plataforma_config.salvar({"whisper": {"ativo": modelo}})
        job.update({"estado": "pronto", "erro": None, "fim": time.time()})
    except Exception as e:  # noqa: BLE001
        msg = (str(e).splitlines() or [repr(e)])[0][:220]
        if "Connection" in msg or "resolve" in msg or "Max retries" in msg or "timed out" in msg:
            msg = "Sem conexão com a internet (ou o Hugging Face está bloqueado). Verifique e tente de novo."
        job.update({"estado": "erro", "erro": msg})


def instalar(modelo: str) -> dict:
    if modelo not in IDS:
        raise ValueError("Modelo desconhecido.")
    with _LOCK:
        if instalado(modelo):
            return {"status": "ja_instalado"}
        if (_JOBS.get(modelo) or {}).get("estado") in EM_ANDAMENTO:
            return {"status": "baixando"}
        _JOBS[modelo] = {"estado": "preparando", "erro": None, "inicio": time.time(), "amostras": []}
    threading.Thread(target=_rodar, args=(modelo,), daemon=True).start()
    return {"status": "iniciado"}


def remover(modelo: str) -> dict:
    if modelo not in IDS:
        raise ValueError("Modelo desconhecido.")
    if (_JOBS.get(modelo) or {}).get("estado") in EM_ANDAMENTO:
        raise ValueError("Esse modelo está sendo baixado agora.")
    for p in _pastas(modelo):
        shutil.rmtree(p, ignore_errors=True)
    _JOBS.pop(modelo, None)
    return {"status": "removido"}


def ativar(modelo: str) -> dict:
    if modelo not in IDS:
        raise ValueError("Modelo desconhecido.")
    plataforma_config.salvar({"whisper": {"ativo": modelo}})
    return estado()


def garantir(modelo: str = None, progresso=None, limite_s: int = 6 * 3600) -> str:
    """Baixa o modelo se ainda nao estiver instalado e ESPERA terminar (instala o componente faster-whisper se faltar).
    'progresso' recebe o estado do modelo (fase, bytes, total, velocidade...) a cada segundo. Levanta RuntimeError se falhar."""
    modelo = modelo or modelo_ativo()
    if modelo not in IDS:
        raise ValueError("Modelo desconhecido.")
    if instalado(modelo):
        return modelo
    instalar(modelo)
    inicio = time.time()
    while time.time() - inicio < limite_s:
        time.sleep(1.0)
        est = next(m for m in estado()["modelos"] if m["id"] == modelo)
        if est["erro"]:
            raise RuntimeError(est["erro"])
        if instalado(modelo) and not est["baixando"]:
            return modelo
        if progresso:
            progresso(est)
    raise RuntimeError("O download do modelo demorou demais. Verifique a internet e tente de novo.")
