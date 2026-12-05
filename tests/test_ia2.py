import os, sys, json, time, subprocess, copy
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest'); PORTA=11999; os.environ["OLLAMA_HOST"]=f"127.0.0.1:{PORTA}"
import banco, storage, ia_provedores as ia, ia_estudo, questoes_aula, apostila_dados, mapa_mental, pdf_builder, anki_exporter
ok=lambda c,m: print(("  OK  " if c else " FALHA ")+m)
def servidor(modo=""):
    p=subprocess.Popen([sys.executable,"/tmp/fake_ollama.py",str(PORTA)],env=dict(os.environ,FAKE_MODO=modo)); time.sleep(0.8); return p
segs=json.load(open('/tmp/w/segs_real.json',encoding='utf-8')); dur=int(segs[-1]['fim']); V="AAAAAAAAAA5"; T="Aula 05 - Ortografia"
storage.salvar_playlist("u","P",[{"id":V,"indice":1,"titulo":T,"duracao":dur,"url_youtube":"x","arquivo_local":None,"baixado":False}])
banco.garantir_aula(V,T,duracao=dur); banco.salvar_transcricao(banco.aula_por_youtube(V)["id"],segs,"whisper","faster:base")
antes=apostila_dados.montar(V,"CEBRASPE (Certo/Errado)"); print(f"ANTES da IA: conceitos {len(antes['conceitos'])} | questoes {len(antes['questoes'])} | resumo {len(antes['resumo_geral'])} chars")
print("    resumo sem IA (extrativo):",antes["resumo_geral"][:170].replace("\n"," "),"...")
p=servidor()
try:
    print("== GERACAO EM SEGUNDO PLANO (como o botao da tela)")
    print("   ",ia_estudo.iniciar(V,"CEBRASPE (Certo/Errado)",6),"| de novo:",ia_estudo.iniciar(V,"CEBRASPE (Certo/Errado)",6)); etapas=[]
    for _ in range(80):
        time.sleep(0.1); e=ia_estudo.estado(V)
        if not etapas or etapas[-1]!=e["etapa"]: etapas.append(e["etapa"])
        if e["estado"] in ("pronto","erro"): break
    ok(e["estado"]=="pronto" and e["questoes"]==6,f"terminou: {e['questoes']} questoes, {e['conceitos']} conceitos, {e['falhas']} falhas"); print("    etapas:",etapas[0],"->",etapas[len(etapas)//2],"->",etapas[-1])
finally: p.terminate(); p.wait()
print("== INTEGRACAO")
q=questoes_aula.listar(V,"CEBRASPE (Certo/Errado)"); ia_q=[x for x in q["questoes"] if x["origem"]=="ia"]
ok(len(ia_q)==6 and all(x["id"].startswith("ia2-") for x in ia_q),"pop-ups: as 6 questoes da IA entram na lista da aula (ids ia2-N, banca %s)"%ia_q[0]["banca"])
ok([x["apos_s"] for x in q["questoes"]]==sorted(x["apos_s"] for x in q["questoes"]),"em ordem de tempo: %s"%[f"{x['apos_s']//60}:{x['apos_s']%60:02d}" for x in q["questoes"]])
d=apostila_dados.montar(V,"CEBRASPE (Certo/Errado)"); print(f"DEPOIS da IA: conceitos {len(d['conceitos'])} | questoes {len(d['questoes'])} | resumo {len(d['resumo_geral'])} chars | quadro {len(d['quadro'])}")
ok(len(d["questoes"])==6 and len(d["resumo_geral"])>len(antes["resumo_geral"]) and len(d["conceitos"])>=len(antes["conceitos"]),"apostila: ganha simulado de 6 questoes, resumo maior e conceitos da IA")
print("    questao 1:",d["questoes"][0]["enunciado"][:110],"| gabarito",d["questoes"][0]["gabarito"],"| comentarios:",list(d["questoes"][0]["comentarios"]))
print("== PDF e ANKI REAIS (fpdf2 2.9.0 e genanki do seu .venv)")
tam0=os.path.getsize(pdf_builder.gerar_pdf_aula(antes,"Apostila_sem_ia.pdf")) if True else 0
p1=pdf_builder.gerar_pdf_aula(d,"Apostila_com_ia.pdf"); tam1=os.path.getsize(p1)
ok(tam1>tam0*1.5,f"PDF sem IA {tam0//1024} KB -> com IA {tam1//1024} KB"); a=anki_exporter.exportar_para_anki(d,"Flashcards_com_ia"); ok(a["total_cards"]==len(d["conceitos"])+len(d["questoes"]),f"Anki: {a['total_cards']} cards")
try:
    import subprocess as sp; txt=sp.run(["pdftotext","-layout",p1,"-"],capture_output=True,text=True).stdout
    print("    PDF (texto extraido) contem:", "Julgue" in txt, "| 'Certo' e 'Errado':", "Certo" in txt and "Errado" in txt, "| paginas:", txt.count("\f"))
except Exception as e: print("    (pdftotext indisponivel)")
