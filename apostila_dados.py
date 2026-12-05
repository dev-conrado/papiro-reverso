"""
Monta os dados da APOSTILA (PDF) e dos FLASHCARDS (Anki) de uma aula sem precisar de IA:
  * conceitos  = os itens do mapa mental da aula (titulo, explicacao, pegadinha);
  * simulado   = as questoes reais da aula (TEC) e/ou as geradas pela IA, com gabarito e comentario;
  * quadro     = itens do mapa que tem "regra" e "pegadinha".
"""
import banco
import ia_estudo
import mapa_automatico
import mapa_mental
import questoes_aula


def montar(video_id: str, banca: str = "CEBRASPE (Certo/Errado)", titulo: str = None) -> dict:
    mapa = mapa_mental.montar_mapa(video_id, titulo)
    aula = banco.aula_por_youtube(video_id)
    tec = banco.obter_tec_da_aula(aula["id"]) if aula else None
    pre = mapa_mental.achatar(mapa["arvore"])[1:]                 # sem a raiz
    conceitos = [{"nome": n["titulo"], "explicacao": n.get("descricao") or "", "pegadinha_banca": n.get("pegadinha") or ""}
                 for n, _ in pre if n.get("descricao") or n.get("pegadinha")][:40]
    quadro = [{"regra": n["descricao"], "pegadinha": n["pegadinha"]} for n, _ in pre if n.get("descricao") and n.get("pegadinha")][:8]
    questoes = []
    for i, q in enumerate(questoes_aula.listar(video_id, banca, titulo)["questoes"], 1):
        comentarios = dict(q.get("comentarios") or {})
        if q.get("comentario"):
            comentarios[q["gabarito"]] = q["comentario"]
        cab = " ".join(x for x in (q.get("banca"), q.get("ano"), q.get("cargo")) if x)
        questoes.append({"numero": i, "enunciado": (f"({cab}) " if cab else "") + q["enunciado"], "alternativas": q["alternativas"],
                         "gabarito": q["gabarito"], "comentarios": comentarios})
    est = ia_estudo.carregar(video_id)
    if est:                                                                  # conteudo do Professor IA primeiro; o do mapa complementa
        ia_c = [{"nome": c["nome"], "explicacao": c["explicacao"], "pegadinha_banca": c.get("pegadinha_banca", "")} for c in est.get("conceitos", [])]
        nomes = {c["nome"].lower() for c in ia_c}
        conceitos = (ia_c + [c for c in conceitos if c["nome"].lower() not in nomes])[:50]
        quadro = ([{"regra": c["explicacao"], "pegadinha": c["pegadinha_banca"]} for c in ia_c if c["explicacao"] and c["pegadinha_banca"]] + quadro)[:8]
    resumo = (est or {}).get("resumo_geral") or (tec or {}).get("resumo") or ""
    if not resumo and aula:
        transc = banco.obter_transcricao(aula["id"])
        resumo = mapa_automatico.resumo_extrativo(transc["segmentos"]) if transc and transc["segmentos"] else ""
    resumo = resumo or mapa["arvore"].get("descricao") or " ".join(c["explicacao"] for c in conceitos[:4])
    return {"materia": (tec or {}).get("materia") or "", "topico": mapa["titulo"], "banca": banca, "resumo_geral": resumo[:3500],
            "conceitos": conceitos, "questoes": questoes, "quadro": quadro}
