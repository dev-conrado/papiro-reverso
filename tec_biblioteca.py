"""
Organiza os arquivos de cada conta e liga tudo ao indice:

  contas/<login>/entrada/*.html|png|pdf   --(sincronizar)-->   contas/<login>/aulas/<id>_<titulo>/aula.html|png|pdf

  - o HTML do SingleFile traz o id da aula (comentario 'url:' no topo) e tambem o indice lateral,
    entao cada HTML importado ja ATUALIZA o indice;
  - PNG/PDF com o mesmo nome-base do HTML acompanham o HTML; sem HTML, tenta casar pelo titulo;
  - o texto da aula e importado para o banco (para a transcricao/analise) e ligado ao video.
"""
import re
import shutil
from pathlib import Path
import banco
import ingestor
import tec_contas
import tec_indice
from tec_lesson_parser import parse_aula_tec, sem_acento

EXT_IMG = {".png", ".jpg", ".jpeg", ".webp"}


def slug(titulo: str, n: int = 50) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", sem_acento(titulo.lower())).strip("_")
    return s[:n] or "aula"


def pasta_da_aula(conta: str, assunto_id: int, titulo: str) -> Path:
    d = tec_contas.preparar_pastas(conta) / "aulas" / f"{assunto_id}_{slug(titulo)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _titulo_do_no(aid: int, fallback: str = "") -> str:
    n = banco.indice_no(f"a{aid}")
    return n["titulo"] if n else fallback


def _casar_por_titulo(nome: str):
    titulo = ingestor.titulo_do_arquivo(nome.replace("_", " "))
    melhor = max(((ingestor.pontuar_titulos(titulo, n["titulo"]), n) for n in banco.indice_listar() if n["folha"]),
                 key=lambda x: x[0], default=(0, None))
    return melhor[1]["assunto_id"] if melhor[0] >= 0.8 else None


def _mover(origem: Path, destino: Path):
    if destino.exists():
        destino.unlink()
    shutil.move(str(origem), str(destino))


def processar_entrada(conta: str) -> list:
    entrada = tec_contas.preparar_pastas(conta) / "entrada"
    grupos = {}
    for f in sorted(entrada.iterdir()):
        if f.is_file() and f.suffix.lower() in ({".html", ".htm", ".pdf"} | EXT_IMG):
            grupos.setdefault(f.stem.lower(), []).append(f)
    log = []
    for stem, arqs in grupos.items():
        html = next((a for a in arqs if a.suffix.lower() in (".html", ".htm")), None)
        aid, info = None, {}
        if html:
            texto = html.read_text(encoding="utf-8", errors="ignore")
            try:
                info = tec_indice.importar_indice_html(texto)      # atualiza o indice com o que a pagina mostra
            except ValueError:
                pass
            aid = tec_indice.assunto_id_da_pagina(texto)
        aid = aid or _casar_por_titulo(arqs[0].name)
        if not aid:
            log.append({"arquivos": [a.name for a in arqs], "erro": "Nao descobri a qual aula pertence "
                        "(salve com o SingleFile para vir com o id, ou use o titulo da aula no nome)."})
            continue
        titulo = _titulo_do_no(aid, ingestor.titulo_do_arquivo(arqs[0].name))
        destino = pasta_da_aula(conta, aid, titulo)
        for a in arqs:
            ext = a.suffix.lower()
            nome = "aula.html" if ext in (".html", ".htm") else ("aula.pdf" if ext == ".pdf" else "aula" + ext)
            _mover(a, destino / nome)
        log.append({"assunto_id": aid, "titulo": titulo, "pasta": destino.name, "indice": info or None})
    return log


def _registrar_pasta(conta: str, d: Path) -> dict:
    m = re.match(r"^(\d+)_", d.name)
    if not m:
        return {}
    aid = int(m.group(1))
    chave = f"a{aid}"
    arquivos = {
        "html": "aula.html" if (d / "aula.html").exists() else None,
        "pdf": "aula.pdf" if (d / "aula.pdf").exists() else None,
        "png": next((x.name for x in sorted(d.glob("aula.*")) if x.suffix.lower() in EXT_IMG), None),
        "video_html": "videoaula.html" if (d / "videoaula.html").exists() else None,
    }
    resultado = {"assunto_id": aid, **{k: bool(v) for k, v in arquivos.items()}}
    texto_id = (banco.estado_get(chave, conta) or {}).get("texto_id")
    if arquivos["html"] and not texto_id:
        html = (d / "aula.html").read_text(encoding="utf-8", errors="ignore")
        if not banco.indice_no(chave):          # aula fora do indice: cria um no solto para ela aparecer
            dados = parse_aula_tec(html, titulo_fallback=d.name.split("_", 1)[-1])
            mid = tec_indice._materia_id(html) or 0
            banco.indice_upsert([{"chave": chave, "materia_id": mid, "assunto_id": aid, "parent": None,
                                  "titulo": dados["titulo"], "url": f"{tec_indice.BASE_SITE}/aulas/materias/{mid}/assuntos/{aid}",
                                  "ordem": 100000 + aid, "nivel": 0, "folha": True}])
        try:
            r = ingestor.importar_html(html, conta=conta, origem="conta", arquivo=f"{d.name}/aula.html",
                                       titulo=_titulo_do_no(aid) or None)
            texto_id = r["tec_id"]
            resultado["texto"] = {"caracteres": r["caracteres"], "questoes_reais": r["questoes_reais"]}
        except ValueError as e:
            resultado["texto"] = {"erro": str(e)}
    banco.estado_salvar(chave, conta, pasta=d.name, texto_id=texto_id, **arquivos)
    no = banco.indice_no(chave)
    if texto_id and no and no.get("youtube_id"):
        aula = banco.aula_por_youtube(no["youtube_id"])
        if aula:
            banco.vincular_tec(texto_id, aula["id"], "indice")
    return resultado


def sincronizar_conta(conta: str) -> dict:
    moved = processar_entrada(conta)
    aulas_dir = tec_contas.preparar_pastas(conta) / "aulas"
    registradas = [r for r in (_registrar_pasta(conta, d) for d in sorted(aulas_dir.iterdir()) if d.is_dir()) if r]
    return {"entrada": moved, "aulas": registradas, "contagem": tec_indice.contagem(conta)}
