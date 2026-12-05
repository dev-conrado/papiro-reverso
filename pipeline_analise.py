"""
Analise pedagogica da AULA INTEIRA, em blocos, com cache.

  transcricao (com tempo) --> blocos --> [IA por bloco, ja com os trechos do TEC] --> topicos com tempo
                                                      |
  texto do TEC  ------------ trechos parecidos -------+
                                                      v
                          [IA final: resumo, conceitos, questoes, mapa mental]  --> cache (SQLite)

Se a luz acabar no meio, os blocos ja analisados ficam em cache e a proxima execucao continua dali.
"""
import json
import difflib
from config import BLOCO_CHARS
import banco
from chunker import montar_blocos, IndiceTec, trechos_tec_para_bloco, mmss, tokens
from ai_processor import (montar_instrucoes_banca, chamar_ia_json, ia_modelo_id,
                          ia_disponivel, IAIndisponivel)

PROMPT_VERSAO = "v1"


# ------------------------------------------------------------------ prompts
def _prompt_bloco(bloco: dict, referencia_tec: str, titulo: str, materia: str) -> str:
    ref = (f"\nTEXTO OFICIAL DA MESMA AULA (material do professor no TEC Concursos):\n{referencia_tec}\n"
           if referencia_tec else "\n(Sem texto oficial disponivel para este trecho.)\n")
    return f"""Você é professor especialista em concursos públicos ({materia or 'matéria não informada'}).
Abaixo está um TRECHO da transcrição de uma videoaula ("{titulo}"), com marcações de tempo [mm:ss],
seguido de trechos do texto oficial da mesma aula, quando existirem.
{ref}
TRECHO DA TRANSCRIÇÃO (de {mmss(bloco['inicio'])} a {mmss(bloco['fim'])}):
{bloco['texto']}

REGRAS:
- A transcrição mostra O QUE o professor disse e QUANDO. O texto oficial é a referência de grafia, termos e regras.
- Se a transcrição trouxer um termo técnico escrito de forma estranha, corrija pela grafia do texto oficial.
- NÃO invente nada que não esteja no trecho ou no texto oficial.
- Liste os tópicos tratados NESTE trecho, na ordem em que aparecem, com "inicio_s" = segundo (número inteiro)
  em que o professor começa o tópico, calculado a partir das marcações [mm:ss].

Responda SOMENTE com JSON:
{{"topicos":[{{"titulo":"nome curto","inicio_s":0,"explicacao":"explicação fiel ao que foi ensinado",
"base_legal":"lei/artigo/regra, se houver, senão vazio","pegadinha":"como a banca costuma cobrar/trocar, se aplicável, senão vazio",
"palavras_chave":["..."]}}]}}"""


def _compactar(topicos: list, limite: int) -> str:
    """Reduz a lista de topicos para caber no prompt final."""
    for corte in (400, 250, 160, 100):
        itens = [{"t": t["inicio_s"], "titulo": t["titulo"], "expl": t["explicacao"][:corte],
                  "pegadinha": (t.get("pegadinha") or "")[:corte // 2], "base": (t.get("base_legal") or "")[:80]}
                 for t in topicos]
        txt = json.dumps(itens, ensure_ascii=False)
        if len(txt) <= limite:
            return txt
    return txt[:limite]


def _prompt_final(topicos, banca, titulo, materia, tec, duracao):
    instr = montar_instrucoes_banca(banca)
    resumo_tec = (tec or {}).get("resumo", "")[:1800]
    reais = ""
    for q in ((tec or {}).get("questoes") or [])[:3]:
        reais += f"- ({q['banca']} {q['ano']}) {q['enunciado'][:260]}\n"
    ref = ""
    if resumo_tec:
        ref += f"\nRESUMO OFICIAL DO CAPÍTULO (TEC Concursos):\n{resumo_tec}\n"
    if reais:
        ref += f"\nQUESTÕES REAIS DE PROVA SOBRE O TEMA (use só como inspiração de estilo; NÃO copie):\n{reais}"
    return f"""Você é um professor renomado especialista em concursos públicos.
Com base nos TÓPICOS extraídos da aula inteira (já com o segundo em que cada um começa), produza o material de estudo.

MATÉRIA: {materia or 'Conhecimentos para Concursos'}   TÍTULO DA AULA: {titulo}   DURAÇÃO: {mmss(duracao)}
BANCA EXAMINADORA ESCOLHIDA: {banca}
{instr}
{ref}
TÓPICOS DA AULA (t = segundo de início):
{_compactar(topicos, 11000)}

REGRAS:
- Use SOMENTE o conteúdo dos tópicos e do material oficial; não invente regras.
- Cada questão deve incluir "apos_s": o segundo do vídeo logo APÓS o trecho que ela cobre.
- No mapa mental, cada nó deve ter "timestamp" = segundo (inteiro) em que o assunto começa na aula
  (use o "t" do tópico correspondente; nós filhos nunca antes do pai).

Responda SOMENTE com JSON:
{{"materia":"","topico":"","banca":"{banca}","resumo_geral":"","conceitos":[{{"nome":"","explicacao":"","pegadinha_banca":""}}],
"questoes":[{{"numero":1,"enunciado":"","alternativas":{{"A":""}},"gabarito":"A","comentarios":{{"A":""}},"apos_s":0}}],
"mapa_mental":{{"id":"raiz","titulo":"","descricao":"","timestamp":0,"filhos":[{{"id":"ramo_1","titulo":"","descricao":"","pegadinha":"","timestamp":0,"filhos":[]}}]}}}}"""


# ------------------------------------------------------------ pos-processo
def _limpar_topicos(brutos: list, bloco: dict) -> list:
    saida = []
    for t in brutos or []:
        if not isinstance(t, dict) or not t.get("titulo"):
            continue
        try:
            ini = int(float(t.get("inicio_s", bloco["inicio"])))
        except (TypeError, ValueError):
            ini = int(bloco["inicio"])
        ini = max(int(bloco["inicio"]), min(ini, int(bloco["fim"])))
        saida.append({"titulo": str(t["titulo"]).strip(), "inicio_s": ini,
                      "explicacao": str(t.get("explicacao", "")).strip(),
                      "base_legal": str(t.get("base_legal", "") or "").strip(),
                      "pegadinha": str(t.get("pegadinha", "") or "").strip(),
                      "palavras_chave": t.get("palavras_chave") or []})
    return saida


def _unir_topicos(topicos: list) -> list:
    """Junta topicos repetidos pela sobreposicao entre blocos."""
    topicos = sorted(topicos, key=lambda t: t["inicio_s"])
    uniao = []
    for t in topicos:
        dup = next((u for u in uniao if abs(u["inicio_s"] - t["inicio_s"]) < 90 and
                    difflib.SequenceMatcher(None, u["titulo"].lower(), t["titulo"].lower()).ratio() > 0.8), None)
        if dup:
            if len(t["explicacao"]) > len(dup["explicacao"]):
                dup.update({k: t[k] for k in ("explicacao", "base_legal", "pegadinha")})
        else:
            uniao.append(dict(t))
    return uniao


def _garantir_timestamps(no: dict, topicos: list, minimo: int, duracao: float, fallback=None):
    """
    Garante 'timestamp' em todos os nos do mapa mental:
      1) mantem o que a IA informou, se for valido;
      2) senao usa o topico de titulo mais parecido;
      3) senao herda do irmao anterior (ou do pai, se for o primeiro filho).
    Um filho nunca fica antes do pai.
    """
    ts = no.get("timestamp")
    if not isinstance(ts, (int, float)) or ts < 0 or ts > duracao:
        melhor, nota = None, 0.0
        for t in topicos:
            r = difflib.SequenceMatcher(None, no.get("titulo", "").lower(), t["titulo"].lower()).ratio()
            if r > nota:
                melhor, nota = t, r
        if melhor and nota >= 0.72:
            ts = melhor["inicio_s"]
        else:
            ts = fallback if fallback is not None else minimo
    no["timestamp"] = max(int(minimo), int(ts))
    anterior = None
    for f in no.get("filhos") or []:
        anterior = _garantir_timestamps(f, topicos, no["timestamp"], duracao, fallback=anterior)
    return no["timestamp"]


# ---------------------------------------------------------------- principal
def analisar_aula(aula_id: int, banca: str, forcar: bool = False, log=print) -> dict:
    aula = next((a for a in banco.listar_aulas() if a["id"] == aula_id), None)
    transc = banco.obter_transcricao(aula_id)
    if not aula or not transc or not transc["segmentos"]:
        raise ValueError("Aula sem transcricao salva. Rode a transcricao primeiro.")
    tec = banco.obter_tec_da_aula(aula_id)
    if not ia_disponivel():
        raise IAIndisponivel("Nenhuma IA disponivel (Ollama desligado e sem chave Gemini).")

    modelo = ia_modelo_id()
    tec_hash = banco.sha(tec["texto"]) if tec else "sem-tec"
    chave_final = banco.sha(PROMPT_VERSAO, transc["hash"], tec_hash, banca, modelo, BLOCO_CHARS)
    if not forcar:
        pronto = banco.cache_get(chave_final)
        if pronto:
            log("[Cache] Analise final reaproveitada.")
            return pronto

    titulo = aula["titulo"]
    materia = (tec or {}).get("materia", "")
    segs = transc["segmentos"]
    duracao = max(aula.get("duracao") or 0, segs[-1]["fim"])
    blocos = montar_blocos(segs, alvo_chars=BLOCO_CHARS)
    indice = IndiceTec((tec or {}).get("secoes", [])) if tec else None
    log(f"[Analise] {len(blocos)} bloco(s) | TEC: {'sim' if tec else 'nao'} | modelo: {modelo}")

    todos, falhas = [], 0
    for b in blocos:
        ref, usados = trechos_tec_para_bloco(indice, b) if indice else ("", [])
        chave_b = banco.sha(PROMPT_VERSAO, modelo, b["texto"], ref)
        topicos = None if forcar else banco.cache_get(chave_b)
        if topicos is None:
            try:
                bruto = chamar_ia_json(_prompt_bloco(b, ref, titulo, materia))
                topicos = _limpar_topicos(bruto.get("topicos"), b)
                banco.cache_set(chave_b, "bloco", aula_id, topicos)
                log(f"[Bloco {b['idx'] + 1}/{len(blocos)}] {len(topicos)} topico(s)  TEC: {', '.join(usados) or '-'}")
            except IAIndisponivel:
                raise
            except Exception as e:  # noqa: BLE001
                falhas += 1
                log(f"[Bloco {b['idx'] + 1}/{len(blocos)}] falhou: {e}")
                continue
        else:
            log(f"[Bloco {b['idx'] + 1}/{len(blocos)}] cache")
        todos.extend(topicos)

    topicos = _unir_topicos(todos)
    if not topicos:
        raise RuntimeError("A IA nao retornou nenhum topico utilizavel.")

    final = chamar_ia_json(_prompt_final(topicos, banca, titulo, materia, tec, duracao))
    final.setdefault("materia", materia or "Conhecimentos para Concursos")
    final.setdefault("topico", titulo)
    final["banca"] = banca
    mapa = final.get("mapa_mental")
    if isinstance(mapa, dict) and mapa.get("filhos") is not None:
        _garantir_timestamps(mapa, topicos, 0, duracao)
    final["topicos_com_tempo"] = topicos
    final["questoes_reais_tec"] = (tec or {}).get("questoes", [])
    final["_meta"] = {"blocos": len(blocos), "blocos_com_falha": falhas, "usou_tec": bool(tec),
                      "modelo": modelo, "versao": PROMPT_VERSAO}

    if falhas == 0:                      # nao grava no cache uma analise incompleta
        banco.cache_set(chave_final, "final", aula_id, final)
    return final


def analisar_video(video_id: str, banca: str, forcar: bool = False, log=print):
    """Atalho pelo id do YouTube. Retorna None se a aula ainda nao tem transcricao."""
    aula = banco.aula_por_youtube(video_id)
    if not aula or not banco.obter_transcricao(aula["id"]):
        return None
    return analisar_aula(aula["id"], banca, forcar=forcar, log=log)
