"""
Le a AULA EM TEXTO do TEC Concursos (HTML salvo pelo SingleFile, ou copiado pelo navegador)
e devolve uma estrutura limpa: secoes, destaques, questoes reais com gabarito e glossario.

(O tec_parser.py antigo trata do CADERNO DE QUESTOES; este trata da AULA do professor.)
"""
import re
import unicodedata
from collections import Counter
from bs4 import BeautifulSoup, Tag, NavigableString, Comment

SELETORES_CAPITULO = [".conteudo-capitulo", ".assunto-teoria-conteudo", "article", "main"]


def _limpar(txt: str) -> str:
    txt = txt.replace("\xa0", " ")
    txt = re.sub(r"\s+", " ", txt)
    txt = re.sub(r"\s+([,.;:!?])", r"\1", txt)
    return txt.strip()


def _texto(tag: Tag) -> str:
    return _limpar(tag.get_text(""))


def _itens_lista(tag: Tag, nivel: int = 0) -> list:
    linhas = []
    for li in tag.find_all("li", recursive=False):
        proprio = _limpar("".join(
            c.get_text("") if isinstance(c, Tag) and c.name not in ("ul", "ol") else str(c)
            for c in li.children if not (isinstance(c, Tag) and c.name in ("ul", "ol"))))
        if proprio:
            linhas.append("  " * nivel + "- " + proprio)
        for sub in li.find_all(["ul", "ol"], recursive=False):
            linhas.extend(_itens_lista(sub, nivel + 1))
    return linhas


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _parse_questao(box: Tag):
    ps = [_texto(p) for p in box.find_all(["p", "div"]) if _texto(p)]
    if not ps:
        return None
    cab = next((p for p in ps if "QUESTÃO" in p.upper() or "QUESTAO" in p.upper()), "")
    m = re.search(r"QUEST[ÃA]O\s*#?\s*(\d+)\s*[-–]?\s*(.*)", cab, re.I)
    if not m:
        return None
    partes = [x.strip() for x in re.split(r"\s+-\s+", m.group(2)) if x.strip()]
    banca = partes[0] if partes else ""
    ano = next((x for x in partes[1:2] if x.isdigit()), "")
    cargo = " - ".join(partes[2:]) if len(partes) > 2 else ""

    enunciado, alternativas, comentario, gabarito = [], {}, [], ""
    fase = "enunciado"
    for p in ps:
        if p == cab:
            continue
        mg = re.match(r"GABAR\w*\s*:?\s*(?:LETRA\s*)?([A-E]|CERTO|ERRADO)\b", p, re.I)
        if mg:
            g = mg.group(1).upper()
            gabarito = gabarito or {"CERTO": "C", "ERRADO": "E"}.get(g, g)
            fase = "comentario"
            if fase == "comentario" and comentario:
                continue
            continue
        ma = re.match(r"^\(?([A-E])\)\s*(.+)$", p)
        if ma and fase == "enunciado":
            alternativas[ma.group(1)] = ma.group(2).strip()
            continue
        (enunciado if fase == "enunciado" else comentario).append(p)
    return {
        "id_tec": m.group(1), "banca": banca, "ano": ano, "cargo": cargo,
        "enunciado": " ".join(enunciado), "alternativas": alternativas,
        "gabarito": gabarito, "comentario": "\n".join(comentario),
    }


_PARASITAS = {"e", "o", "a", "de", "da", "do", "em", "um", "uma", "e o", "e a", "ou", "que", "se",
              "errada", "correta", "certo", "errado", "gabarito"}


def _termo_valido(t: str) -> bool:
    t = t.strip(" :.,;")
    if len(t) < 3 or t.lower() in _PARASITAS or re.search(r"GABAR|QUEST[ÃA]O|LETRA", t, re.I):
        return False
    if t.isupper() and len(t.split()) == 1:          # ERRADA, CORRETA...
        return False
    if re.search(r"[a-zà-ÿ][A-ZÀ-Ý]", t):             # meDIco, iBEro: ilustracao de pronuncia
        return False
    return True


def _glossario(chapter: Tag, secoes: list) -> list:
    cont = Counter()
    for st in chapter.find_all("strong"):
        t = _limpar(st.get_text(""))
        if 3 <= len(t) <= 40 and len(t.split()) <= 4 and not re.search(r"\d", t):
            cont[t.strip(" :.,;")] += 1
    texto = " ".join(s["texto"] for s in secoes)
    for q in re.findall(r"[“\"]([^”\"]{3,30})[”\"]", texto):
        if len(q.split()) <= 3:
            cont[q.strip()] += 1
    for s in secoes:
        if s["titulo"] and len(s["titulo"]) < 50:
            cont[s["titulo"]] += 2
    return [t for t, _ in cont.most_common(400) if _termo_valido(t)][:300]


def _titulo_pagina(soup: BeautifulSoup, fallback: str):
    bc = soup.select_one("[class*=breadcrumb]")
    if bc:
        itens = [i.get_text(" ", strip=True) for i in bc.find_all(["li", "a", "span"]) if i.get_text(strip=True)]
        if itens:
            return itens[-1]
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        return h1.get_text(" ", strip=True)
    return fallback


def _materia_pagina(soup: BeautifulSoup):
    bc = soup.select_one("[class*=breadcrumb]")
    if bc:
        itens = []
        for i in bc.find_all(["li", "a"]):
            t = i.get_text(" ", strip=True)
            if t and t not in itens:
                itens.append(t)
        if len(itens) >= 2 and itens[0].lower().startswith("mat"):
            return re.sub(r"\s*\(.*?\)\s*$", "", itens[1])
    t = soup.title.get_text(strip=True) if soup.title else ""
    return re.sub(r"\s*\(.*?\)\s*$", "", t)


BLOCOS = {"h1", "h2", "h3", "h4", "div", "section", "article", "p", "ul", "ol", "table", "blockquote"}


def _tem_bloco(tag: Tag) -> bool:
    return tag.find(["h1", "h2", "h3", "h4", "div", "ul", "ol", "table"]) is not None


def _processar_capitulo(cap: Tag):
    secoes = [{"titulo": "", "nivel": 0, "texto": "", "destaques": []}]
    questoes = []

    def add(linha):
        if linha:
            s = secoes[-1]
            s["texto"] += ("\n" if s["texto"] else "") + linha

    def bloco(ch):
        nome = ch.name
        if nome in ("h1", "h2", "h3", "h4"):
            t = _texto(ch)
            if t:
                secoes.append({"titulo": t, "nivel": int(nome[1]), "texto": "", "destaques": []})
        elif nome == "div" and "teoria-box" in (ch.get("class") or []):
            tb = ch.select_one(".teoria-box-texto") or ch
            bruto = _texto(tb)
            if re.search(r"QUEST[ÃA]O\s*#\d+", bruto, re.I):
                q = _parse_questao(tb)
                if q:
                    q["secao"] = secoes[-1]["titulo"]
                    questoes.append(q)
            elif bruto:
                secoes[-1]["destaques"].append(bruto)
        elif nome in ("ul", "ol"):
            for l in _itens_lista(ch):
                add(l)
        elif nome == "table":
            for tr in ch.find_all("tr"):
                add(" | ".join(_texto(td) for td in tr.find_all(["td", "th"])))
        elif _tem_bloco(ch):
            visitar(ch)
        else:
            add(_texto(ch))

    def visitar(no):
        buf = []

        def flush():
            t = _limpar("".join(buf))
            buf.clear()
            if t:
                add(t)

        for ch in no.children:
            if isinstance(ch, Comment):
                continue
            if isinstance(ch, NavigableString):
                buf.append(str(ch))
            elif isinstance(ch, Tag):
                if ch.name in BLOCOS:
                    flush()
                    bloco(ch)
                else:
                    buf.append(ch.get_text(""))
        flush()

    visitar(cap)
    return [s for s in secoes if s["texto"] or s["destaques"] or s["titulo"]], questoes


def parse_aula_tec(html: str, titulo_fallback: str = "") -> dict:
    soup = BeautifulSoup(html, "html.parser")
    titulo = _titulo_pagina(soup, titulo_fallback) or titulo_fallback
    materia = _materia_pagina(soup)
    for t in soup(["script", "style", "noscript", "svg", "template"]):
        t.decompose()

    caps = []
    for sel in SELETORES_CAPITULO:
        caps = [c for c in soup.select(sel) if len(c.get_text(strip=True)) > 200 or sel == ".conteudo-capitulo"]
        if caps:
            break
    if not caps:
        caps = [soup.body or soup]

    principal = max(caps, key=lambda c: len(c.get_text()))
    secoes, questoes = _processar_capitulo(principal)

    resumo = ""
    for c in caps:
        if c is principal:
            continue
        s2, _ = _processar_capitulo(c)
        resumo += "\n".join((x["titulo"] + "\n" if x["titulo"] else "") + x["texto"] for x in s2) + "\n"

    partes = []
    for s in secoes:
        if s["titulo"]:
            partes.append(f"## {s['titulo']}")
        if s["texto"]:
            partes.append(s["texto"])
        for d in s["destaques"]:
            partes.append(f"[DESTAQUE] {d}")
    texto = "\n".join(partes).strip()

    return {
        "titulo": titulo, "materia": materia, "secoes": secoes, "questoes": questoes,
        "glossario": _glossario(principal, secoes), "resumo": resumo.strip(), "texto": texto,
        "imagens_ignoradas": len(principal.find_all("img")),
    }
