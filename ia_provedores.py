"""
IA DO COMPUTADOR: detecta e usa a IA que ja estiver instalada, SEM instalar bibliotecas (so HTTP).

Provedores:
  * Ollama                              http://127.0.0.1:11434     (o mais comum; baixa modelos com 1 clique)
  * LM Studio / llama.cpp / Jan          servidores locais compativeis com a API da OpenAI
  * Gemini (nuvem, gratuito com chave)   variavel de ambiente GEMINI_API_KEY

Escolha: em ⚙ > IA local o usuario escolhe provedor e modelo; em "auto" usa o primeiro que estiver funcionando.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA_URL.startswith("http"):
    OLLAMA_URL = "http://" + OLLAMA_URL
OLLAMA_URL = OLLAMA_URL.rstrip("/")
SERVIDORES_OPENAI = [("lmstudio", "LM Studio", "http://127.0.0.1:1234"), ("llamacpp", "llama.cpp (servidor)", "http://127.0.0.1:8080"),
                     ("jan", "Jan", "http://127.0.0.1:1337")]
NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
GEMINI_MODELO = "gemini-2.5-flash"
# modelos sugeridos (de um PC fraco a um forte). "min_ram" = GB de memoria para rodar com folga
RECOMENDADOS = [
    {"id": "llama3.2:3b", "nome": "Leve", "mb": 2000, "min_ram": 4, "nota": "Para PC fraco (4 a 8 GB de RAM): rápido, mas erra mais e resume pior."},
    {"id": "qwen2.5:7b", "nome": "Equilibrado", "mb": 4700, "min_ram": 8, "nota": "Bom português e boa qualidade em PC comum (8 GB de RAM ou mais). Recomendado."},
    {"id": "qwen2.5:14b", "nome": "Forte", "mb": 9000, "min_ram": 24, "nota": "Melhor qualidade; precisa de 24 GB de RAM (ou placa de vídeo com 12 GB)."},
]


class SemIA(RuntimeError):
    """Nenhuma IA disponivel (nem local nem Gemini)."""


# ------------------------------------------------------------------ HTTP simples
def _http(metodo: str, url: str, corpo=None, timeout: float = 5.0, cabecalhos: dict = None):
    dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
    req = urllib.request.Request(url, data=dados, method=metodo, headers={"Content-Type": "application/json", **(cabecalhos or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def _tentar(url: str, timeout: float = 1.2):
    try:
        return _http("GET", url, timeout=timeout)
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ hardware
def ram_gb() -> float:
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong),
                            ("e", ctypes.c_ulonglong), ("f", ctypes.c_ulonglong), ("g", ctypes.c_ulonglong), ("h", ctypes.c_ulonglong),
                            ("i", ctypes.c_ulonglong)]
            ms = MS()
            ms.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            return round(ms.total / 1e9, 1)
        if sys.platform == "darwin":
            return round(int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 1e9, 1)
        with open("/proc/meminfo", encoding="utf-8") as f:
            return round(int(f.readline().split()[1]) * 1024 / 1e9, 1)
    except Exception:  # noqa: BLE001
        return 0.0


def gpu() -> dict:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"nome": None, "vram_gb": 0}
    try:
        r = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                           creationflags=0x08000000 if sys.platform.startswith("win") else 0)
        nome, mem = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
        return {"nome": nome, "vram_gb": round(int(mem) / 1024, 1)}
    except Exception:  # noqa: BLE001
        return {"nome": None, "vram_gb": 0}


def recomendado_para(ram: float, vram: float) -> dict:
    escolhido = RECOMENDADOS[0]
    for m in RECOMENDADOS:
        if ram >= m["min_ram"] or (vram >= 12 and m["id"] == "qwen2.5:14b") or (vram >= 6 and m["id"] == "qwen2.5:7b"):
            escolhido = m
    return escolhido


# ------------------------------------------------------------------ deteccao
def _caminho_ollama():
    achado = shutil.which("ollama")
    if achado:
        return achado
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles")):
        if base:
            p = os.path.join(base, "Programs", "Ollama", "ollama.exe") if base == os.environ.get("LOCALAPPDATA") else os.path.join(base, "Ollama", "ollama.exe")
            if os.path.exists(p):
                return p
    return None


def _config_ia() -> dict:
    try:
        import plataforma_config
        return plataforma_config.carregar().get("ia", {})
    except Exception:  # noqa: BLE001
        return {}


def detectar() -> dict:
    tags = _tentar(OLLAMA_URL + "/api/tags")
    ollama = {"id": "ollama", "nome": "Ollama", "rodando": tags is not None, "instalado": bool(_caminho_ollama()) or tags is not None,
              "url": OLLAMA_URL, "modelos": [{"nome": m.get("name") or m.get("model"), "mb": round((m.get("size") or 0) / 1e6)}
                                              for m in (tags or {}).get("models", [])]}
    locais = []
    for pid, nome, url in SERVIDORES_OPENAI:
        r = _tentar(url + "/v1/models")
        if r is not None:
            locais.append({"id": pid, "nome": nome, "url": url, "modelos": [{"nome": m.get("id"), "mb": 0} for m in r.get("data", []) if m.get("id")]})
    chave = bool(os.getenv("GEMINI_API_KEY"))
    try:
        import config
        chave = chave or bool(config.GEMINI_API_KEY)
    except Exception:  # noqa: BLE001
        pass
    ram, g = ram_gb(), gpu()
    return {"ollama": ollama, "locais": locais, "gemini": {"chave": chave, "modelo": GEMINI_MODELO}, "hardware": {"ram_gb": ram, **g},
            "recomendado": recomendado_para(ram, g["vram_gb"]), "recomendados": RECOMENDADOS, "ativo": ativo(ollama, locais, chave),
            "config": _config_ia(), "pull": estado_pull()}


def ativo(ollama=None, locais=None, chave=None):
    """Qual IA sera usada agora: {'provedor','modelo','url'} ou None."""
    if ollama is None:
        d = detectar_leve()
        ollama, locais, chave = d
    cfg = _config_ia()
    prov, modelo_cfg = cfg.get("provedor") or "auto", cfg.get("modelo")
    if prov in ("auto", "ollama") and ollama["rodando"] and ollama["modelos"]:
        nomes = [m["nome"] for m in ollama["modelos"]]
        escolhido = modelo_cfg if modelo_cfg in nomes else next((r["id"] for r in RECOMENDADOS[::-1] if r["id"] in nomes), nomes[0])
        return {"provedor": "ollama", "modelo": escolhido, "url": ollama["url"]}
    if prov in ("auto", "openai_local") and locais:
        l = next((x for x in locais if x["modelos"]), None)
        if l:
            nomes = [m["nome"] for m in l["modelos"]]
            return {"provedor": "openai_local", "modelo": modelo_cfg if modelo_cfg in nomes else nomes[0], "url": l["url"], "nome": l["nome"]}
    if prov in ("auto", "gemini") and chave:
        return {"provedor": "gemini", "modelo": GEMINI_MODELO, "url": "https://generativelanguage.googleapis.com"}
    return None


def detectar_leve():
    tags = _tentar(OLLAMA_URL + "/api/tags", 0.6)
    ollama = {"rodando": tags is not None, "url": OLLAMA_URL, "modelos": [{"nome": m.get("name") or m.get("model")} for m in (tags or {}).get("models", [])]}
    locais = []
    for pid, nome, url in SERVIDORES_OPENAI:
        r = _tentar(url + "/v1/models", 0.6)
        if r is not None:
            locais.append({"id": pid, "nome": nome, "url": url, "modelos": [{"nome": m.get("id")} for m in r.get("data", []) if m.get("id")]})
    chave = bool(os.getenv("GEMINI_API_KEY"))
    try:
        import config
        chave = chave or bool(config.GEMINI_API_KEY)
    except Exception:  # noqa: BLE001
        pass
    return ollama, locais, chave


def disponivel() -> bool:
    return ativo() is not None


def modelo_id() -> str:
    a = ativo()
    return f"{a['provedor']}:{a['modelo']}" if a else "sem-ia"


# ------------------------------------------------------------------ JSON da resposta
def extrair_json(texto: str) -> dict:
    """Pega o objeto JSON da resposta, ignorando blocos de 'pensamento', cercas de codigo e conversa antes/depois."""
    t = re.sub(r"<think>[\s\S]*?</think>", "", texto or "", flags=re.I)
    t = re.sub(r"```(?:json)?", "", t).strip()
    ini = t.find("{")
    if ini < 0:
        raise ValueError("A IA nao devolveu JSON.")
    prof, dentro, esc = 0, False, False
    for i in range(ini, len(t)):
        c = t[i]
        if dentro:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                dentro = False
        elif c == '"':
            dentro = True
        elif c == "{":
            prof += 1
        elif c == "}":
            prof -= 1
            if prof == 0:
                return json.loads(t[ini:i + 1])
    return json.loads(t[ini:])          # JSON cortado: deixa o erro aparecer


# ------------------------------------------------------------------ conversa
def _conversar(a: dict, prompt: str, sistema: str, temperatura: float, timeout: float) -> str:
    msgs = ([{"role": "system", "content": sistema}] if sistema else []) + [{"role": "user", "content": prompt}]
    if a["provedor"] == "ollama":
        r = _http("POST", a["url"] + "/api/chat", {"model": a["modelo"], "messages": msgs, "stream": False, "format": "json",
                                                  "options": {"temperature": temperatura, "num_ctx": NUM_CTX}}, timeout=timeout)
        return (r.get("message") or {}).get("content", "")
    if a["provedor"] == "openai_local":
        r = _http("POST", a["url"] + "/v1/chat/completions", {"model": a["modelo"], "messages": msgs, "temperature": temperatura}, timeout=timeout)
        return r["choices"][0]["message"]["content"]
    chave = os.getenv("GEMINI_API_KEY") or __import__("config").GEMINI_API_KEY
    corpo = {"contents": [{"parts": [{"text": (sistema + "\n\n" if sistema else "") + prompt}]}],
             "generationConfig": {"responseMimeType": "application/json", "temperature": temperatura}}
    r = _http("POST", f"{a['url']}/v1beta/models/{a['modelo']}:generateContent", corpo, timeout=timeout, cabecalhos={"x-goog-api-key": chave})
    return r["candidates"][0]["content"]["parts"][0]["text"]


def chat_json(prompt: str, sistema: str = "", temperatura: float = 0.2, tentativas: int = 2, timeout: float = 900.0) -> dict:
    a = ativo()
    if not a:
        raise SemIA("Nenhuma IA encontrada neste computador (Ollama, LM Studio...) e sem chave do Gemini.")
    ultimo = None
    for i in range(tentativas):
        extra = "" if i == 0 else "\n\nATENÇÃO: responda SOMENTE com JSON válido, sem texto antes ou depois."
        try:
            return extrair_json(_conversar(a, prompt + extra, sistema, temperatura, timeout))
        except (ValueError, KeyError) as e:          # resposta fora do formato: tenta de novo
            ultimo = e
        except urllib.error.HTTPError as e:
            corpo = ""
            try:
                corpo = e.read().decode("utf-8", "replace")[:200]
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"A IA ({a['provedor']}) recusou o pedido: {e.code} {corpo}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise RuntimeError(f"Não consegui falar com a IA ({a['provedor']}): {getattr(e, 'reason', e)}") from e
    raise RuntimeError(f"A IA não devolveu um JSON válido ({ultimo}). Modelos pequenos às vezes falham: tente de novo ou use um modelo maior.")


def testar() -> dict:
    a = ativo()
    if not a:
        raise SemIA("Nenhuma IA encontrada.")
    t0 = time.time()
    r = chat_json('Responda SOMENTE com este JSON preenchido: {"ok": true, "resposta": "uma frase curta em português sobre concursos públicos"}',
                  tentativas=1, timeout=300)
    return {"ok": True, "segundos": round(time.time() - t0, 1), "provedor": a["provedor"], "modelo": a["modelo"], "resposta": str(r.get("resposta", ""))[:200]}


def ligar_ollama() -> dict:
    exe = _caminho_ollama()
    if not exe:
        raise RuntimeError("O Ollama não está instalado. Baixe em https://ollama.com/download e instale (é gratuito).")
    if _tentar(OLLAMA_URL + "/api/tags") is not None:
        return {"status": "ja_rodando"}
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=(0x08000000 | 0x00000008) if sys.platform.startswith("win") else 0)
    for _ in range(20):
        time.sleep(0.5)
        if _tentar(OLLAMA_URL + "/api/tags") is not None:
            return {"status": "ligado"}
    raise RuntimeError("Tentei ligar o Ollama, mas ele não respondeu. Abra o aplicativo Ollama pelo menu Iniciar e tente de novo.")


# ------------------------------------------------------------------ baixar modelo (Ollama /api/pull)
_PULL: dict = {}
_LOCK = threading.Lock()


def estado_pull() -> dict:
    return {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")} for k, v in _PULL.items()}


def _rodar_pull(nome: str):
    j = _PULL[nome]
    camadas = {}
    try:
        req = urllib.request.Request(OLLAMA_URL + "/api/pull", data=json.dumps({"model": nome, "stream": True}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            for bruta in r:
                if not bruta.strip():
                    continue
                d = json.loads(bruta.decode("utf-8", "replace"))
                if d.get("error"):
                    raise RuntimeError(d["error"])
                if d.get("total"):
                    camadas[d.get("digest", "?")] = (d.get("completed", 0), d["total"])
                tot = sum(t for _, t in camadas.values()) or 0
                comp = sum(c for c, _ in camadas.values())
                agora = time.time()
                am = j.setdefault("_am", [])
                am.append((agora, comp))
                am[:] = [x for x in am if agora - x[0] <= 6]
                vel = (am[-1][1] - am[0][1]) / (am[-1][0] - am[0][0]) if len(am) > 1 and am[-1][0] > am[0][0] else 0
                j.update(estado="baixando", status=d.get("status", ""), baixado=comp, total=tot, pct=int(comp / tot * 100) if tot else None, vel=int(vel))
        j.update(estado="pronto", pct=100, vel=0)
        cfg = _config_ia()
        if not cfg.get("modelo"):
            try:
                import plataforma_config
                plataforma_config.salvar({"ia": {"modelo": nome}})
            except Exception:  # noqa: BLE001
                pass
    except urllib.error.URLError:
        j.update(estado="erro", erro="Não consegui falar com o Ollama. Ele está ligado? (veja a mensagem acima e use 'Ligar o Ollama')")
    except Exception as e:  # noqa: BLE001
        j.update(estado="erro", erro=str(e)[:200])


def baixar_modelo(nome: str) -> dict:
    if not re.match(r"^[\w.\-:/]{2,80}$", nome or ""):
        raise ValueError("Nome de modelo inválido.")
    if _tentar(OLLAMA_URL + "/api/tags") is None:
        raise RuntimeError("O Ollama não está rodando. Instale (https://ollama.com/download) ou ligue-o e tente de novo.")
    with _LOCK:
        if (_PULL.get(nome) or {}).get("estado") in ("preparando", "baixando"):
            return {"status": "ja_em_andamento"}
        _PULL[nome] = {"estado": "preparando", "modelo": nome, "pct": None, "baixado": 0, "total": 0, "vel": 0, "status": "", "erro": None}
    threading.Thread(target=_rodar_pull, args=(nome,), daemon=True).start()
    return {"status": "iniciado"}
