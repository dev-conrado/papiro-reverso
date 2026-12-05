"""
Banco de dados local (SQLite) do Papiro Reverso.

Relaciona, para cada aula:
  - o video do YouTube (youtube_id)
  - a transcricao com timestamps (segmentos)
  - o texto da aula do TEC Concursos (importado do HTML / imagem)
  - o cache das analises da IA (por bloco e final)

Senhas NUNCA ficam aqui (ver tec_contas.py, que usa o cofre do Windows).
"""
import json
import time
import sqlite3
import hashlib
from contextlib import contextmanager
from config import BASE_DIR

ARQUIVO_DB = BASE_DIR / "papiro.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS aulas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    youtube_id  TEXT UNIQUE,
    titulo      TEXT NOT NULL,
    canal       TEXT,
    duracao     REAL,
    criado_em   REAL
);
CREATE TABLE IF NOT EXISTS transcricoes (
    aula_id     INTEGER PRIMARY KEY REFERENCES aulas(id),
    origem      TEXT,
    modelo      TEXT,
    segmentos   TEXT,
    texto       TEXT,
    correcoes   TEXT,
    hash        TEXT,
    criado_em   REAL
);
CREATE TABLE IF NOT EXISTS tec_textos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    hash        TEXT UNIQUE,
    conta       TEXT,
    titulo      TEXT,
    materia     TEXT,
    origem      TEXT,
    arquivo     TEXT,
    secoes      TEXT,
    questoes    TEXT,
    glossario   TEXT,
    resumo      TEXT,
    texto       TEXT,
    aula_id     INTEGER REFERENCES aulas(id),
    vinculo     TEXT,
    criado_em   REAL
);
CREATE TABLE IF NOT EXISTS tec_indice (
    chave       TEXT PRIMARY KEY,
    materia_id  INTEGER,
    assunto_id  INTEGER,
    parent      TEXT,
    titulo      TEXT NOT NULL,
    url         TEXT,
    ordem       INTEGER,
    nivel       INTEGER,
    folha       INTEGER,
    video_url   TEXT,
    youtube_id  TEXT,
    visto_em    REAL
);
CREATE TABLE IF NOT EXISTS tec_indice_estado (
    chave       TEXT,
    conta       TEXT,
    pasta       TEXT,
    html        TEXT,
    png         TEXT,
    pdf         TEXT,
    video_html  TEXT,
    texto_id    INTEGER,
    baixado_em  REAL,
    PRIMARY KEY (chave, conta)
);
CREATE TABLE IF NOT EXISTS cache_ia (
    chave       TEXT PRIMARY KEY,
    tipo        TEXT,
    aula_id     INTEGER,
    json        TEXT,
    criado_em   REAL
);
"""


def sha(*partes) -> str:
    h = hashlib.sha256()
    for p in partes:
        h.update(str(p).encode("utf-8", "ignore"))
        h.update(b"\x1f")
    return h.hexdigest()


@contextmanager
def conexao():
    con = sqlite3.connect(str(ARQUIVO_DB), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _row(r):
    return dict(r) if r is not None else None


# ---------------------------------------------------------------- aulas
def garantir_aula(youtube_id: str, titulo: str, canal: str = None, duracao: float = None) -> int:
    with conexao() as con:
        r = con.execute("SELECT id FROM aulas WHERE youtube_id=?", (youtube_id,)).fetchone()
        if r:
            con.execute("UPDATE aulas SET titulo=?, canal=COALESCE(?,canal), duracao=COALESCE(?,duracao) WHERE id=?",
                        (titulo, canal, duracao, r["id"]))
            return r["id"]
        cur = con.execute("INSERT INTO aulas (youtube_id, titulo, canal, duracao, criado_em) VALUES (?,?,?,?,?)",
                          (youtube_id, titulo, canal, duracao, time.time()))
        return cur.lastrowid


def aula_por_youtube(youtube_id: str):
    with conexao() as con:
        return _row(con.execute("SELECT * FROM aulas WHERE youtube_id=?", (youtube_id,)).fetchone())


def listar_aulas():
    with conexao() as con:
        return [dict(r) for r in con.execute("SELECT * FROM aulas ORDER BY id")]


# ---------------------------------------------------------- transcricao
def salvar_transcricao(aula_id: int, segmentos: list, origem: str, modelo: str, correcoes: list = None):
    texto = " ".join(s["texto"] for s in segmentos).strip()
    with conexao() as con:
        con.execute(
            """INSERT INTO transcricoes (aula_id, origem, modelo, segmentos, texto, correcoes, hash, criado_em)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(aula_id) DO UPDATE SET origem=excluded.origem, modelo=excluded.modelo,
                 segmentos=excluded.segmentos, texto=excluded.texto, correcoes=excluded.correcoes,
                 hash=excluded.hash, criado_em=excluded.criado_em""",
            (aula_id, origem, modelo, json.dumps(segmentos, ensure_ascii=False), texto,
             json.dumps(correcoes or [], ensure_ascii=False), sha(texto), time.time()))


def obter_transcricao(aula_id: int):
    with conexao() as con:
        r = con.execute("SELECT * FROM transcricoes WHERE aula_id=?", (aula_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["segmentos"] = json.loads(d["segmentos"] or "[]")
    d["correcoes"] = json.loads(d["correcoes"] or "[]")
    return d


# ------------------------------------------------------------ TEC texto
def salvar_tec(dados: dict, conta: str, origem: str, arquivo: str = None):
    """Salva (ou reaproveita, se o mesmo conteudo ja existir) uma aula do TEC. Retorna (id, novo?)."""
    h = sha(dados["texto"])
    with conexao() as con:
        r = con.execute("SELECT id FROM tec_textos WHERE hash=?", (h,)).fetchone()
        if r:
            return r["id"], False
        cur = con.execute(
            """INSERT INTO tec_textos (hash, conta, titulo, materia, origem, arquivo, secoes, questoes,
                                       glossario, resumo, texto, criado_em)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (h, conta, dados.get("titulo"), dados.get("materia"), origem, arquivo,
             json.dumps(dados.get("secoes", []), ensure_ascii=False),
             json.dumps(dados.get("questoes", []), ensure_ascii=False),
             json.dumps(dados.get("glossario", []), ensure_ascii=False),
             dados.get("resumo", ""), dados["texto"], time.time()))
        return cur.lastrowid, True


def _tec_decodificar(r):
    if not r:
        return None
    d = dict(r)
    for k in ("secoes", "questoes", "glossario"):
        d[k] = json.loads(d[k] or "[]")
    return d


def obter_tec(tec_id: int):
    with conexao() as con:
        return _tec_decodificar(con.execute("SELECT * FROM tec_textos WHERE id=?", (tec_id,)).fetchone())


def obter_tec_da_aula(aula_id: int):
    with conexao() as con:
        return _tec_decodificar(con.execute(
            "SELECT * FROM tec_textos WHERE aula_id=? ORDER BY id DESC LIMIT 1", (aula_id,)).fetchone())


def listar_tec(pendentes: bool = False):
    sql = "SELECT id, titulo, materia, conta, origem, arquivo, aula_id, vinculo, criado_em FROM tec_textos"
    if pendentes:
        sql += " WHERE aula_id IS NULL"
    with conexao() as con:
        return [dict(r) for r in con.execute(sql + " ORDER BY id DESC")]


def vincular_tec(tec_id: int, aula_id: int, como: str = "manual"):
    with conexao() as con:
        con.execute("UPDATE tec_textos SET aula_id=?, vinculo=? WHERE id=?", (aula_id, como, tec_id))


# ------------------------------------------------------------ cache IA
def cache_get(chave: str):
    with conexao() as con:
        r = con.execute("SELECT json FROM cache_ia WHERE chave=?", (chave,)).fetchone()
    return json.loads(r["json"]) if r else None


def cache_set(chave: str, tipo: str, aula_id: int, valor):
    with conexao() as con:
        con.execute(
            """INSERT INTO cache_ia (chave, tipo, aula_id, json, criado_em) VALUES (?,?,?,?,?)
               ON CONFLICT(chave) DO UPDATE SET json=excluded.json, criado_em=excluded.criado_em""",
            (chave, tipo, aula_id, json.dumps(valor, ensure_ascii=False), time.time()))


def cache_limpar_aula(aula_id: int):
    with conexao() as con:
        con.execute("DELETE FROM cache_ia WHERE aula_id=?", (aula_id,))


# ------------------------------------------------------------ indice do TEC
def indice_upsert(nos: list) -> int:
    """Insere/atualiza nos do indice (nunca apaga). Retorna quantos eram novos."""
    novos = 0
    with conexao() as con:
        for n in nos:
            existe = con.execute("SELECT 1 FROM tec_indice WHERE chave=?", (n["chave"],)).fetchone()
            if existe:
                con.execute("""UPDATE tec_indice SET materia_id=?, assunto_id=?, parent=?, titulo=?, url=?,
                               ordem=?, nivel=?, folha=?, visto_em=? WHERE chave=?""",
                            (n["materia_id"], n["assunto_id"], n["parent"], n["titulo"], n["url"],
                             n["ordem"], n["nivel"], 1 if n["folha"] else 0, time.time(), n["chave"]))
            else:
                novos += 1
                con.execute("""INSERT INTO tec_indice (chave, materia_id, assunto_id, parent, titulo, url,
                               ordem, nivel, folha, visto_em) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                            (n["chave"], n["materia_id"], n["assunto_id"], n["parent"], n["titulo"], n["url"],
                             n["ordem"], n["nivel"], 1 if n["folha"] else 0, time.time()))
    return novos


def indice_listar(materia_id: int = None) -> list:
    sql = "SELECT * FROM tec_indice" + (" WHERE materia_id=?" if materia_id else "") + " ORDER BY materia_id, ordem"
    with conexao() as con:
        return [dict(r) for r in con.execute(sql, (materia_id,) if materia_id else ())]


def indice_no(chave: str):
    with conexao() as con:
        return _row(con.execute("SELECT * FROM tec_indice WHERE chave=?", (chave,)).fetchone())


def indice_definir_video(chave: str, video_url: str, youtube_id: str = None):
    with conexao() as con:
        con.execute("UPDATE tec_indice SET video_url=?, youtube_id=? WHERE chave=?", (video_url, youtube_id, chave))


def estado_get(chave: str, conta: str):
    with conexao() as con:
        return _row(con.execute("SELECT * FROM tec_indice_estado WHERE chave=? AND conta=?", (chave, conta)).fetchone())


def estado_listar(conta: str = None) -> list:
    with conexao() as con:
        if conta:
            return [dict(r) for r in con.execute("SELECT * FROM tec_indice_estado WHERE conta=?", (conta,))]
        return [dict(r) for r in con.execute("SELECT * FROM tec_indice_estado")]


def estado_salvar(chave: str, conta: str, **campos):
    """Cria/atualiza so os campos informados (pasta, html, png, pdf, video_html, texto_id)."""
    atual = estado_get(chave, conta) or {}
    dados = {k: atual.get(k) for k in ("pasta", "html", "png", "pdf", "video_html", "texto_id")}
    dados.update({k: v for k, v in campos.items() if k in dados})
    with conexao() as con:
        con.execute(
            """INSERT INTO tec_indice_estado (chave, conta, pasta, html, png, pdf, video_html, texto_id, baixado_em)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(chave, conta) DO UPDATE SET pasta=excluded.pasta, html=excluded.html, png=excluded.png,
                 pdf=excluded.pdf, video_html=excluded.video_html, texto_id=excluded.texto_id,
                 baixado_em=COALESCE(tec_indice_estado.baixado_em, excluded.baixado_em)""",
            (chave, conta, dados["pasta"], dados["html"], dados["png"], dados["pdf"], dados["video_html"],
             dados["texto_id"], time.time()))


def indice_pendentes(conta: str, limite: int = 1) -> list:
    """Proximas aulas (folhas, na ordem do indice) que esta conta ainda nao tem em HTML."""
    with conexao() as con:
        rows = con.execute(
            """SELECT i.* FROM tec_indice i
               LEFT JOIN tec_indice_estado e ON e.chave=i.chave AND e.conta=?
               WHERE i.folha=1 AND i.assunto_id IS NOT NULL AND (e.html IS NULL OR e.html='')
               ORDER BY i.materia_id, i.ordem LIMIT ?""", (conta, limite)).fetchall()
    return [dict(r) for r in rows]
