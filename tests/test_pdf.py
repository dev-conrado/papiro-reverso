import os, sys, json, re, random, traceback
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest')
import banco, storage, ingestor
from tec_lesson_parser import parse_aula_tec
import fpdf, genanki; print("fpdf2", fpdf.__version__, "| genanki", genanki.__name__)
segs=json.load(open('/tmp/w/segs_real.json',encoding='utf-8')); dur=int(segs[-1]['fim'])
V1,V2="AAAAAAAAAA1","AAAAAAAAAA2"
storage.salvar_playlist("u","P",[{"id":V1,"indice":1,"titulo":"Aula 01 - Ortografia: regras gerais","duracao":dur,"url_youtube":"x","arquivo_local":None,"baixado":False},
                                  {"id":V2,"indice":2,"titulo":"Aula 02 - Acentuação gráfica","duracao":2380,"url_youtube":"x","arquivo_local":None,"baixado":False}])
for v,t,d in ((V1,"Aula 01 - Ortografia: regras gerais",dur),(V2,"Aula 02 - Acentuação gráfica",2380)): banco.garantir_aula(v,t,duracao=d)
banco.salvar_transcricao(banco.aula_por_youtube(V1)["id"],segs,"whisper","faster:base")
html=open('/mnt/user-data/uploads/acentuacao.html',encoding='utf-8',errors='ignore').read(); tec=parse_aula_tec(html)
random.seed(3); s2=[];t=0.0
for sc in tec['secoes']:
    for fr in re.split(r'(?<=[.!?])\s+',sc['texto']):
        if len(fr)<15: continue
        d=max(3.0,len(fr)/14); s2.append({"inicio":round(t,2),"fim":round(t+d,2),"texto":fr}); t+=d
a2=banco.aula_por_youtube(V2)["id"]; banco.salvar_transcricao(a2,s2,"teste","fake"); r=ingestor.importar_html(html,conta="t",origem="t",titulo="Acentuação"); banco.vincular_tec(r['tec_id'],a2,"manual")
import apostila_dados as ad, pdf_builder, anki_exporter
for v,nome in ((V1,"transcricao_real"),(V2,"com_tec_e_questoes")):
    print(f"\n=== {nome} ===")
    try:
        d=ad.montar(v,"CEBRASPE (Certo/Errado)"); print("  dados: conceitos",len(d['conceitos']),"| questoes",len(d['questoes']),"| quadro",len(d['quadro']),"| resumo",len(d['resumo_geral']),"chars")
    except Exception: print("  ERRO em apostila_dados.montar:"); traceback.print_exc(); continue
    try:
        p=pdf_builder.gerar_pdf_aula(d,f"Apostila_{nome}.pdf"); print("  PDF OK:",p, os.path.getsize(p)//1024,"KB")
    except Exception: print("  ERRO ao gerar o PDF:"); traceback.print_exc(limit=4)
    try:
        a=anki_exporter.exportar_para_anki(d,f"Flashcards_{nome}"); print("  ANKI OK:",a['total_cards'],"cards", os.path.basename(a['apkg']))
    except Exception: print("  ERRO ao gerar o Anki:"); traceback.print_exc(limit=4)
