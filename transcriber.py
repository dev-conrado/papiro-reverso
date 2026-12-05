"""
Transcricao PRECISA com timestamps.

Estrategia:
 1. Whisper (faster-whisper se instalado; senao openai-whisper) com modelo 'small' ou maior,
    idioma fixo pt, VAD (ignora silencio/ruido), sem 'condition_on_previous_text' (evita loops
    e alucinacao) e com um PROMPT INICIAL montado com o vocabulario da aula do TEC Concursos
    (paroxitona, bocaiuva, ditongo crescente...). Isso reduz muito os erros de termos tecnicos.
 2. Legenda do YouTube so entra se TRANSCRICAO_PREFERIR_LEGENDA=1 (legenda automatica costuma
    ser pior que o Whisper em termos juridicos e gramaticais).
 3. Correcao conservadora com o glossario do TEC (cada troca fica registrada em 'correcoes').

Retorno padrao: lista de segmentos [{"inicio": s, "fim": s, "texto": str}].
"""
import os
import re
import difflib
from pathlib import Path
from config import DIR_TRANSCRICOES, WHISPER_MODEL, WHISPER_MOTOR, PREFERIR_LEGENDA, DIR_MODELOS_WHISPER
from tec_lesson_parser import sem_acento

_MODELO_CACHE = {}


# ------------------------------------------------------------- legenda
def _t_vtt(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    partes = ts.split(":")
    partes = [float(p) for p in partes]
    while len(partes) < 3:
        partes.insert(0, 0.0)
    return partes[0] * 3600 + partes[1] * 60 + partes[2]


def ler_legenda(caminho: Path) -> list:
    """VTT/SRT -> segmentos com tempo. Remove a repeticao 'rolante' das legendas automaticas."""
    bruto = Path(caminho).read_text(encoding="utf-8", errors="ignore")
    blocos = re.split(r"\n\s*\n", bruto)
    segmentos, anteriores = [], []
    for b in blocos:
        linhas = [l.strip() for l in b.splitlines() if l.strip()]
        idx = next((i for i, l in enumerate(linhas) if "-->" in l), None)
        if idx is None:
            continue
        ini, fim = [x.strip().split(" ")[0] for x in linhas[idx].split("-->")[:2]]
        textos = []
        for l in linhas[idx + 1:]:
            l = re.sub(r"<[^>]+>", "", l).strip()
            if l:
                textos.append(l)
        novos = [t for t in textos if t not in anteriores]
        anteriores = textos
        if novos:
            segmentos.append({"inicio": round(_t_vtt(ini), 2), "fim": round(_t_vtt(fim), 2),
                              "texto": " ".join(novos)})
    return segmentos


# ------------------------------------------------------------- whisper
def montar_prompt_inicial(titulo: str, glossario: list = None, materia: str = "") -> str:
    base = f"Videoaula de concurso público. {materia + '. ' if materia else ''}Tema: {titulo}."
    if glossario:
        termos, tam = [], len(base)
        for t in glossario:
            if tam + len(t) + 2 > 380:
                break
            termos.append(t)
            tam += len(t) + 2
        if termos:
            base += " Termos: " + ", ".join(termos) + "."
    return base


def _cuda_funciona(m) -> bool:
    """Testa de verdade (1 passada no codificador) se a placa de video funciona.
    DLLs do CUDA ausentes (cublas/cudnn) so dao erro na hora de usar, nao ao carregar o modelo."""
    try:
        import numpy as np
        mels = getattr(getattr(m, "feature_extractor", None), "n_mels", 80)
        m.encode(np.zeros((mels, 3000), dtype=np.float32))      # formato certo: (n_mels, quadros)
        return True
    except Exception:  # noqa: BLE001
        return False


def _carregar_faster(nome, forcar_cpu=False):
    from faster_whisper import WhisperModel
    chave = ("faster", nome, "cpu" if forcar_cpu else "auto")
    if chave in _MODELO_CACHE:
        return _MODELO_CACHE[chave]
    raiz = str(DIR_MODELOS_WHISPER)
    if forcar_cpu:
        m = WhisperModel(nome, device="cpu", compute_type="int8", download_root=raiz)
    else:
        m = WhisperModel(nome, device="auto", compute_type="auto", download_root=raiz)
        if getattr(getattr(m, "model", None), "device", "cpu") == "cuda" and not _cuda_funciona(m):
            print("[Whisper] A placa de video nao esta utilizavel (DLLs do CUDA ausentes?): usando o processador.")
            m = WhisperModel(nome, device="cpu", compute_type="int8", download_root=raiz)
    _MODELO_CACHE[chave] = m
    return m


def _carregar_openai(nome):
    import whisper
    if ("openai", nome) not in _MODELO_CACHE:
        _MODELO_CACHE[("openai", nome)] = whisper.load_model(nome, download_root=str(DIR_MODELOS_WHISPER))
    return _MODELO_CACHE[("openai", nome)]


def _motor_disponivel() -> str:
    if WHISPER_MOTOR in ("faster", "openai"):
        return WHISPER_MOTOR
    try:
        import faster_whisper  # noqa: F401
        return "faster"
    except ImportError:
        return "openai"


def _decodificar_ffmpeg(caminho):
    """Audio -> vetor float32 mono 16 kHz usando o ffmpeg (que o programa ja exige).
    Plano B para quando o PyAV instalado e novo demais para o faster-whisper (erro 'metadata_errors')."""
    import shutil
    import subprocess
    import sys
    import numpy as np
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("O ffmpeg não foi encontrado. Instale com:  winget install ffmpeg   (feche e abra o programa depois).")
    cmd = [ffmpeg, "-nostdin", "-v", "error", "-i", str(caminho), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True, creationflags=0x08000000 if sys.platform.startswith("win") else 0)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("O ffmpeg não conseguiu ler o áudio: " + r.stderr.decode(errors="replace").strip()[-200:])
    return np.frombuffer(r.stdout, dtype=np.float32)


def transcrever_arquivo(modelo, caminho, **kw):
    """modelo.transcribe com plano B: se o PyAV for incompativel com o faster-whisper, decodifica o audio com o ffmpeg."""
    try:
        return modelo.transcribe(str(caminho), **kw)
    except TypeError as e:
        if "metadata_errors" not in str(e):
            raise
        print("[Whisper] O PyAV instalado e incompativel com este faster-whisper: decodificando o audio com o ffmpeg.")
        return modelo.transcribe(_decodificar_ffmpeg(caminho), **kw)


_ERRO_CUDA = re.compile(r"cublas|cudnn|cuda|\.dll|libcu", re.I)


def _transcrever_faster(modelo, caminho, prompt: str, progresso) -> list:
    gen, info = transcrever_arquivo(
        modelo, caminho, language="pt", beam_size=5, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False, initial_prompt=prompt or None,
        temperature=[0.0, 0.2, 0.4])
    total = float(getattr(info, "duration", 0) or 0)
    segs = []
    for s in gen:
        if getattr(s, "no_speech_prob", 0) > 0.8:
            continue
        t = s.text.strip()
        if t:
            segs.append({"inicio": round(s.start, 2), "fim": round(s.end, 2), "texto": t})
        if progresso and total:
            progresso(min(float(s.end), total), total)           # andamento: quanto do audio ja foi transcrito
    return segs


def transcrever_whisper(caminho: str, prompt: str = "", modelo_whisper: str = None, progresso=None) -> tuple:
    motor = _motor_disponivel()
    if not modelo_whisper:
        import whisper_modelos                              # modelo padrao escolhido no painel de configuracao
        modelo_whisper = whisper_modelos.modelo_para_usar()
    print(f"[Whisper/{motor}] modelo '{modelo_whisper}' -> {Path(caminho).name}")
    segs = []
    if motor == "faster":
        try:
            segs = _transcrever_faster(_carregar_faster(modelo_whisper), caminho, prompt, progresso)
        except RuntimeError as e:
            if not _ERRO_CUDA.search(str(e)):
                raise
            print("[Whisper] Falha da placa de video durante a transcricao: refazendo no processador.")
            _MODELO_CACHE.pop(("faster", modelo_whisper, "auto"), None)
            segs = _transcrever_faster(_carregar_faster(modelo_whisper, forcar_cpu=True), caminho, prompt, progresso)
    else:
        import torch
        modelo = _carregar_openai(modelo_whisper)
        r = modelo.transcribe(
            str(caminho), language="pt", initial_prompt=prompt or None,
            condition_on_previous_text=False, temperature=(0.0, 0.2, 0.4),
            beam_size=5, best_of=5, fp16=torch.cuda.is_available())
        for s in r.get("segments", []):
            t = s["text"].strip()
            if t and s.get("no_speech_prob", 0) <= 0.8:
                segs.append({"inicio": round(s["start"], 2), "fim": round(s["end"], 2), "texto": t})
    return segs, f"{motor}:{modelo_whisper}"


# ------------------------------------------------- correcao com glossario
_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]{7,}")


def corrigir_com_glossario(segmentos: list, glossario: list, texto_tec: str = "") -> tuple:
    """
    Troca palavras mal reconhecidas por termos do glossario do TEC. Muito conservador:
      - so palavras com 7+ letras que NAO existem no texto do TEC;
      - so se houver um termo do glossario com similaridade >= 0.86;
      - toda troca vira uma entrada em 'correcoes' (antes, depois, tempo) para auditoria.
    """
    termos = {}
    for g in glossario or []:
        for p in re.findall(r"[A-Za-zÀ-ÿ]{7,}", g):
            termos.setdefault(sem_acento(p.lower()), p.lower())
    if not termos:
        return segmentos, []
    exatas = {p.lower() for p in re.findall(r"[A-Za-zÀ-ÿ]{4,}", texto_tec or "")}
    conhecidas = {sem_acento(p) for p in exatas}
    chaves = list(termos)
    correcoes, saida = [], []
    for seg in segmentos:
        def troca(m):
            pal = m.group(0)
            if pal.lower() in exatas:            # a grafia ja existe no texto do TEC: nao mexe
                return pal                       # (ex.: a aula cita 'pudico' e 'púdico' de proposito)
            n = sem_acento(pal.lower())
            if n in termos:                      # so diferenca de acento/caixa
                alvo = termos[n]
            elif n in conhecidas:
                return pal
            else:
                prox = difflib.get_close_matches(n, chaves, n=1, cutoff=0.86)
                if not prox:
                    return pal
                alvo = termos[prox[0]]
            if alvo == pal.lower():
                return pal
            novo = alvo.capitalize() if pal[0].isupper() else alvo
            correcoes.append({"antes": pal, "depois": novo, "t": seg["inicio"]})
            return novo
        saida.append({**seg, "texto": _PALAVRA.sub(troca, seg["texto"])})
    return saida, correcoes


# ---------------------------------------------------------- orquestracao
def transcrever_com_segmentos(caminho_audio: str, titulo: str, glossario: list = None, modelo_whisper: str = None, progresso=None,
                              texto_tec: str = "", materia: str = "") -> dict:
    caminho = Path(caminho_audio)
    segs, origem, modelo = [], None, None

    if PREFERIR_LEGENDA:
        pasta = caminho.parent
        legendas = sorted(list(pasta.glob(f"{caminho.stem}*.vtt")) + list(pasta.glob(f"{caminho.stem}*.srt")))
        if legendas:
            segs = ler_legenda(legendas[0])
            if sum(len(s["texto"]) for s in segs) > 200:
                origem, modelo = "legenda", legendas[0].name
            else:
                segs = []

    if not segs:
        prompt = montar_prompt_inicial(titulo, glossario, materia)
        segs, modelo = transcrever_whisper(str(caminho), prompt, modelo_whisper, progresso)
        origem = "whisper"

    segs, correcoes = corrigir_com_glossario(segs, glossario, texto_tec)
    if correcoes:
        print(f"[Transcricao] {len(correcoes)} termo(s) corrigido(s) com o glossario do TEC")
    return {"segmentos": segs, "origem": origem, "modelo": modelo, "correcoes": correcoes}


def salvar_transcricao(titulo: str, texto: str) -> Path:
    nome = re.sub(r'[\\/*?:"<>|]', "", titulo).strip()[:80] + ".txt"
    caminho = DIR_TRANSCRICOES / nome
    caminho.write_text(texto, encoding="utf-8")
    print(f"[Sucesso] Transcricao salva em: {caminho}")
    return caminho


def transcrever_audio(caminho_audio: str, titulo: str) -> str:
    """Compatibilidade com main.py / gui.py: devolve so o texto (tambem salva o .txt)."""
    r = transcrever_com_segmentos(caminho_audio, titulo)
    texto = " ".join(s["texto"] for s in r["segmentos"]).strip()
    salvar_transcricao(titulo, texto)
    return texto
