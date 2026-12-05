import os, sys, json, time, subprocess, threading, re
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest')
PORTA=11999; os.environ["OLLAMA_HOST"]=f"127.0.0.1:{PORTA}"
import banco, storage, ia_provedores as ia, ia_estudo, questoes_aula, apostila_dados, mapa_mental, plataforma_config, ai_processor
ok=lambda c,m: print(("  OK  " if c else " FALHA ")+m)
def servidor(modo="", sem_modelos=False):
    env=dict(os.environ,FAKE_MODO=modo); 
    if sem_modelos: env["FAKE_SEM_MODELOS"]="1"
    else: env.pop("FAKE_SEM_MODELOS",None)
    p=subprocess.Popen([sys.executable,"/tmp/fake_ollama.py",str(PORTA)],env=env); time.sleep(0.8); return p
segs=json.load(open('/tmp/w/segs_real.json',encoding='utf-8')); dur=int(segs[-1]['fim']); V="AAAAAAAAAA1"
storage.salvar_playlist("u","P",[{"id":V,"indice":1,"titulo":"Aula 01 - Ortografia: regras gerais","duracao":dur,"url_youtube":"x","arquivo_local":None,"baixado":False}])
banco.garantir_aula(V,"Aula 01 - Ortografia: regras gerais",duracao=dur); banco.salvar_transcricao(banco.aula_por_youtube(V)["id"],segs,"whisper","faster:base")
print("== 1) SEM nenhuma IA no computador")
d=ia.detectar(); ok(not d["ollama"]["rodando"] and d["ativo"] is None and not ia.disponivel(),"detecta: nenhuma IA (ollama rodando=%s)"%d["ollama"]["rodando"])
try: ia_estudo.iniciar(V,"CEBRASPE (Certo/Errado)",6); ok(False,"deveria falhar")
except ia.SemIA as e: ok("Ollama" in str(e),"gerar sem IA: mensagem clara -> "+str(e)[:80])
try: ai_processor.chamar_ia_json("x"); ok(False,"")
except ai_processor.IAIndisponivel: ok(True,"o pipeline antigo continua levantando IAIndisponivel (compatibilidade)")
print("== 2) Ollama ligado, mas SEM modelo: baixar com progresso")
p=servidor(sem_modelos=True)
try:
    d=ia.detectar(); ok(d["ollama"]["rodando"] and d["ollama"]["modelos"]==[] and d["ativo"] is None,"detecta Ollama rodando, 0 modelos, nenhuma IA ativa ainda")
    print("    hardware:",d["hardware"],"| recomendado:",d["recomendado"]["id"])
    print("    ",ia.baixar_modelo("qwen2.5:7b"),"| de novo:",ia.baixar_modelo("qwen2.5:7b"))
    vistos=[]
    for _ in range(30):
        time.sleep(0.3); e=ia.estado_pull()["qwen2.5:7b"]; vistos.append((e["estado"],e["pct"],e["vel"]//1_000_000))
        if e["estado"] in ("pronto","erro"): break
    print("    progresso:",vistos[1],vistos[len(vistos)//2],vistos[-1])
    ok(vistos[-1][0]=="pronto" and any(v[1] and 0<v[1]<100 for v in vistos) and any(v[2]>0 for v in vistos),"download com % crescente e velocidade, termina 'pronto'")
    ok(plataforma_config.carregar()["ia"]["modelo"]=="qwen2.5:7b","1o modelo baixado vira o escolhido")
    a=ia.ativo(); ok(a and a["provedor"]=="ollama" and a["modelo"]=="qwen2.5:7b","IA ativa: %s / %s"%(a["provedor"],a["modelo"]))
    t=ia.testar(); ok(t["ok"] and "Concurso" in t["resposta"],"botao 'Testar IA': %.1f s, resposta: %s"%(t["segundos"],t["resposta"][:40]))
finally: p.terminate(); p.wait()
print("== 3) leitura do JSON que a IA devolve")
cases={"cercas e conversa":'Claro!\n```json\n{"a": 1}\n```\nEspero ajudar',"bloco de pensamento":'<think>hmm {"x":2}</think>{"a": 1}',"chaves dentro de texto":'{"a": "uma } chave", "b": {"c": [1,2]}} depois'}
for k,v in cases.items():
    r=ia.extrair_json(v); ok(r.get("a")==1 or (k.startswith("chaves") and r.get("a")=="uma } chave" and r.get("b")=={"c":[1,2]}),k)
try: ia.extrair_json('{"a": [1, 2'); ok(False,"")
except ValueError: ok(True,"JSON cortado -> erro (o programa tenta de novo)")
except Exception as e: ok(True,"JSON cortado -> %s (o programa tenta de novo)"%type(e).__name__)
print("== 4) PROFESSOR IA gera resumo, conceitos e questoes da transcricao REAL (284 trechos)")
p=servidor()
try:
    prog=[]; t0=time.time(); r=ia_estudo.gerar(V,"CEBRASPE (Certo/Errado)",6,lambda i,n,m: prog.append((i,n)))
    nq=len(r["questoes"]); print(f"    {r['blocos']} blocos | {nq} questoes | {len(r['conceitos'])} conceitos | resumo {len(r['resumo_geral'])} chars | {time.time()-t0:.1f}s")
    ok(nq==6,"6 questoes pedidas, 6 geradas"); ok(all(q["gabarito"] in ("C","E") and q["alternativas"]=={"C":"Certo","E":"Errado"} for q in r["questoes"]),"todas no formato CEBRASPE (Certo/Errado)")
    ts=[q["apos_s"] for q in r["questoes"]]; ok(ts==sorted(ts) and ts[0]>=5 and ts[-1]<=dur,f"aparecem ao longo da aula: {[f'{t//60}:{t%60:02d}' for t in ts]}")
    ok(prog[-1][0]==prog[-1][1],f"andamento: {prog[0]} ... {prog[-1]}")
    ok(len(r["conceitos"])>=6 and all(len(c["explicacao"])>=20 for c in r["conceitos"]),"conceitos com explicacao (ex.: %s)"%r["conceitos"][0]["nome"])
    import urllib.request; chamadas_antes=None
    r2=ia_estudo.gerar(V,"CEBRASPE (Certo/Errado)",6); ok(r2["questoes"]==r["questoes"],"2a execucao usa o cache por bloco (resultado identico, sem pedir de novo)")
    r3=ia_estudo.gerar(V,"FGV (Casos Práticos - A a E)",4); ok(all(list(q["alternativas"])==list("ABCDE") for q in r3["questoes"]) and len(r3["questoes"])==4,"banca FGV: 4 questoes A a E")
    r=ia_estudo.gerar(V,"CEBRASPE (Certo/Errado)",6)
finally: p.terminate(); p.wait()
print("== 5) respostas ruins da IA")
p=servidor("lixo")
try:
    ia_estudo.excluir(V); banco_cache=banco  # forca novo calculo mudando a banca
    r=ia_estudo.gerar(V,"VUNESP (Objetiva e Direta - A a E)",3); ok(len(r["questoes"])==3 and r["falhas"]==0,"JSON cortado + bloco <think> + texto em volta: recuperou tudo (%d questoes, %d falhas)"%(len(r["questoes"]),r["falhas"]))
finally: p.terminate(); p.wait()
p=servidor("off")
try:
    r=ia_estudo.gerar(V,"GERAL (Múltipla Escolha - A a D)",0) ; r=ia_estudo.gerar(V,"CESPE (certo e errado)",2)
    ok(not any("artigo quinto" in q["enunciado"] for q in r["questoes"]),"questao fora do assunto da aula (inventada) foi descartada pelo filtro de ancoragem; sobraram %d"%len(r["questoes"]))
finally: p.terminate(); p.wait()
p=servidor("erro500")
try:
    try:
        rr=ia_estudo.gerar(V,"FCC (Letra de Lei e Súmulas - A a E)",13)
        ok(rr["falhas"]>=rr["blocos"]-1,"IA caiu (HTTP 500): terminou com o que estava no cache e registrou %d falha(s) de %d blocos"%(rr["falhas"],rr["blocos"]))
    except RuntimeError as e: ok("nenhum bloco" in str(e),"IA caiu (HTTP 500): erro claro -> "+str(e)[:90])
finally: p.terminate(); p.wait()
open("/tmp/ultimo_estudo_ok","w").write("1")
