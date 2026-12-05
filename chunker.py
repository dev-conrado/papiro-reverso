"""
Divide a transcricao em BLOCOS com marcacao de tempo e liga cada bloco aos trechos mais
parecidos da aula em texto do TEC Concursos (TF-IDF simples, sem dependencias extras).
"""
import math
import re
from collections import Counter
from tec_lesson_parser import sem_acento

STOP = set("""a o as os um uma uns umas de da do das dos em na no nas nos por para com sem sob sobre
e ou mas que se como mais menos muito muita ja nao sim ao aos aquele aquela isso isto esse essa
este esta ser sao foi era tem ter vai vou tambem entao assim aqui ali la entre ate quando onde
porque pois pelo pela pelos pelas seu sua seus suas meu minha voce voces gente vamos ver""".split())


def mmss(seg: float) -> str:
    seg = int(seg)
    return f"{seg // 60:02d}:{seg % 60:02d}"


def tokens(texto: str) -> list:
    return [t for t in re.findall(r"[a-z0-9]{3,}", sem_acento(texto.lower())) if t not in STOP]


def agrupar_linhas(segmentos: list, janela: float = 25.0) -> list:
    """Junta segmentos curtos em linhas de ~25s (cada linha ganha um [mm:ss])."""
    linhas, atual = [], None
    for s in segmentos:
        if atual is None:
            atual = {"t": s["inicio"], "fim": s["fim"], "texto": s["texto"]}
        elif s["fim"] - atual["t"] <= janela:
            atual["texto"] += " " + s["texto"]
            atual["fim"] = s["fim"]
        else:
            linhas.append(atual)
            atual = {"t": s["inicio"], "fim": s["fim"], "texto": s["texto"]}
    if atual:
        linhas.append(atual)
    return linhas


def montar_blocos(segmentos: list, alvo_chars: int = 5500, sobreposicao: int = 1) -> list:
    linhas = agrupar_linhas(segmentos)
    blocos, atual, tam = [], [], 0
    for l in linhas:
        custo = len(l["texto"]) + 8
        if atual and tam + custo > alvo_chars:
            blocos.append(atual)
            atual = atual[-sobreposicao:] if sobreposicao else []
            tam = sum(len(x["texto"]) + 8 for x in atual)
        atual.append(l)
        tam += custo
    if atual:
        blocos.append(atual)
    saida = []
    for i, b in enumerate(blocos):
        saida.append({
            "idx": i, "inicio": b[0]["t"], "fim": b[-1]["fim"],
            "texto": "\n".join(f"[{mmss(x['t'])}] {x['texto']}" for x in b),
            "texto_puro": " ".join(x["texto"] for x in b),
        })
    return saida


class IndiceTec:
    """TF-IDF por secao da aula do TEC."""

    def __init__(self, secoes: list):
        self.secoes = []
        for s in secoes:
            corpo = " ".join([s.get("titulo", "")] * 3 + [s.get("texto", "")] + s.get("destaques", []))
            if len(corpo.strip()) > 30:
                self.secoes.append(s)
        docs = [Counter(tokens(" ".join([s.get("titulo", "")] * 3 + [s.get("texto", "")] + s.get("destaques", []))))
                for s in self.secoes]
        n = max(1, len(docs))
        df = Counter(t for d in docs for t in d)
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vetores = [self._vet(d) for d in docs]

    def _vet(self, cont: Counter) -> dict:
        v = {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in cont.items() if t in self.idf}
        norma = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norma for t, x in v.items()}

    def buscar(self, texto: str, k: int = 3, minimo: float = 0.06) -> list:
        q = self._vet(Counter(tokens(texto)))
        pont = []
        for i, v in enumerate(self.vetores):
            sc = sum(w * v.get(t, 0.0) for t, w in q.items())
            if sc >= minimo:
                pont.append((sc, i))
        pont.sort(reverse=True)
        return [{"score": round(sc, 3), **self.secoes[i]} for sc, i in pont[:k]]


def trechos_tec_para_bloco(indice: IndiceTec, bloco: dict, limite_chars: int = 3200) -> tuple:
    """Devolve (texto de referencia, titulos das secoes usadas)."""
    achados = indice.buscar(bloco["texto_puro"], k=3)
    partes, usados, tam = [], [], 0
    for s in achados:
        corpo = (f"## {s['titulo']}\n" if s.get("titulo") else "") + s.get("texto", "")
        if s.get("destaques"):
            corpo += "\n" + "\n".join(f"[DESTAQUE] {d}" for d in s["destaques"])
        corpo = corpo[: max(0, limite_chars - tam)]
        if not corpo:
            break
        partes.append(corpo)
        usados.append(s.get("titulo", ""))
        tam += len(corpo)
    return "\n\n".join(partes), usados
