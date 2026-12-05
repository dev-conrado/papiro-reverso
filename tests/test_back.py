import os, sys, time, threading, json
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest')
os.environ["FW_SEGS"]="/tmp/w/segs_real.json"; os.environ["FW_LOG"]="/tmp/fw_log.txt"
import transcriber, whisper_modelos as wm, storage, banco, mapa_mental, mapa_texto
import rotas_conhecimento as rc
def log_fw(): 
    try: return [l.strip() for l in open("/tmp/fw_log.txt",encoding="utf-8")]
    except OSError: return []
def zera(): open("/tmp/fw_log.txt","w").close(); transcriber._MODELO_CACHE.clear()
ok=lambda c,m: print(("  OK  " if c else " FALHA ")+m)

print("== 1) PLACA DE VIDEO: o teste de CUDA usa o formato certo e cai para a CPU so se estiver quebrada")
zera(); os.environ["FW_DEVICE"]="cuda"; os.environ.pop("FW_CUDA_QUEBRADA",None)
m=transcriber._carregar_faster("small"); ok(m.model.device=="cuda" and log_fw()==["carregou:small:cuda:auto"],"CUDA funcionando: continua na placa de video  "+str(log_fw()))
zera(); os.environ["FW_CUDA_QUEBRADA"]="1"
m=transcriber._carregar_faster("small"); ok(m.model.device=="cpu" and log_fw()==["carregou:small:cuda:auto","carregou:small:cpu:int8"],"DLLs do CUDA ausentes: recarrega no processador (int8)  "+str(log_fw()))
print("== 2) falha DURANTE a transcricao: refaz sozinho na CPU")
zera(); os.environ.pop("FW_CUDA_QUEBRADA"); os.environ["FW_FALHA_NA_TRANSCRICAO"]="1"
segs,orig=transcriber.transcrever_whisper("x.mp3","prompt","small"); ok(len(segs)==284 and orig=="faster:small","284 trechos transcritos apos o plano B; motor "+orig); print("    log:",log_fw())
ok("transcreveu:cuda:lang=pt:vad=True" in log_fw() and "carregou:small:cpu:int8" in log_fw() and log_fw()[-1].startswith("transcreveu:cpu"),"tentou na placa, falhou, refez no processador")
os.environ.pop("FW_FALHA_NA_TRANSCRICAO"); os.environ["FW_DEVICE"]="cpu"
print("== 3) ANDAMENTO da transcricao")
zera(); marcos=[]; transcriber.transcrever_whisper("x.mp3","","small",lambda f,t: marcos.append(round(f/t*100)))
ok(marcos[-1]>=95 and marcos==sorted(marcos),f"progresso cresce de {marcos[0]}% ate {marcos[-1]}% ({len(marcos)} atualizacoes)")

print("== 4) DOWNLOAD AUTOMATICO do modelo (componente ausente + modelo ausente)")
estado={"comp":False}
wm._tem_componente=lambda: estado["comp"]
def inst(): time.sleep(1.0); estado["comp"]=True
wm._instalar_componente=inst
fases=[]
def cb(e): 
    if not fases or fases[-1][0]!=e["fase"]: fases.append((e["fase"],e["progresso"]))
t0=time.time(); r=wm.garantir("small",cb)
ok(r=="small" and wm.instalado("small"),f"modelo 'small' baixado e instalado em {time.time()-t0:.1f} s"); print("    fases vistas:",[f[0] for f in fases])
ok([f[0] for f in fases][:2]==["componente","baixando"],"primeiro instala o componente, depois baixa o modelo")
ok(wm.modelo_ativo()=="small","o primeiro modelo baixado vira o padrao")
wm._baixar=lambda m:(_ for _ in ()).throw(RuntimeError("HTTPSConnectionPool: Max retries exceeded"))
try: wm.garantir("base",None); ok(False,"deveria falhar")
except RuntimeError as e: ok("conexão" in str(e) or "conex" in str(e),"sem internet: erro claro -> "+str(e)[:70])
import importlib; importlib.reload(wm); wm._tem_componente=lambda: True

print("== 5) PONTA A PONTA: clicar em 'Transcrever' numa aula sem nada (sem modelo, sem audio, sem IA)")
import shutil; shutil.rmtree(wm.DIR/"models--Systran--faster-whisper-small",ignore_errors=True); wm._JOBS.clear()
V="AAAAAAAAAA7"; T="Aula 07 - Ortografia: regras gerais"
storage.salvar_playlist("u","P",[{"id":V,"indice":1,"titulo":T,"duracao":1800,"url_youtube":"x","arquivo_local":None,"baixado":False}])
banco.garantir_aula(V,T,duracao=1800)
print("    antes: mapa =",mapa_mental.montar_mapa(V)["fonte"]["estrutura"],"| transcrito:",bool(banco.obter_transcricao(banco.aula_por_youtube(V)["id"])))
os.environ["FW_ESPERA"]="0.3"; os.environ["FW_PASSOS"]="5"
rc.JOBS.clear(); th=threading.Thread(target=rc.preparar_aula,args=(V,T,"CEBRASPE (Certo/Errado)"),kwargs={"modelo":None}); th.start()
etapas=[]
while th.is_alive():
    j=rc.JOBS.get(V,{}); e=j.get("etapa")
    if e and (not etapas or etapas[-1]!=e) : etapas.append(e)
    time.sleep(0.15)
j=rc.JOBS[V]; marc=[]
for e in etapas:
    k=e.split(":")[0]+(":" if ":" in e else "")
    if not marc or marc[-1][0]!=k: marc.append((k,e))
print("    ETAPAS que o usuario ve na tela:"); [print("      -",x[1][:100]) for x in marc]
ok(j["concluido"] and not j["erro"],"terminou SEM erro mesmo sem IA (erro: %s)"%j["erro"]); print("    mensagem final:",[x for x in j["log"] if "IA" in x][-1][:100])
tr=banco.obter_transcricao(banco.aula_por_youtube(V)["id"]); ok(tr and len(tr["segmentos"])==284 and tr["origem"]=="whisper","transcricao salva no banco: %d trechos, motor %s"%(len(tr["segmentos"]),tr["modelo"]))
ok(wm.instalado("small"),"o modelo Medio foi baixado sozinho (nenhuma acao do usuario)")
m=mapa_mental.montar_mapa(V,T); f=m["fonte"]
ok(f["estrutura"]=="transcricao" and len(m["arvore"]["filhos"])>=6,"MAPA MENTAL gerado a partir do texto do Whisper: %d topicos, %d itens"%(len(m["arvore"]["filhos"]),len(m["passos"])))
print("    topicos:",[x["titulo"] for x in m["arvore"]["filhos"]][:8])

print("== 6) PRIORIDADE das fontes do mapa")
d=mapa_texto.pasta_do_video(V,T,criar=True); arq=mapa_texto.arquivo_do_video(V); arq.write_text(mapa_texto.modelo_inicial(T),encoding="utf-8")
f=mapa_mental.montar_mapa(V,T)["fonte"]; ok(f["estrutura"]=="transcricao","arquivo so com a raiz (modelo virgem) NAO bloqueia o mapa da transcricao")
arq.write_text("0:00 Ortografia > filho Letra H 2:00\n",encoding="utf-8"); f=mapa_mental.montar_mapa(V,T)["fonte"]
ok(f["estrutura"]=="texto" and f["disponiveis"][0]=="texto" and f["disponiveis"].count("texto")==1,"mapa escrito a mao (com filhos) vem ANTES do automatico: "+str(f["disponiveis"]))
