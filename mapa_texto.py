"""
MAPA MENTAL ESCRITO A MAO (arquivo de texto, um por video).

  mapas_texto/<titulo da aula> [<id do video>]/mapa.txt

O mapa aparece na plataforma e CRESCE conforme o video: cada no surge no tempo que voce escrever.
Salvou o arquivo no Bloco de Notas? A plataforma atualiza sozinha em ~2 segundos.

JEITO 1 - setas   [tempo] PAI > filho FILHO [tempo]
    0:10 Acentuação > filho Oxitona 1:20
    Acentuação > filho Paroxitona 2:00
    Acentuação > filho Proparoxitona 2:30
    Oxitona > filho Divisão silábica 4:00
  (a palavra "filho" e opcional; da para encadear:  A > B 1:00 > C 2:00)

JEITO 2 - recuos (cada nivel recuado e filho da linha de cima)
    0:10 Acentuação
      1:20 Oxitona
        4:00 Divisão silábica
      2:00 Paroxitona

EXTRAS depois de uma barra |   (explicacao)   e depois de !   (pegadinha)
    1:20 Oxitona | última sílaba é a tônica | ! Caju e Aracaju não levam acento

TEMPOS: 1:20  ou  1:02:30  ou  80s  ou  1m20s.   Linhas com # sao ignoradas.   Sem tempo = aparece junto com o pai.
"""
import re
import unicodedata
from pathlib import Path
from config import DIR_MAPAS_TEXTO

SEPARADOR = re.compile(r"\s*(?:>>|->|=>|→|>)\s*")
PALAVRA_FILHO = re.compile(r"^(?:filhos?|filhas?|sub|ramo)\b[:\s]*", re.I)
RE_HMS = re.compile(r"(?<![\w:])(\d{1,2}):(\d{2})(?::(\d{2}))?(?![\w:])")
RE_MS = re.compile(r"(?<![\w:])(\d+)\s*m(?:in)?\s*(?:(\d{1,2})\s*s?)?(?![\w])", re.I)
RE_S = re.compile(r"(?<![\w:])(\d+)\s*s(?:eg)?(?![\w])", re.I)
RE_PEG = re.compile(r"^(?:!|⚠|pegadinha\s*:)\s*", re.I)
MAX_NOS = 400


def _chave(nome: str) -> str:
    n = "".join(c for c in unicodedata.normalize("NFD", nome.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", n).strip()


def _tempo_em(m, tipo):
    g = m.groups()
    if tipo == "hms":
        return int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) if g[2] is not None else int(g[0]) * 60 + int(g[1])
    if tipo == "ms":
        return int(g[0]) * 60 + int(g[1] or 0)
    return int(g[0])


def separar_tempo(trecho: str) -> tuple:
    """Acha UM tempo no comeco ou no fim do trecho. Retorna (nome sem o tempo, segundos|None, erro|None)."""
    t = trecho.strip().strip("[]()@").strip()
    achados = []
    for rx, tipo in ((RE_HMS, "hms"), (RE_MS, "ms"), (RE_S, "s")):
        for m in rx.finditer(t):
            achados.append((m.start(), m.end(), _tempo_em(m, tipo)))
    achados = [a for a in achados if a[0] <= 1 or a[1] >= len(t) - 1]            # so no comeco ou no fim
    if not achados:
        return t, None, None
    ini, fim, seg = sorted(achados, key=lambda a: (a[0] > 1, -(a[1] - a[0])))[0]
    nome = (t[:ini] + " " + t[fim:]).strip(" -–—:@()[]")
    return re.sub(r"\s+", " ", nome), seg, None


class _No:
    __slots__ = ("id", "titulo", "descricao", "pegadinha", "tempo", "pai", "filhos", "linha")

    def __init__(self, i, titulo, linha):
        self.id, self.titulo, self.descricao, self.pegadinha = f"t{i}", titulo, "", ""
        self.tempo, self.pai, self.filhos, self.linha = None, None, [], linha


def interpretar(texto: str, titulo_aula: str = "Aula") -> dict:
    """Le o texto e devolve {arvore, avisos, nos, tem_tempo}. Nunca levanta erro: problemas viram avisos."""
    avisos, nos, por_nome, raizes, implicitos = [], [], {}, [], set()

    def aviso(linha, msg):
        avisos.append({"linha": linha, "msg": msg})

    def criar(nome, pai, linha):
        if len(nos) >= MAX_NOS:
            return None
        n = _No(len(nos) + 1, nome[:90], linha)
        n.pai = pai
        (pai.filhos if pai else raizes).append(n)
        nos.append(n)
        por_nome.setdefault(_chave(nome), []).append(n)
        return n

    def obter(nome, pai, linha, tempo, criar_se_falta=True):
        for f in (pai.filhos if pai else raizes):                      # mesmo pai + mesmo nome = o mesmo no
            if _chave(f.titulo) == _chave(nome):
                n = f
                break
        else:
            n = None
            if pai is not None:                                        # adota um pai "solto" criado antes sem querer
                for cand in por_nome.get(_chave(nome), []):
                    if cand in implicitos and cand.pai is None and cand is not pai:
                        raizes.remove(cand); cand.pai = pai; pai.filhos.append(cand); implicitos.discard(cand); n = cand
                        break
            if n is None:
                n = criar(nome, pai, linha) if criar_se_falta else None
        if n is not None and tempo is not None:
            if n.tempo is None:
                n.tempo = tempo
            elif n.tempo != tempo:
                aviso(linha, f"'{n.titulo}' ja tinha o tempo {_fmt(n.tempo)}; mantive esse e ignorei {_fmt(tempo)}.")
        return n

    pilha = []                                                         # (recuo, no) para o jeito 2
    for num, bruto in enumerate(texto.replace("\ufeff", "").splitlines(), 1):
        linha = bruto.replace("\t", "    ").rstrip()
        if not linha.strip() or linha.lstrip().startswith(("#", "//")):
            continue
        recuo = len(linha) - len(linha.lstrip(" "))
        campos = [c.strip() for c in re.sub(r"^[-*•]\s+", "", linha.strip()).split("|")]
        est, extras = campos[0], campos[1:]
        partes = [p for p in SEPARADOR.split(est)]
        ultimo = None
        if len(partes) > 1:                                            # ---- jeito 1: setas ----
            nome0, t0, _ = separar_tempo(partes[0])
            if not nome0:
                aviso(num, "Linha com seta mas sem o nome do pai; ignorei.")
                continue
            cand = por_nome.get(_chave(nome0))
            if cand:
                atual = cand[-1]
                if t0 is not None:
                    if atual.tempo is None:
                        atual.tempo = t0
                    elif atual.tempo != t0:
                        aviso(num, f"'{atual.titulo}' ja tinha o tempo {_fmt(atual.tempo)}; mantive esse.")
            else:
                atual = criar(nome0, None, num)
                if atual is None:
                    aviso(num, f"Limite de {MAX_NOS} itens atingido."); break
                atual.tempo = t0
                if t0 is None:
                    implicitos.add(atual)                              # pai citado antes de ser criado
            for parte in partes[1:]:
                parte = PALAVRA_FILHO.sub("", parte.strip())
                nome, t, _ = separar_tempo(parte)
                if not nome:
                    aviso(num, "Achei uma seta sem nome depois dela; ignorei.")
                    continue
                novo = obter(nome, atual, num, t)
                if novo is None:
                    aviso(num, f"Limite de {MAX_NOS} itens atingido."); break
                atual = novo
            ultimo = atual
            pilha = []
        else:                                                          # ---- jeito 2: recuos ----
            nome, t, _ = separar_tempo(est)
            if not nome:
                aviso(num, "Linha sem nome; ignorei.")
                continue
            while pilha and pilha[-1][0] >= recuo:
                pilha.pop()
            pai = pilha[-1][1] if pilha else None
            n = obter(nome, pai, num, t)
            if n is None:
                aviso(num, f"Limite de {MAX_NOS} itens atingido."); break
            pilha.append((recuo, n))
            ultimo = n
        for e in extras:                                               # explicacao e pegadinha
            if not e or ultimo is None:
                continue
            if RE_PEG.match(e):
                ultimo.pegadinha = RE_PEG.sub("", e).strip()
            else:
                ultimo.descricao = (ultimo.descricao + " " + e).strip()

    for n in implicitos:                                               # continuou solto: avisa
        if n.pai is None:
            aviso(n.linha, f"'{n.titulo}' foi citado como pai antes de existir; ficou como item principal. "
                           f"Declare antes, por exemplo:  Pai > filho {n.titulo}")
    # ---- monta a arvore unica ----
    if not nos:
        return {"arvore": None, "avisos": avisos, "nos": 0, "tem_tempo": False}
    tem_tempo = any(n.tempo is not None for n in nos)
    if len(raizes) == 1:
        raiz = raizes[0]
    else:
        raiz = _No(0, (titulo_aula or "Aula")[:90], 0)
        raiz.id, raiz.tempo = "t0", 0
        for r in raizes:
            r.pai = raiz
        raiz.filhos = list(raizes)
        if len(raizes) > 1:
            aviso(0, f"Ha {len(raizes)} itens principais; coloquei todos sob um item com o titulo da aula.")
    # tempos: sem tempo = junto com o pai; filho nunca antes do pai
    def propagar(n, minimo):
        if n.tempo is None:
            n.tempo = minimo
        elif n.tempo < minimo:
            aviso(n.linha, f"'{n.titulo}' ({_fmt(n.tempo)}) esta antes do pai ({_fmt(minimo)}); ajustei para {_fmt(minimo)}.")
            n.tempo = minimo
        for f in n.filhos:
            propagar(f, n.tempo)
    if raiz.tempo is None:
        raiz.tempo = 0
    propagar(raiz, 0)

    def dic(n):
        return {"id": n.id, "titulo": n.titulo, "descricao": n.descricao, "pegadinha": n.pegadinha,
                "timestamp": int(n.tempo), "filhos": [dic(f) for f in n.filhos]}
    return {"arvore": dic(raiz), "avisos": sorted(avisos, key=lambda a: a["linha"]), "nos": len(nos), "tem_tempo": tem_tempo}


def _fmt(s) -> str:
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


# ------------------------------------------------------------------ arquivos
def _limpar(t: str, limite=50) -> str:
    t = re.sub(r'[\\/:*?"<>|\[\]]', " ", t or "")
    return (re.sub(r"\s+", " ", t).strip(" .")[:limite].strip() or "aula")


def pasta_do_video(video_id: str, titulo: str = None, criar: bool = False):
    """Pasta do video: qualquer pasta cujo nome termine com [id] (ou seja o proprio id)."""
    if not re.match(r"^[A-Za-z0-9_-]{6,20}$", video_id or ""):
        raise ValueError("Identificador de aula invalido.")
    for d in DIR_MAPAS_TEXTO.iterdir():
        if d.is_dir() and (d.name == video_id or d.name.endswith(f"[{video_id}]")):
            return d
    if not criar:
        return None
    d = DIR_MAPAS_TEXTO / f"{_limpar(titulo or video_id)} [{video_id}]"
    d.mkdir(parents=True, exist_ok=True)
    return d


def arquivo_do_video(video_id: str, titulo: str = None, criar_pasta: bool = False):
    d = pasta_do_video(video_id, titulo, criar_pasta)
    if d is None:
        return None
    padrao = next((f for f in d.iterdir() if f.is_file() and f.name.lower() == "mapa.txt"), None)
    if padrao:
        return padrao
    txts = [f for f in d.iterdir() if f.is_file() and f.suffix.lower() == ".txt"]
    return txts[0] if len(txts) == 1 else (d / "mapa.txt")


def ler_texto(caminho: Path) -> str:
    dados = caminho.read_bytes()
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", errors="replace")           # Bloco de Notas antigo salva em ANSI


def modelo_inicial(titulo: str) -> str:
    t = re.sub(r"[>|]", " ", titulo or "Aula").strip()
    return f"""# MAPA MENTAL EM TEXTO - {t}
# Edite este arquivo no Bloco de Notas e salve: o mapa na plataforma atualiza sozinho (em ~2 segundos).
#
# JEITO 1 - com setas:   [tempo] PAI > filho FILHO [tempo]
#     0:10 Acentuação > filho Oxitona 1:20
#     Acentuação > filho Paroxitona 2:00
#     Acentuação > filho Proparoxitona 2:30
#     Oxitona > filho Divisão silábica 4:00
#
# JEITO 2 - com recuos (espacos): cada linha recuada e filha da linha de cima
#     0:10 Acentuação
#       1:20 Oxitona
#         4:00 Divisão silábica
#       2:00 Paroxitona
#
# EXTRAS: depois de uma barra | vai a explicacao; depois de ! vai a pegadinha
#     1:20 Oxitona | última sílaba é a tônica | ! Caju e Aracaju não levam acento
#
# TEMPOS: 1:20  ou  1:02:30  ou  80s  ou  1m20s.      Sem tempo = aparece junto com o pai.
# Linhas que comecam com # sao ignoradas. Para usar um exemplo acima, apague o # do comeco.

0:00 {t}
"""


def carregar(video_id: str, titulo_aula: str = "Aula"):
    """Le o mapa.txt do video. Retorna None se nao existe pasta/arquivo."""
    arq = arquivo_do_video(video_id)
    if arq is None or not arq.exists():
        return None
    texto = ler_texto(arq)
    r = interpretar(texto, titulo_aula)
    r.update({"texto": texto, "arquivo": str(arq.relative_to(DIR_MAPAS_TEXTO).as_posix()), "versao": _versao_de(arq)})
    return r


def _versao_de(arq: Path) -> str:
    st = arq.stat()
    return f"{st.st_mtime_ns // 1_000_000}-{st.st_size}"           # muda quando o arquivo e salvo de novo


def versao(video_id: str) -> str:
    try:
        arq = arquivo_do_video(video_id)
        return _versao_de(arq) if arq and arq.exists() else "0"
    except (ValueError, OSError):
        return "0"
