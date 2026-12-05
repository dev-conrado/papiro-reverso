"""
Questoes da aula para os pop-ups durante o video.

Fontes (sem inventar nada):
  * questoes REAIS de prova que vem no texto da aula do TEC ("Veja como foi cobrado"), com banca, ano, cargo,
    gabarito e comentario do professor. Cada uma aparece logo depois do trecho da aula onde ela estava;
  * questoes geradas pela IA (quando voce rodou a analise com Ollama/Gemini).
Respostas ficam em respostas_questoes.json (acertos por aula).
"""
import json
import os
import re
from collections import Counter
import banco
import ia_estudo
import mapa_mental
from chunker import tokens
from config import BASE_DIR
from tec_lesson_parser import sem_acento

ARQ_RESPOSTAS = BASE_DIR / "respostas_questoes.json"
BANCAS = {"CEBRASPE": ("cebraspe", "cespe"), "FGV": ("fgv",), "FCC": ("fcc",), "VUNESP": ("vunesp",)}


def _banca_chave(texto: str):
    t = sem_acento((texto or "").lower())
    return next((k for k, ps in BANCAS.items() if any(p in t for p in ps)), None)


def _preordem(no, nivel=0, acc=None):
    acc = [] if acc is None else acc
    acc.append((no, nivel))
    for f in no.get("filhos") or []:
        _preordem(f, nivel + 1, acc)
    return acc


def _fim(pre, i, duracao):
    nivel = pre[i][1]
    for j in range(i + 1, len(pre)):
        if pre[j][1] <= nivel:
            return pre[j][0].get("timestamp", duracao)
    return duracao


def _tempos(questoes: list, mapa: dict) -> list:
    """Define 'apos_s' (em que segundo a questao aparece): fim do trecho da aula a que ela se refere."""
    duracao = float(mapa.get("duracao") or 0) or 600.0
    pre = _preordem(mapa["arvore"])
    tem_mapa = mapa["fonte"]["estrutura"] != "padrao" and len(pre) > 1
    if not tem_mapa:
        return [min(duracao - 3, max(10, duracao * (i + 1) / (len(questoes) + 1))) for i in range(len(questoes))]
    topicos = mapa["arvore"].get("filhos") or []
    while len(topicos) == 1 and topicos[0].get("filhos"):
        topicos = topicos[0]["filhos"]
    docs = []
    for n in topicos:
        txt = " ".join(x[0]["titulo"] + " " + x[0].get("descricao", "") for x in _preordem(n))
        docs.append(Counter(tokens(txt)))
    vet, vecs = mapa_mental._vetorizar(docs) if docs else (None, [])
    saida = []
    for q in questoes:
        alvo = None
        sec = sem_acento((q.get("secao") or "").lower()).strip()
        if sec:
            for i, (n, _) in enumerate(pre):
                if sem_acento(n["titulo"].lower()).strip() == sec:
                    alvo = i
                    break
        if alvo is None and docs:
            consulta = vet(Counter(tokens(q["enunciado"] + " " + " ".join(q["alternativas"].values()))))
            pont = [sum(w * v.get(t, 0.0) for t, w in consulta.items()) for v in vecs]
            if pont and max(pont) >= 0.03:
                alvo = next(i for i, (n, _) in enumerate(pre) if n is topicos[pont.index(max(pont))])
        saida.append(None if alvo is None else _fim(pre, alvo, duracao))
    # nao casadas: espalha pelo restante da aula
    livres = [i for i, t in enumerate(saida) if t is None]
    for k, i in enumerate(livres):
        saida[i] = duracao * (k + 1) / (len(livres) + 1)
    return [int(max(5, min(t - 1, duracao - 3))) for t in saida]


def _de_tec(q: dict) -> dict:
    alts = q.get("alternativas") or {}
    return {"id": f"tec-{q['id_tec']}", "origem": "tec", "banca": q.get("banca", ""), "ano": q.get("ano", ""), "cargo": q.get("cargo", ""),
            "enunciado": q.get("enunciado", ""), "alternativas": alts, "gabarito": (q.get("gabarito") or "").upper(),
            "comentario": q.get("comentario", ""), "comentarios": {}, "secao": q.get("secao", "")}


def _de_ia(q: dict, i: int, banca: str) -> dict:
    return {"id": f"ia-{i}", "origem": "ia", "banca": banca or "", "ano": "", "cargo": "", "enunciado": q.get("enunciado", ""),
            "alternativas": q.get("alternativas") or {}, "gabarito": str(q.get("gabarito", "")).upper(), "comentario": "",
            "comentarios": q.get("comentarios") or {}, "secao": "", "apos_s": q.get("apos_s")}


def listar(video_id: str, banca: str = "", titulo: str = None) -> dict:
    mapa = mapa_mental.montar_mapa(video_id, titulo)
    aula = banco.aula_por_youtube(video_id)
    tec = banco.obter_tec_da_aula(aula["id"]) if aula else None
    ia = mapa_mental.carregar_mapa_ia(video_id) or {}
    qs = [_de_tec(q) for q in ((tec or {}).get("questoes") or []) if q.get("enunciado") and q.get("alternativas") and q.get("gabarito")]
    qs += [_de_ia(q, i, ia.get("banca")) for i, q in enumerate(ia.get("questoes") or [], 1)
           if q.get("enunciado") and q.get("alternativas") and q.get("gabarito")]
    est = ia_estudo.carregar(video_id) or {}
    for i, q in enumerate(est.get("questoes") or [], 1):                      # geradas pelo Professor IA a partir da transcricao
        qs.append({"id": f"ia2-{i}", "origem": "ia", "banca": ia_estudo.nome_banca(est.get("banca", "")), "ano": "", "cargo": "",
                   "enunciado": q["enunciado"], "alternativas": q["alternativas"], "gabarito": q["gabarito"], "comentario": "",
                   "comentarios": q.get("comentarios") or {}, "secao": "", "apos_s": q["apos_s"]})
    tempos = _tempos([q for q in qs if q.get("apos_s") is None], mapa) if qs else []
    it = iter(tempos)
    pref = _banca_chave(banca)
    for q in qs:
        if q.get("apos_s") is None:
            q["apos_s"] = next(it)
        q["da_banca"] = bool(pref and _banca_chave(q["banca"]) == pref)
    qs.sort(key=lambda q: q["apos_s"])
    ultimo = -1
    for q in qs:                                            # tempos distintos: o pop-up mostra uma por vez
        q["apos_s"] = max(q["apos_s"], ultimo + 1)
        ultimo = q["apos_s"]
    return {"questoes": qs, "resumo": resumo(video_id, [q["id"] for q in qs])}


# ------------------------------------------------------------------ respostas
def _ler() -> dict:
    try:
        return json.loads(ARQ_RESPOSTAS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def registrar(video_id: str, qid: str, letra: str, certo: bool) -> dict:
    if not re.match(r"^[A-Za-z0-9_-]{6,20}$", video_id or "") or not re.match(r"^[\w-]{1,40}$", qid or ""):
        raise ValueError("Identificador inválido.")
    dados = _ler()
    r = dados.setdefault(video_id, {}).setdefault(qid, {"tentativas": 0})
    r.update({"letra": str(letra)[:3], "certo": bool(certo), "tentativas": r["tentativas"] + 1})
    tmp = ARQ_RESPOSTAS.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARQ_RESPOSTAS)
    return resumo(video_id)


def resumo(video_id: str, ids: list = None) -> dict:
    r = _ler().get(video_id, {})
    if ids is not None:
        r = {k: v for k, v in r.items() if k in ids}
    return {"respondidas": len(r), "acertos": sum(1 for v in r.values() if v.get("certo")), "respostas": {k: v["letra"] for k, v in r.items()}}
