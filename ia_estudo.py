"""
PROFESSOR IA (especialista em concursos): gera RESUMO, CONCEITOS (com pegadinhas) e QUESTOES no estilo da banca
a partir do TEXTO TRANSCRITO da aula, usando a IA que estiver no computador (Ollama, LM Studio...) ou o Gemini.

Como a IA vira "especialista" sem treino: (1) instrucao de professor de concursos com o formato exato da banca;
(2) a IA so enxerga o trecho da aula (e o texto oficial do TEC, quando existir): nada de inventar fora dele;
(3) questoes reais de prova da mesma banca entram como exemplo de estilo;
(4) filtro de ancoragem: questao que nao tem base no trecho e descartada.
Cada bloco e guardado em cache: se interromper, continua de onde parou. Resultado: dados_mapas/<video>/estudo_ia.json
"""
import json
import math
import re
import threading
import time
import banco
import ia_provedores
import mapa_mental
from chunker import IndiceTec, mmss, montar_blocos, trechos_tec_para_bloco
from tec_lesson_parser import sem_acento

VERSAO = "estudo-v1"
BLOCO_CHARS = 3800                     # blocos menores que os da analise: modelos pequenos erram menos
SISTEMA = ("Você é um professor especialista em concursos públicos brasileiros, com muitos anos preparando alunos para provas de "
           "bancas como CEBRASPE, FGV, FCC e VUNESP. Você é rigoroso: só afirma o que está no material fornecido, escreve em "
           "português do Brasil e responde sempre em JSON válido.")
_JOBS: dict = {}
_LOCK = threading.Lock()


def tipo_banca(banca: str) -> str:
    b = sem_acento((banca or "").lower())
    if "cebraspe" in b or "cespe" in b:
        return "cebraspe"
    return "geral" if "geral" in b else "multipla"


def nome_banca(banca: str) -> str:
    return (banca or "").split("(")[0].strip() or "CEBRASPE"


def _formato(tipo: str) -> str:
    if tipo == "cebraspe":
        return ('Cada questão é UM ITEM do CEBRASPE: uma afirmação que o aluno julga como Certo ou Errado. '
                '"alternativas": {"C": "Certo", "E": "Errado"}; "gabarito": "C" ou "E"; "comentarios": {"C": "...", "E": "..."} '
                '(explique por que o item está certo ou errado, com base no trecho). Varie: alguns itens certos, outros errados '
                '(troque um termo, inverta uma regra ou omita uma exceção, como a banca faz).')
    letras = ["A", "B", "C", "D"] if tipo == "geral" else ["A", "B", "C", "D", "E"]
    return (f'Cada questão é de múltipla escolha com {len(letras)} alternativas ({", ".join(letras)}), UMA correta e as demais plausíveis. '
            f'"alternativas": {{{", ".join(chr(34) + l + chr(34) + ": ..." for l in letras)}}}; "gabarito": a letra correta; '
            '"comentarios": um comentário curto para CADA letra explicando por que está certa ou errada.')


def _prompt_bloco(b: dict, ref: str, titulo: str, materia: str, banca: str, quota: int, exemplos: list) -> str:
    tipo = tipo_banca(banca)
    ex = ""
    if exemplos:
        ex = "\nEXEMPLOS REAIS DE PROVA (só para você imitar o ESTILO; não copie):\n" + "\n".join(
            f'- ({q.get("banca", "")} {q.get("ano", "")}) {q["enunciado"][:420]} [gabarito {q["gabarito"]}]' for q in exemplos) + "\n"
    oficial = f"\nTEXTO OFICIAL DA MESMA AULA (referência de grafia e regras):\n{ref}\n" if ref else ""
    pedido_q = (f'3. "questoes": EXATAMENTE {quota} questão(ões) inédita(s), no estilo da banca {nome_banca(banca)}, sobre o que foi ensinado NESTE trecho.\n'
                f'   {_formato(tipo)}' if quota else '3. "questoes": [] (não gere questões para este trecho).')
    return f"""Matéria: {materia or 'não informada'} | Aula: "{titulo}" | Banca: {nome_banca(banca)}
{oficial}{ex}
TRECHO DA TRANSCRIÇÃO (de {mmss(b['inicio'])} a {mmss(b['fim'])}):
{b['texto']}

TAREFA: usando SOMENTE o trecho acima (e o texto oficial, se houver), produza:
1. "resumo": 2 a 4 frases com o que o professor ensinou neste trecho.
2. "conceitos": até 4 itens {{"nome": "termo curto", "explicacao": "explicação fiel ao trecho", "pegadinha_banca": "como a banca costuma cobrar ou trocar; vazio se não houver"}}.
{pedido_q}

REGRAS: não invente nada fora do trecho; se o trecho for só introdução ou não tiver conteúdo, devolva listas vazias; corrija termos técnicos escritos de forma estranha pela grafia do texto oficial.
Responda SOMENTE com JSON: {{"resumo": "...", "conceitos": [...], "questoes": [...]}}"""


# ------------------------------------------------------------------ validacao do que a IA devolveu
def _palavras(texto: str) -> set:
    return {sem_acento(w.lower()) for w in re.findall(r"[A-Za-zÀ-ÿ]{5,}", texto or "")}


def _ancorada(q: dict, base: set) -> bool:
    """A questao tem que usar vocabulario do trecho: senao a IA provavelmente inventou o assunto."""
    gab = q["alternativas"].get(q["gabarito"], "") if q["gabarito"] not in ("C", "E") else ""
    pal = _palavras(q["enunciado"] + " " + gab)
    return not pal or len(pal & base) / len(pal) >= 0.30


def _limpar_questao(q, tipo: str, base: set):
    if not isinstance(q, dict):
        return None
    enun = re.sub(r"\s+", " ", str(q.get("enunciado", ""))).strip()
    gab = str(q.get("gabarito", "")).strip().upper()[:1]
    alts = q.get("alternativas") or {}
    if isinstance(alts, list):
        alts = {chr(65 + i): str(t) for i, t in enumerate(alts)}
    com = q.get("comentarios") or {}
    if isinstance(com, str):
        com = {gab: com}
    if len(enun) < 30:
        return None
    if tipo == "cebraspe":
        if gab not in ("C", "E"):
            return None
        alts = {"C": "Certo", "E": "Errado"}
    else:
        letras = ["A", "B", "C", "D"] if tipo == "geral" else ["A", "B", "C", "D", "E"]
        alts = {l: re.sub(r"\s+", " ", str(alts.get(l, ""))).strip() for l in letras}
        if any(len(t) < 2 for t in alts.values()) or gab not in alts or len(set(alts.values())) < len(alts):
            return None
    saida = {"enunciado": enun, "alternativas": alts, "gabarito": gab,
             "comentarios": {str(k).upper()[:1]: str(v).strip() for k, v in com.items() if str(v).strip() and str(k).upper()[:1] in alts}}
    return saida if _ancorada(saida, base) else None


def _limpar_conceitos(lista, inicio: int) -> list:
    saida = []
    for c in lista if isinstance(lista, list) else []:
        if isinstance(c, dict) and 2 <= len(str(c.get("nome", "")).strip()) <= 80 and len(str(c.get("explicacao", "")).strip()) >= 20:
            saida.append({"nome": str(c["nome"]).strip(), "explicacao": re.sub(r"\s+", " ", str(c["explicacao"])).strip()[:600],
                          "pegadinha_banca": re.sub(r"\s+", " ", str(c.get("pegadinha_banca", ""))).strip()[:400], "timestamp": inicio})
    return saida[:4]


def _quotas(n_blocos: int, n_questoes: int) -> list:
    """Quantas questoes pedir em cada bloco: espalhadas ao longo da aula."""
    quota = [0] * n_blocos
    if n_blocos == 0 or n_questoes <= 0:
        return quota
    if n_questoes >= n_blocos:
        for i in range(n_questoes):
            quota[i % n_blocos] += 1
    else:
        for k in range(n_questoes):
            quota[min(n_blocos - 1, int((k + 0.5) * n_blocos / n_questoes))] += 1
    return quota


# ------------------------------------------------------------------ geracao
def _dir(video_id: str):
    return mapa_mental._dir(video_id, True)


def carregar(video_id: str):
    return mapa_mental._json(_dir(video_id) / "estudo_ia.json", None)


def excluir(video_id: str) -> bool:
    p = _dir(video_id) / "estudo_ia.json"
    if p.exists():
        p.unlink()
        return True
    return False


def gerar(video_id: str, banca: str = "CEBRASPE (Certo/Errado)", n_questoes: int = 6, progresso=None) -> dict:
    progresso = progresso or (lambda *a: None)
    aula = banco.aula_por_youtube(video_id)
    transc = banco.obter_transcricao(aula["id"]) if aula else None
    if not transc or not transc["segmentos"]:
        raise ValueError("Esta aula ainda não tem transcrição. Use 'Transcrever e montar o mapa' primeiro.")
    if not ia_provedores.disponivel():
        raise ia_provedores.SemIA("Nenhuma IA encontrada neste computador. Instale o Ollama (gratuito) em ⚙ > IA local.")
    tec = banco.obter_tec_da_aula(aula["id"])
    materia = (tec or {}).get("materia", "")
    indice = IndiceTec(tec["secoes"]) if tec and tec.get("secoes") else None
    tipo = tipo_banca(banca)
    exemplos = [q for q in ((tec or {}).get("questoes") or []) if q.get("enunciado") and q.get("gabarito")
                and (tipo_banca(q.get("banca", "")) == tipo)][:2]
    blocos = montar_blocos(transc["segmentos"], alvo_chars=BLOCO_CHARS)
    quotas = _quotas(len(blocos), int(n_questoes))
    modelo = ia_provedores.modelo_id()
    resumos, conceitos, questoes, falhas, ultimo_erro = [], [], [], 0, None
    for b, quota in zip(blocos, quotas):
        progresso(b["idx"], len(blocos), f"Bloco {b['idx'] + 1} de {len(blocos)}: a IA está lendo a aula…")
        ref, _ = trechos_tec_para_bloco(indice, b) if indice else ("", [])
        chave = banco.sha(VERSAO, modelo, tipo, b["texto"], ref, quota)
        feito = banco.cache_get(chave)
        if feito is None:
            try:
                bruto = ia_provedores.chat_json(_prompt_bloco(b, ref, aula["titulo"], materia, banca, quota, exemplos), sistema=SISTEMA)
            except ia_provedores.SemIA:
                raise
            except Exception as e:  # noqa: BLE001
                falhas, ultimo_erro = falhas + 1, e
                continue
            base = _palavras(b["texto"] + " " + ref)
            feito = {"resumo": re.sub(r"\s+", " ", str(bruto.get("resumo", ""))).strip()[:700],
                     "conceitos": _limpar_conceitos(bruto.get("conceitos"), int(b["inicio"])),
                     "questoes": [x for x in (_limpar_questao(q, tipo, base) for q in (bruto.get("questoes") or [])) if x][:max(quota, 1)],
                     "fim": int(b["fim"]), "inicio": int(b["inicio"])}
            banco.cache_set(chave, "estudo_bloco", aula["id"], feito)
        if feito["resumo"]:
            resumos.append(feito["resumo"])
        conceitos += feito["conceitos"]
        for q in feito["questoes"]:
            questoes.append({**q, "apos_s": max(5, feito["fim"] - 1)})
        progresso(b["idx"] + 1, len(blocos), f"Bloco {b['idx'] + 1} de {len(blocos)} pronto · {len(questoes)} questão(ões), {len(conceitos)} conceito(s)")
    if falhas == len(blocos):
        raise RuntimeError(f"A IA não conseguiu responder em nenhum bloco ({ultimo_erro}).")
    vistos, unicos = set(), []
    for c in conceitos:
        k = sem_acento(c["nome"].lower())
        if k not in vistos:
            vistos.add(k)
            unicos.append(c)
    res = {"versao": VERSAO, "modelo": modelo, "banca": banca, "gerado_em": time.strftime("%Y-%m-%d %H:%M"), "blocos": len(blocos), "falhas": falhas,
           "resumo_geral": "\n\n".join(resumos)[:3500], "conceitos": unicos[:50], "questoes": questoes}
    (_dir(video_id) / "estudo_ia.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


# ------------------------------------------------------------------ em segundo plano (para a tela)
def estado(video_id: str):
    j = _JOBS.get(video_id)
    return None if j is None else {k: v for k, v in j.items() if not k.startswith("_")}


def _rodar(video_id, banca, n):
    j = _JOBS[video_id]

    def cb(i, total, msg):
        j.update(estado="gerando", bloco=i, blocos=total, etapa=msg, pct=int(i / total * 100) if total else None)
    try:
        res = gerar(video_id, banca, n, cb)
        j.update(estado="pronto", pct=100, etapa="Pronto", questoes=len(res["questoes"]), conceitos=len(res["conceitos"]), falhas=res["falhas"])
    except Exception as e:  # noqa: BLE001
        j.update(estado="erro", erro=str(e)[:300])


def iniciar(video_id: str, banca: str, n_questoes: int = 6) -> dict:
    aula = banco.aula_por_youtube(video_id)
    transc = banco.obter_transcricao(aula["id"]) if aula else None
    if not transc or not transc["segmentos"]:
        raise ValueError("Esta aula ainda não tem transcrição. Use 'Transcrever e montar o mapa' primeiro.")
    if not ia_provedores.disponivel():
        raise ia_provedores.SemIA("Nenhuma IA encontrada neste computador. Instale o Ollama (gratuito) em ⚙ > IA local.")
    n_questoes = max(0, min(int(n_questoes), 20))
    with _LOCK:
        if (_JOBS.get(video_id) or {}).get("estado") in ("preparando", "gerando"):
            return {"status": "ja_em_andamento"}
        _JOBS[video_id] = {"estado": "preparando", "etapa": "Preparando…", "bloco": 0, "blocos": 0, "pct": None, "erro": None,
                           "questoes": 0, "conceitos": 0, "falhas": 0, "modelo": ia_provedores.modelo_id()}
    threading.Thread(target=_rodar, args=(video_id, banca, n_questoes), daemon=True).start()
    return {"status": "iniciado"}
