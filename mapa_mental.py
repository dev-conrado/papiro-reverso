"""
Mapa mental da plataforma.

ESTRUTURA (de onde vem a arvore), em ordem de preferencia no modo 'auto':
  ia   : mapa gerado pela IA a partir da transcricao + texto (salvo em dados_mapas/<video>/mapa_ia.json)
  tec  : secoes do texto da aula (HTML/PDF do TEC), sem precisar de IA
  padrao: so o titulo da aula, com instrucoes

TEMPOS (em que segundo do video cada no aparece):
  - com transcricao: cada no e ligado ao trecho do video mais parecido (TF-IDF) e a ordem e mantida
    (programacao dinamica: o mapa nunca "volta no tempo");
  - sem transcricao: tempos da IA, ou distribuidos pelo tamanho de cada secao (aproximado).

IMAGENS: o usuario pode adicionar imagens (do Gemini ou de outro lugar) a uma aula; cada imagem recebe
regioes (uma por passo) e a plataforma anima a imagem estatica passo a passo.
"""
import base64
import json
import math
import re
import uuid
from collections import Counter
from pathlib import Path
import banco
import mapa_automatico
import mapa_texto
from chunker import agrupar_linhas, tokens
from config import DIR_DADOS_MAPAS, GEMINI_API_KEY
from storage import carregar_dados

ID_VIDEO = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
LIMITE_IMAGEM = 15 * 1024 * 1024
MIME_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}


# ------------------------------------------------------------- pastas
def _dir(video_id: str, criar: bool = False) -> Path:
    if not ID_VIDEO.match(video_id or ""):
        raise ValueError("Identificador de aula invalido.")
    d = DIR_DADOS_MAPAS / video_id
    if criar:
        d.mkdir(parents=True, exist_ok=True)
    return d


def _json(caminho: Path, padrao):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return padrao


# ------------------------------------------------- arvore a partir do TEC
def _frase_inicial(texto: str, minimo: int = 110, maximo: int = 240) -> str:
    t = re.sub(r"\s+", " ", re.sub(r"(?m)^\s*[-*]\s*", "", texto or "")).strip()
    if not t:
        return ""
    saida = ""
    for parte in re.split(r"(?<=[.!?])\s+", t):
        saida = (saida + " " + parte).strip()
        if len(saida) >= minimo:
            break
    return saida if len(saida) <= maximo else saida[:maximo].rsplit(" ", 1)[0] + "…"


def arvore_do_tec(tec: dict, titulo_aula: str) -> tuple:
    """(arvore, busca) - 'busca' guarda o texto de cada no para alinhar com a transcricao."""
    resumo = tec.get("resumo") or ""
    linhas_resumo = resumo.split("\n")
    if len(linhas_resumo) > 1 and len(linhas_resumo[0]) < 60 and not linhas_resumo[0].rstrip().endswith((".", "!", "?")):
        resumo = "\n".join(linhas_resumo[1:])            # tira o titulo repetido no comeco do resumo
    raiz = {"id": "n0", "titulo": titulo_aula or tec.get("titulo") or "Aula", "descricao": _frase_inicial(resumo),
            "pegadinha": "", "filhos": []}
    busca = {"n0": (raiz["titulo"] + " ") * 2 + resumo[:600]}
    pilha, n = [(1, raiz)], 0
    for s in tec.get("secoes", []):
        titulo, texto = (s.get("titulo") or "").strip(), s.get("texto") or ""
        if not titulo:
            if len(texto) < 200:
                continue
            titulo, nivel = "Introdução", 2
        else:
            nivel = max(2, int(s.get("nivel") or 2))
        while pilha and pilha[-1][0] >= nivel:
            pilha.pop()
        n += 1
        no = {"id": f"n{n}", "titulo": titulo[:80], "descricao": _frase_inicial(texto),
              "pegadinha": _frase_inicial((s.get("destaques") or [""])[0], 60, 220), "filhos": []}
        pilha[-1][1]["filhos"].append(no)
        pilha.append((nivel, no))
        busca[no["id"]] = (titulo + " ") * 3 + texto[:900] + " " + " ".join(s.get("destaques") or [])[:300]
    if not raiz["filhos"] and tec.get("texto"):                  # texto sem titulos (ex.: OCR): blocos de paragrafos
        blocos, atual = [], ""
        for par in re.split(r"\n\s*\n|\n", tec["texto"]):
            atual = (atual + " " + par).strip()
            if len(atual) >= 500:
                blocos.append(atual)
                atual = ""
        if atual:
            blocos.append(atual)
        for i, b in enumerate(blocos[:25], 1):
            nid = f"n{i}"
            raiz["filhos"].append({"id": nid, "titulo": " ".join(b.split()[:6]) + "…", "descricao": _frase_inicial(b),
                                   "pegadinha": "", "filhos": []})
            busca[nid] = b[:900]
    return raiz, busca


def achatar(no: dict, saida: list = None, nivel: int = 0) -> list:
    saida = [] if saida is None else saida
    saida.append((no, nivel))
    for f in no.get("filhos") or []:
        achatar(f, saida, nivel + 1)
    return saida


# --------------------------------------------------------------- tempos
def _vetorizar(docs: list) -> tuple:
    n = max(1, len(docs))
    df = Counter(t for d in docs for t in d)
    idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}

    def vet(cont):
        v = {t: (1 + math.log(c)) * idf.get(t, 1.0) for t, c in cont.items() if t in idf}
        norma = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norma for t, x in v.items()}
    return vet, [vet(d) for d in docs]


def alinhar_com_transcricao(pre: list, busca: dict, segmentos: list, duracao: float) -> tuple:
    """Tempo de cada no (na ordem de 'pre'), sempre nao decrescente. Retorna (tempos, confianca 0..1)."""
    linhas = agrupar_linhas(segmentos, 25.0)
    if not linhas or len(pre) < 2:
        return None, 0.0
    janelas = []
    for i, l in enumerate(linhas):                       # janelas de ~60 s, uma por linha
        texto, fim = l["texto"], l["fim"]
        for outra in linhas[i + 1:]:
            if outra["fim"] - l["t"] > 60:
                break
            texto, fim = texto + " " + outra["texto"], outra["fim"]
        janelas.append({"t": l["t"], "texto": texto})
    vet, V = _vetorizar([Counter(tokens(j["texto"])) for j in janelas])
    Q = [vet(Counter(tokens(busca.get(no["id"], no["titulo"])))) for no, _ in pre]
    S = [[sum(w * v.get(t, 0.0) for t, w in q.items()) for v in V] for q in Q]
    W = len(janelas)
    # programacao dinamica: nos 1..N-1 escolhem janelas nao decrescentes maximizando a similaridade total
    melhor = [S[1][:]] if len(pre) > 1 else []
    voltar = []
    for i in range(2, len(pre)):
        acum, arg, prev, anterior = [], [], -1.0, 0
        for j in range(W):
            if melhor[-1][j] > prev:
                prev, anterior = melhor[-1][j], j
            acum.append(S[i][j] + prev)
            arg.append(anterior)
        melhor.append(acum)
        voltar.append(arg)
    j = max(range(W), key=lambda x: melhor[-1][x])
    caminho = [j]
    for arg in reversed(voltar):
        j = arg[j]
        caminho.append(j)
    caminho.reverse()                                     # janela de cada no 1..N-1
    tempos = [0.0] + [janelas[j]["t"] for j in caminho]
    firmes = [S[i + 1][caminho[i]] >= 0.04 for i in range(len(caminho))]
    conf = sum(1 for f in firmes if f) / max(1, len(firmes))
    # nos sem correspondencia clara: interpola entre os vizinhos firmes
    firme_idx = [0] + [i + 1 for i, f in enumerate(firmes) if f]
    for a, b in zip(firme_idx, firme_idx[1:] + [None]):
        ta = tempos[a]
        tb = tempos[b] if b is not None else max(ta, min(duracao, ta + 30))
        fim = b if b is not None else len(tempos)
        for k in range(a + 1, fim):
            if not (k in firme_idx):
                tempos[k] = ta + (tb - ta) * (k - a) / max(1, (fim - a))
    for k in range(1, len(tempos)):                      # garante ordem e limite
        tempos[k] = max(tempos[k], tempos[k - 1])
    teto = max(1.0, duracao - 1) if duracao else tempos[-1]
    return [round(min(t, teto)) for t in tempos], conf


def tempos_proporcionais(pre: list, busca: dict, duracao: float) -> list:
    pesos = [max(1, len(busca.get(no["id"], ""))) for no, _ in pre]
    total, acum, saida = float(sum(pesos)), 0.0, []
    for p in pesos:
        saida.append(round(5 + acum / total * max(10.0, duracao * 0.95 - 5)))
        acum += p
    saida[0] = 0
    return saida


# ----------------------------------------------------------- IA (salvo)
def salvar_mapa_ia(video_id: str, final: dict):
    arvore = (final or {}).get("mapa_mental")
    if isinstance(arvore, dict) and arvore.get("filhos") is not None:
        d = _dir(video_id, True)
        (d / "mapa_ia.json").write_text(json.dumps({"mapa_mental": arvore, "topicos": final.get("topicos_com_tempo", []),
                                                    "questoes": final.get("questoes", []), "banca": final.get("banca")},
                                                   ensure_ascii=False), encoding="utf-8")


def carregar_mapa_ia(video_id: str):
    return _json(_dir(video_id) / "mapa_ia.json", None)


# ------------------------------------------------------------- montagem
def _normalizar(no: dict, contador: list, usados: set):
    nid = str(no.get("id") or "")
    if not nid or nid in usados:
        contador[0] += 1
        nid = f"x{contador[0]}"
    usados.add(nid)
    no["id"] = nid
    no["titulo"] = str(no.get("titulo") or "Sem título")[:90]
    no["descricao"] = str(no.get("descricao") or "")
    no["pegadinha"] = str(no.get("pegadinha") or "")
    no["filhos"] = [f for f in (no.get("filhos") or []) if isinstance(f, dict)]
    for f in no["filhos"]:
        _normalizar(f, contador, usados)


def _titulo_duracao(video_id: str, aula):
    titulo, duracao = None, 0
    for pl in carregar_dados().get("playlists", {}).values():
        for a in pl.get("aulas", []):
            if a.get("id") == video_id:
                titulo, duracao = a.get("titulo"), a.get("duracao") or 0
    if aula:
        titulo = titulo or aula["titulo"]
        duracao = duracao or aula.get("duracao") or 0
    return titulo or f"Aula {video_id}", float(duracao or 0)


def montar_mapa(video_id: str, titulo: str = None, fonte: str = "auto") -> dict:
    aula = banco.aula_por_youtube(video_id)
    if not aula and titulo:
        banco.garantir_aula(video_id, titulo)
        aula = banco.aula_por_youtube(video_id)
    titulo_aula, duracao = _titulo_duracao(video_id, aula)
    tec = banco.obter_tec_da_aula(aula["id"]) if aula else None
    tr = banco.obter_transcricao(aula["id"]) if aula else None
    segs = (tr or {}).get("segmentos") or []
    if segs:
        duracao = max(duracao, segs[-1]["fim"])
    ia = carregar_mapa_ia(video_id)
    txt = mapa_texto.carregar(video_id, titulo_aula)               # mapa escrito a mao (mapas_texto/<video>/mapa.txt)
    # Se o mapa.txt tiver apenas a raiz sem filhos (arquivo virgem gerado como template), nao bloqueia fontes ricas como transcricao ou tec
    txt_tem_filhos = bool(txt and txt.get("arvore") and txt["arvore"].get("filhos"))
    txt_ok = bool(txt and txt.get("arvore"))
    auto = mapa_automatico.gerar(segs, titulo_aula, duracao) if segs else None        # sem IA: topicos + palavras-chave da fala
    # prioridade: o mapa que VOCE escreveu > IA > texto da aula > transcricao > arquivo so com a raiz (modelo virgem)
    disponiveis = []
    for k, ok in (("texto", txt_tem_filhos), ("ia", bool(ia)), ("tec", bool(tec)), ("transcricao", bool(auto)), ("texto", txt_ok)):
        if ok and k not in disponiveis:
            disponiveis.append(k)
    escolhida = fonte if fonte in disponiveis else (disponiveis[0] if disponiveis else "padrao")

    busca, tempos_da_ia = {}, False
    if escolhida == "texto":
        arvore = json.loads(json.dumps(txt["arvore"]))
    elif escolhida == "ia":
        arvore = json.loads(json.dumps(ia["mapa_mental"]))
        tempos_da_ia = True
    elif escolhida == "transcricao":
        arvore = auto
    elif escolhida == "tec":
        arvore, busca = arvore_do_tec(tec, titulo_aula)
    else:
        arvore = {"id": "n0", "titulo": titulo_aula, "descricao": "", "pegadinha": "", "filhos": []}
    _normalizar(arvore, [0], set())
    pre = achatar(arvore)
    for no, _ in pre:
        busca.setdefault(no["id"], (no["titulo"] + " ") * 3 + no["descricao"] + " " + no["pegadinha"])

    # tempos
    origem, confianca = "nenhum", None
    if (escolhida == "texto" and txt["tem_tempo"]) or escolhida == "transcricao":   # tempos ja vieram prontos
        for no, _ in pre:
            no["timestamp"] = int(no["timestamp"])
        origem, tempos = ("texto" if escolhida == "texto" else "transcricao"), [no["timestamp"] for no, _ in pre]
    elif escolhida != "padrao":
        tempos = None
        if segs:
            tempos, confianca = alinhar_com_transcricao(pre, busca, segs, duracao)
            origem = "transcricao" if tempos else origem
        if tempos is None and tempos_da_ia and all(isinstance(n.get("timestamp"), (int, float)) for n, _ in pre):
            tempos, origem = [int(n["timestamp"]) for n, _ in pre], "ia"
        if tempos is None:
            tempos, origem = tempos_proporcionais(pre, busca, duracao or 600), "proporcional"
        for (no, _), t in zip(pre, tempos):
            no["timestamp"] = int(t)
    else:
        arvore["timestamp"] = 0
    passos = sorted(({"id": n["id"], "titulo": n["titulo"], "t": n.get("timestamp", 0), "nivel": nv, "ordem": i}
                     for i, (n, nv) in enumerate(pre)), key=lambda p: (p["t"], p["ordem"]))
    info_texto = {"existe": bool(txt), "nos": txt["nos"] if txt else 0, "avisos": (txt["avisos"][:30] if txt else []),
                  "arquivo": txt["arquivo"] if txt else None, "versao": txt["versao"] if txt else mapa_texto.versao(video_id),
                  "sem_tempos": bool(txt and txt["arvore"] and not txt["tem_tempo"])}
    return {"video_id": video_id, "titulo": titulo_aula, "duracao": duracao, "arvore": arvore, "passos": passos,
            "fonte": {"estrutura": escolhida, "texto": info_texto, "versao": info_texto["versao"], "tempos": origem, "disponiveis": disponiveis,
                      "transcrita": bool(segs), "tem_texto": bool(tec),
                      "confianca": None if confianca is None else round(confianca, 2),
                      "texto_titulo": (tec or {}).get("titulo")},
            "imagens": listar_imagens(video_id)}


# -------------------------------------------------------------- imagens
def _ler_imagens(video_id: str) -> list:
    return _json(_dir(video_id) / "imagens.json", [])


def _gravar_imagens(video_id: str, lista: list):
    (_dir(video_id, True) / "imagens.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")


def listar_imagens(video_id: str) -> list:
    return [{**i, "url": f"/midia/mapas/{video_id}/{i['arquivo']}"} for i in _ler_imagens(video_id)]


def decodificar_dataurl(dataurl: str) -> tuple:
    m = re.match(r"^data:([\w/+.-]+);base64,(.+)$", dataurl or "", re.S)
    if not m:
        raise ValueError("Arquivo invalido.")
    dados = base64.b64decode(m.group(2))
    if len(dados) > LIMITE_IMAGEM:
        raise ValueError("A imagem passa de 15 MB.")
    return m.group(1), dados


def salvar_imagem(video_id: str, nome: str, dataurl: str, passos: list = None) -> dict:
    mime, dados = decodificar_dataurl(dataurl)
    if mime not in MIME_EXT:
        raise ValueError("Use PNG, JPG, WEBP ou GIF.")
    d = _dir(video_id, True)
    img_id = uuid.uuid4().hex[:8]
    arquivo = f"img_{img_id}.{MIME_EXT[mime]}"
    (d / arquivo).write_bytes(dados)
    lista = _ler_imagens(video_id)
    item = {"id": img_id, "nome": re.sub(r"[^\w .()-]", "", nome or "imagem")[:60] or "imagem", "arquivo": arquivo,
            "ativa": not lista, "passos": passos or []}
    lista.append(item)
    _gravar_imagens(video_id, lista)
    return item


def _achar(lista: list, img_id: str) -> dict:
    img = next((i for i in lista if i["id"] == img_id), None)
    if not img:
        raise ValueError("Imagem nao encontrada.")
    return img


def salvar_passos(video_id: str, img_id: str, passos: list) -> list:
    limpos = []
    for p in (passos or [])[:500]:
        try:
            x, y, w, h = (max(0.0, min(1.0, float(p[k]))) for k in ("x", "y", "w", "h"))
        except (KeyError, TypeError, ValueError):
            continue
        if w > 0.005 and h > 0.005:
            limpos.append({"x": x, "y": y, "w": min(w, 1 - x), "h": min(h, 1 - y)})
    lista = _ler_imagens(video_id)
    _achar(lista, img_id)["passos"] = limpos
    _gravar_imagens(video_id, lista)
    return limpos


def ativar_imagem(video_id: str, img_id) -> None:
    lista = _ler_imagens(video_id)
    if img_id:
        _achar(lista, img_id)
    for i in lista:
        i["ativa"] = bool(img_id) and i["id"] == img_id
    _gravar_imagens(video_id, lista)


def excluir_imagem(video_id: str, img_id: str) -> None:
    lista = _ler_imagens(video_id)
    img = _achar(lista, img_id)
    try:
        (_dir(video_id) / img["arquivo"]).unlink()
    except OSError:
        pass
    lista = [i for i in lista if i["id"] != img_id]
    if lista and not any(i["ativa"] for i in lista) and img.get("ativa"):
        lista[0]["ativa"] = True
    _gravar_imagens(video_id, lista)


def caminho_imagem(video_id: str, arquivo: str):
    d = _dir(video_id).resolve()
    alvo = (d / arquivo).resolve()
    if d not in alvo.parents or alvo.suffix.lower().lstrip(".") not in set(MIME_EXT.values()) or not alvo.is_file():
        return None
    return alvo


# ------------------------------------------- deteccao de regioes (Gemini)
def _parse_regioes(texto: str, n: int) -> list:
    """Gemini devolve box_2d = [ymin, xmin, ymax, xmax] em 0..1000. Converte para fracoes, na ordem dos passos."""
    m = re.search(r"\[[\s\S]*\]", re.sub(r"```(?:json)?", "", texto or ""))
    itens = json.loads(m.group(0)) if m else []
    por_indice = {}
    for it in itens:
        try:
            y0, x0, y1, x1 = (max(0, min(1000, float(v))) / 1000 for v in it["box_2d"])
            por_indice[int(it["indice"])] = {"x": x0, "y": y0, "w": max(0.01, x1 - x0), "h": max(0.01, y1 - y0)}
        except (KeyError, TypeError, ValueError):
            continue
    return [por_indice.get(i) for i in range(n)]


def detectar_regioes_gemini(video_id: str, img_id: str, titulos: list) -> list:
    import os
    chave = GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY")
    if not chave:
        raise ValueError("Defina GEMINI_API_KEY para usar a detecção automática (ou marque as regiões à mão).")
    img = _achar(_ler_imagens(video_id), img_id)
    arquivo = _dir(video_id) / img["arquivo"]
    mime = {v: k for k, v in MIME_EXT.items()}[arquivo.suffix.lower().lstrip(".")]
    lista = "\n".join(f"{i}: {t}" for i, t in enumerate(titulos))
    prompt = ("Esta imagem e um mapa mental. Para cada item numerado abaixo, localize na imagem o retangulo que contem "
              "o texto/caixa desse item. Responda SOMENTE com JSON no formato "
              '[{"indice": 0, "box_2d": [ymin, xmin, ymax, xmax]}] com coordenadas de 0 a 1000. '
              "Omita os itens que nao encontrar.\n" + lista)
    from google import genai
    from google.genai import types
    cliente = genai.Client(api_key=chave)
    r = cliente.models.generate_content(model="gemini-2.5-flash", contents=[
        types.Part.from_bytes(data=arquivo.read_bytes(), mime_type=mime), prompt])
    regioes = _parse_regioes(r.text, len(titulos))
    achadas = [x for x in regioes if x]
    if not achadas:
        raise ValueError("A IA nao encontrou os itens na imagem. Marque as regioes manualmente.")
    # itens nao encontrados herdam a regiao do anterior (a animacao nao some)
    ultimo = achadas[0]
    final = []
    for x in regioes:
        ultimo = x or ultimo
        final.append(ultimo)
    return salvar_passos(video_id, img_id, final)
