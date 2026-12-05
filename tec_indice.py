"""
Indice do TEC Concursos ("Teoria - Indice", a arvore ao lado da aula).

O indice e lido do proprio HTML salvo (SingleFile) ou capturado pelo robo, e vai sendo COMPLETADO:
cada importacao so acrescenta/atualiza nos, nunca apaga. Pastas que o site carrega sob demanda
(ex.: Verbo, Pronomes) entram assim que uma pagina com elas expandidas for importada.

Chaves: aula = 'a<assunto_id>' ; pasta = 'd<hash curto do caminho>'  (seguras para URL)
"""
import re
from bs4 import BeautifulSoup
import banco
from tec_lesson_parser import sem_acento

BASE_SITE = "https://www.tecconcursos.com.br"


def extrair_youtube_id(url: str):
    if not url:
        return None
    m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    return url if re.fullmatch(r"[A-Za-z0-9_-]{11}", url.strip()) else None


def assunto_id_da_pagina(html: str):
    """ID da aula aberta na pagina: comentario do SingleFile, links das abas ou canonical."""
    m = re.search(r"url:\s*https?://[^\s]*?/aulas/materias/\d+/assuntos/(\d+)", html[:3000])
    if m:
        return int(m.group(1))
    m = re.search(r"/aulas/materias/\d+/assuntos/(\d+)\?(?:materia=\d+|exercicio=1|videoaulas)", html)
    return int(m.group(1)) if m else None


def _materia_id(html: str):
    m = re.search(r"url:\s*https?://[^\s]*?/aulas/materias/(\d+)", html[:3000]) or \
        re.search(r"/aulas/materias/(\d+)/assuntos/", html)
    return int(m.group(1)) if m else None


def _titulo_no(div) -> str:
    a = div.find("a")
    if a and a.get_text(strip=True):
        return a.get_text(" ", strip=True)
    for sp in div.find_all("span"):
        if "icone-arvore" in (sp.get("class") or []):
            continue
        t = sp.get_text(" ", strip=True)
        if t:
            return t
    return div.get_text(" ", strip=True)


def parse_indice_html(html: str) -> dict:
    # lxml: o HTML do SingleFile omite tags de fechamento (</li>) e o parser padrao perderia a hierarquia
    soup = BeautifulSoup(html, "lxml")
    raiz = soup.select_one(".indice-assuntos")
    if raiz is None or raiz.find("ul") is None:
        raise ValueError("Indice (Teoria - Indice) nao encontrado nesta pagina.")
    mid = _materia_id(html)
    if mid is None:
        raise ValueError("Nao consegui descobrir o id da materia (URL /aulas/materias/<id>).")
    materia = re.sub(r"\s*\(.*?\)\s*$", "", soup.title.get_text(strip=True)) if soup.title else ""

    nos, contador = [], [0]

    def andar(ul, parent, nivel, trilha):
        for li in ul.find_all("li", recursive=False):
            div = li.find("div", class_="assunto", recursive=False)
            if div is None:
                continue
            titulo = _titulo_no(div)
            if not titulo:
                continue
            a = div.find("a", href=True)
            m = re.search(r"/assuntos/(\d+)", a["href"]) if a else None
            caminho = trilha + [sem_acento(titulo.lower())]
            if m:
                aid = int(m.group(1))
                chave = f"a{aid}"
                url = f"{BASE_SITE}/aulas/materias/{mid}/assuntos/{aid}"
            else:
                aid, url = None, None
                chave = "d" + banco.sha(mid, "/".join(caminho))[:10]
            sub = li.find("ul", recursive=False)
            contador[0] += 1
            nos.append({"chave": chave, "materia_id": mid, "assunto_id": aid, "parent": parent,
                        "titulo": titulo, "url": url, "ordem": contador[0], "nivel": nivel,
                        "folha": bool(m)})
            if sub is not None:
                andar(sub, chave, nivel + 1, caminho)

    andar(raiz.find("ul"), None, 0, [])
    return {"materia_id": mid, "materia": materia, "nos": nos, "assunto_atual": assunto_id_da_pagina(html)}


def importar_indice_html(html: str) -> dict:
    r = parse_indice_html(html)
    novos = banco.indice_upsert(r["nos"])
    return {"materia_id": r["materia_id"], "materia": r["materia"], "nos": len(r["nos"]), "novos": novos,
            "aulas": sum(1 for n in r["nos"] if n["folha"])}


def arvore(conta: str = None, materia_id: int = None) -> list:
    """Arvore aninhada com o status de cada aula para a conta informada."""
    estados = {e["chave"]: e for e in banco.estado_listar(conta)} if conta else {}
    por_chave, raizes = {}, []
    for n in banco.indice_listar(materia_id):
        e = estados.get(n["chave"]) or {}
        n["filhos"] = []
        n["tem_html"] = bool(e.get("html"))
        n["tem_png"] = bool(e.get("png"))
        n["tem_pdf"] = bool(e.get("pdf"))
        n["tem_video"] = bool(n.get("youtube_id") or n.get("video_url"))
        por_chave[n["chave"]] = n
    for n in por_chave.values():
        pai = por_chave.get(n["parent"]) if n["parent"] else None
        (pai["filhos"] if pai else raizes).append(n)
    return raizes


def contagem(conta: str = None) -> dict:
    nos = [n for n in banco.indice_listar() if n["folha"]]
    estados = {e["chave"]: e for e in banco.estado_listar(conta)} if conta else {}
    return {"aulas": len(nos), "baixadas": sum(1 for n in nos if (estados.get(n["chave"]) or {}).get("html"))}


def detalhes(chave: str, conta: str = None) -> dict:
    n = banco.indice_no(chave)
    if not n:
        return None
    e = (banco.estado_get(chave, conta) if conta else None) or {}
    yt, aula, texto = n.get("youtube_id"), None, None
    if e.get("texto_id"):
        texto = banco.obter_tec(e["texto_id"])
        if texto and texto.get("aula_id"):
            aula = next((a for a in banco.listar_aulas() if a["id"] == texto["aula_id"]), None)
            yt = yt or (aula or {}).get("youtube_id")
    if yt and not aula:
        aula = banco.aula_por_youtube(yt)
    tr = banco.obter_transcricao(aula["id"]) if aula else None

    def url(nome):
        return f"/arquivos/{conta}/{e['pasta']}/{nome}" if nome and e.get("pasta") else None

    return {
        "chave": chave, "titulo": n["titulo"], "folha": bool(n["folha"]), "url_tec": n["url"],
        "youtube_id": yt, "video_url": n.get("video_url"),
        "html": url(e.get("html")), "png": url(e.get("png")), "pdf": url(e.get("pdf")),
        "video_html": url(e.get("video_html")),
        "texto_importado": bool(texto), "transcrita": bool(tr), "aula_registrada": bool(aula),
    }


def definir_video(chave: str, url: str) -> dict:
    yt = extrair_youtube_id(url)
    if not yt and not url.startswith("http"):
        raise ValueError("Cole o link do YouTube (ou do video) da aula.")
    n = banco.indice_no(chave)
    if not n:
        raise ValueError("Item do indice nao encontrado.")
    banco.indice_definir_video(chave, url, yt)
    if yt:
        aula_id = banco.garantir_aula(yt, n["titulo"])
        for e in banco.estado_listar():
            if e["chave"] == chave and e.get("texto_id"):
                banco.vincular_tec(e["texto_id"], aula_id, "indice")
    return {"youtube_id": yt}
