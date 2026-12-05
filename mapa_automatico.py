"""
MAPA MENTAL AUTOMATICO A PARTIR DA TRANSCRICAO (sem IA, so Python).

Quando a aula tem transcricao (Whisper) mas nao ha IA nem texto do TEC, o mapa e montado assim:
  1. a fala e dividida em TOPICOS: o programa procura os pontos em que o vocabulario muda (TextTiling);
  2. cada topico ganha um NOME (o par de palavras ou o termo mais caracteristico dele, como foi falado);
  3. dentro do topico, os outros termos fortes viram sub-itens, no momento em que aparecem pela 1a vez;
  4. cada topico recebe uma EXPLICACAO (a frase mais representativa) e, se o professor avisou
     ("cuidado", "a banca cobra"...), a PEGADINHA.
E aproximado: com IA ou com o texto da aula o resultado e melhor. Para controle total use o mapa em texto.
"""
import math
import re
from collections import Counter
from chunker import agrupar_linhas, STOP
from tec_lesson_parser import sem_acento

GENERICAS = set("""entao gente pessoal ali aqui olha bom certo vamos ver falar falando aula professor professora
exemplo exemplos caso casos forma formas coisa coisas tipo parte partes ponto pontos questao questoes prova provas
concurso concursos banca bancas agora depois antes sempre nunca ainda tambem porque pode podem posso deve devem
fazer faz feito fala falou disse dizer vez vezes outro outra outros outras mesmo mesma tudo todo toda todos todas
cada algum alguma alguns algumas muito muita muitos muitas pouco pouca primeiro segundo terceiro lado dentro fora
bem mal melhor pior grande pequeno novo nova assim entender entendeu entendi lembrar lembra lembrem tomar cuidado
importante possui possuem recebe recebem indica indicar indicam identificar identifica identifico significa ocorre ocorrem
aparece aparecem apresenta apresentam utilizar utilizamos usamos usado usada usados chamamos chamado chamada considere considerar
consideramos perceba percebe percebam observe observem notem repare temos tenho tinha existe existem seja sejam incluem inclui
seguir seguindo segue seguem precisa precisam preciso quer querem quero acontece acontecem trata tratar tratamos refere referem
estamos estou esta estao era eram sera serao podemos devemos verifica verificar verificamos analisa analisar analisamos classifica
classificar classificamos pergunta perguntamos perguntar responde respondemos resposta explicar explicamos explica explico
comecar comecamos comeca continua continuar continuamos passa passar passamos chegar chegamos coloca colocamos colocar
escreve escrever escrevemos leitura ler leia leiam diz dizemos digo dizem lembrando falamos disso nisso nesse nessa nesses nessas
desse dessa desses dessas deste desta destes destas aquilo aquela aquele outros
veja vejam viu vai vao vou tenha tenham fica ficar fique ficou usar uso quiser queira fiz fez fazer farei faco perai aproveitar
aproveitei aproveita coloquei seguinte trabalhar trabalha representar representa perceber percebeu encontrar encontra partida
fixar fixa comigo contigo observar sabe sabemos sei sabendo escrever escrevo escrito leio falei mostrar mostra mostrei mostro
maravilha beleza tranquilo claro obvio exatamente realmente simplesmente basicamente geralmente normalmente praticamente apenas
somente justamente certamente provavelmente talvez quase demais bastante varios varias alguem ninguem qualquer""".split())
SUFIXOS_VERBO = ("ando", "endo", "indo", "ou", "eu", "aram", "eram")
MARCADORES_PEGADINHA = re.compile(
    r"\b(cuidado|aten[cç][aã]o|pegadinha|armadilha|a banca|as bancas|cai muito|cobram|cobra|cobrado|n[aã]o confund|erro comum|"
    r"muita gente erra|lembre-se|memorize|decore)\b", re.I)
PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]{3,}")
FILLER_INICIO = re.compile(r"^(?:(?:então|entao|né|ne|gente|pessoal|olha só|olha|certo|ok|bom|tá|ta|vamos lá|vamos seguir|vamos|"
                           r"prestem atenção nisso|isso aqui cai muito em prova|aqui|agora)\b[,.!\s-]*)+", re.I)


def _radical(w: str) -> str:
    """Plural simples: oxitonas -> oxitona (agrupa singular e plural)."""
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def _termo(w: str):
    """Palavra falada -> termo para comparar (sem acento, singular), ou None se for so 'enfeite' de fala."""
    n = sem_acento(w.lower())
    if len(n) < 4 or n in STOP or n in GENERICAS or n.isdigit():
        return None
    if len(n) >= 5 and n.endswith(SUFIXOS_VERBO):
        return None
    r = _radical(n)
    return None if (r in STOP or r in GENERICAS or len(r) < 4) else r


def _sequencia(texto: str) -> list:
    """[(palavra, termo|None)] na ordem da fala: os pares so contam se as palavras forem vizinhas de verdade."""
    return [(w.lower(), _termo(w)) for w in PALAVRA.findall(texto)]


def _termos(texto: str) -> list:
    return [t for _, t in _sequencia(texto) if t]


def _frases(texto: str) -> list:
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+", texto) if len(f.strip()) > 25]


def _limpa(f: str) -> str:
    f = FILLER_INICIO.sub("", f.strip()).strip(" ,;-")
    return (f[:1].upper() + f[1:]) if f else f


def _cos(a: Counter, b: Counter, idf: dict) -> float:
    num = sum(a[t] * b[t] * idf.get(t, 1.0) ** 2 for t in a if t in b)
    da = math.sqrt(sum((c * idf.get(t, 1.0)) ** 2 for t, c in a.items()))
    db = math.sqrt(sum((c * idf.get(t, 1.0)) ** 2 for t, c in b.items()))
    return num / (da * db) if da and db else 0.0


def _fmt_tempo(s) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def gerar(segmentos: list, titulo: str, duracao: float = 0):
    """Retorna a arvore (mesmo formato dos outros mapas) ou None se a transcricao for curta demais."""
    linhas = agrupar_linhas(segmentos, 20.0)
    palavras = sum(len(l["texto"].split()) for l in linhas)
    if len(linhas) < 8 or palavras < 80:
        return None
    duracao = duracao or linhas[-1]["fim"]
    termos = [_termos(l["texto"]) for l in linhas]
    forma = {}                                               # radical -> forma mais comum na fala (com acento)
    for l in linhas:
        for w in PALAVRA.findall(l["texto"]):
            t = _termo(w)
            if t:
                forma.setdefault(t, Counter())[w.lower()] += 1
    nome = lambda r: (forma[r].most_common(1)[0][0] if r in forma else r)

    # ---------- 1) topicos: onde o vocabulario muda ----------
    N = len(linhas)
    df = Counter(t for ts in termos for t in set(ts))
    idf = {t: math.log((1 + N) / (1 + c)) + 1 for t, c in df.items()}
    W = 3
    sim = {}
    for i in range(W - 1, N - W):
        esq = Counter(t for ts in termos[i - W + 1:i + 1] for t in ts)
        dir_ = Counter(t for ts in termos[i + 1:i + 1 + W] for t in ts)
        sim[i] = _cos(esq, dir_, idf)
    alvo = max(3, min(12, round(duracao / 150), N // 5))
    prof = {}
    for i, s in sim.items():
        esq = max((sim[j] for j in range(max(W - 1, i - 4), i) if j in sim), default=s)
        dir_ = max((sim[j] for j in range(i + 1, min(N - W, i + 5)) if j in sim), default=s)
        prof[i] = max(0.0, esq - s) + max(0.0, dir_ - s)
    cortes = []
    for i in sorted(prof, key=lambda k: -prof[k]):
        if len(cortes) >= alvo - 1:
            break
        if prof[i] <= 0.02 and len(cortes) >= 2:
            break
        if all(abs(i - c) >= 4 for c in cortes) and 3 <= i + 1 <= N - 3:
            cortes.append(i)
    cortes.sort()
    if not cortes:                                           # fala monotona: divide em partes iguais
        passo = max(4, N // 4)
        cortes = list(range(passo - 1, N - passo + 1, passo))

    def montar(cs):
        lim = [0] + [c + 1 for c in cs] + [N]
        return [(a, b) for a, b in zip(lim, lim[1:]) if b > a]
    blocos = montar(cortes)
    for _ in range(8):                                       # nenhum topico pode ser enorme perto dos outros
        tam = sorted(b - a for a, b in blocos)
        teto = max(24, 2.2 * tam[len(tam) // 2])
        longo = max(blocos, key=lambda x: x[1] - x[0])
        if longo[1] - longo[0] <= teto or len(blocos) >= 14:
            break
        cand = [i for i in prof if longo[0] + 4 <= i + 1 <= longo[1] - 4 and all(abs(i - c) >= 4 for c in cortes)]
        if not cand:
            break
        cortes = sorted(cortes + [max(cand, key=lambda i: prof[i])])
        blocos = montar(cortes)

    # ---------- 2) nome, explicacao e pegadinha de cada topico ----------
    tf_blocos = [Counter(t for ts in termos[a:b] for t in ts) for a, b in blocos]
    dfb = Counter(t for tf in tf_blocos for t in tf)
    B = len(blocos)
    idfb = {t: math.log((1 + B) / (1 + c)) + 1 for t, c in dfb.items()}
    raiz = {"id": "a0", "titulo": titulo or "Aula",
            "descricao": f"{len(blocos)} tópicos · mapa montado automaticamente da fala do professor",
            "pegadinha": "", "timestamp": 0, "filhos": []}
    usados = set()
    for k, ((a, b), tf) in enumerate(zip(blocos, tf_blocos), 1):
        ranking = sorted(((tf[t] * idfb[t], t) for t in tf if tf[t] >= 2 or len(tf) < 6), reverse=True)
        fortes = [t for _, t in ranking if t not in usados][:8] or [t for _, t in ranking][:8]
        pares, formas_par = Counter(), {}
        for i in range(a, b):
            seq = _sequencia(linhas[i]["texto"])
            for (w1, x), (w2, y) in zip(seq, seq[1:]):
                if x and y and x != y:
                    pares[(x, y)] += 1
                    formas_par.setdefault((x, y), Counter())[(w1, w2)] += 1
        melhor_par = next(((x, y) for (x, y), c in pares.most_common(6) if c >= 2 and (x in fortes[:5] or y in fortes[:5])), None)
        if melhor_par:
            titulo_no = " ".join(formas_par[melhor_par].most_common(1)[0][0]).capitalize()      # exatamente como foi falado
            ja = set(melhor_par)
        elif fortes:
            pw = {t: s for s, t in ranking}                          # 2o termo so entra no titulo se for quase tao forte quanto o 1o
            termos_t = [fortes[0]] + ([fortes[1]] if len(fortes) > 1 and pw.get(fortes[1], 0) >= 0.5 * pw.get(fortes[0], 1) else [])
            ja = set(termos_t)
            titulo_no = ", ".join(nome(t) for t in termos_t).capitalize()
        else:
            ja, titulo_no = set(), f"Trecho {k}"
        usados.update(fortes[:2])
        texto_bloco = " ".join(l["texto"] for l in linhas[a:b])
        pesos = {t: s for s, t in ranking}
        frases = [_limpa(f) for f in _frases(texto_bloco)]
        frases = [f for f in frases if len(f) > 25]

        def nota(f):
            ts = _termos(f)
            return sum(pesos.get(t, 0) for t in ts) / math.sqrt(len(ts) + 4)
        desc = max((f for f in frases if 40 <= len(f) <= 260), key=nota, default=(frases[0] if frases else texto_bloco))[:240]
        peg = ""
        for i, f in enumerate(frases):                           # aviso do professor: junta a frase vizinha se ficar curto
            if MARCADORES_PEGADINHA.search(f):
                volta = re.search(r"cai muito|cobram|cobra|cobrado|a banca|as bancas", f, re.I)
                peg = f
                if len(peg) < 60:
                    if volta and i > 0:
                        peg = frases[i - 1] + " " + f
                    elif i + 1 < len(frases):
                        peg = f + " " + frases[i + 1]
                break
        peg = peg[:230] if len(peg) >= 40 else ""
        no = {"id": f"a{k}", "titulo": titulo_no[:60], "descricao": desc, "pegadinha": peg, "timestamp": int(linhas[a]["t"]), "filhos": []}
        subs = [t for t in fortes if t not in ja][:2]            # sub-itens: demais termos fortes, quando aparecem
        for j, t in enumerate(subs, 1):
            primeira = next((i for i in range(a, b) if t in termos[i]), a)
            no["filhos"].append({"id": f"a{k}_{j}", "titulo": nome(t).capitalize(), "descricao": "", "pegadinha": "",
                                 "timestamp": max(int(linhas[primeira]["t"]), no["timestamp"]), "filhos": []})
        no["filhos"].sort(key=lambda f: f["timestamp"])
        raiz["filhos"].append(no)
    return raiz


def resumo_extrativo(segmentos: list, n: int = 7, max_chars: int = 1800) -> str:
    """Resumo SEM IA: as frases mais representativas da aula inteira, na ordem em que foram ditas."""
    linhas = agrupar_linhas(segmentos, 20.0)
    texto = " ".join(l["texto"] for l in linhas)
    frases = [_limpa(f) for f in _frases(texto)]
    frases = [f for f in frases if 40 <= len(f) <= 260]
    if len(frases) < 3:
        return ""
    tf = Counter(t for f in frases for t in set(_termos(f)))
    N = len(frases)
    idf = {t: math.log((1 + N) / (1 + c)) + 1 for t, c in tf.items()}

    def nota(f):
        ts = _termos(f)
        return sum(idf.get(t, 0) * min(tf[t], 6) for t in ts) / math.sqrt(len(ts) + 4)
    escolhidas = sorted(sorted(range(N), key=lambda i: -nota(frases[i]))[:n])
    saida, tam = [], 0
    for i in escolhidas:
        if tam + len(frases[i]) > max_chars:
            break
        saida.append(frases[i])
        tam += len(frases[i]) + 1
    return " ".join(saida)
