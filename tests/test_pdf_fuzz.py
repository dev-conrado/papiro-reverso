import os, sys, traceback, copy
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest')
import pdf_builder, anki_exporter
base={"materia":"Direito","topico":"Teste","banca":"CEBRASPE (Certo/Errado)","resumo_geral":"Resumo normal.","conceitos":[{"nome":"Conceito","explicacao":"Explicacao normal.","pegadinha_banca":"Cuidado com isto."}],
      "questoes":[{"numero":1,"enunciado":"Julgue o item.","alternativas":{"C":"Certo","E":"Errado"},"gabarito":"C","comentarios":{"C":"Correto porque sim."}}],"quadro":[{"regra":"Regra","pegadinha":"Pegadinha"}]}
casos={
 "aspas e travessoes tipograficos":lambda d:d["conceitos"][0].update(explicacao="“Aspas” — travessão – reticências… ’apóstrofo’ ‘x’ • bolinha"),
 "setas, simbolos e matematica":lambda d:d["conceitos"][0].update(explicacao="A → B ≈ C ≥ D ✓ ✗ ½ ² ° § ™ € ©"),
 "emoji":lambda d:d["conceitos"][0].update(explicacao="Estude 📚 muito 😀 e acerte 🎯"),
 "palavra gigante sem espaco (URL)":lambda d:d["conceitos"][0].update(explicacao="veja https://www."+"a"*300+".com.br/fim"),
 "titulo gigante sem espaco":lambda d:d.update(topico="X"*200),
 "campos vazios":lambda d:d["conceitos"].append({"nome":"","explicacao":"","pegadinha_banca":""}),
 "chaves ausentes":lambda d:d["conceitos"].append({"nome":"So nome"}),
 "gabarito None / sem comentarios":lambda d:d["questoes"].append({"numero":2,"enunciado":"Q","alternativas":{"A":"a","B":"b"},"gabarito":None,"comentarios":{}}),
 "alternativa com texto enorme":lambda d:d["questoes"].append({"numero":2,"enunciado":"Q","alternativas":{"A":"palavra "*400,"B":"b"},"gabarito":"A","comentarios":{"A":"c "*600}}),
 "caracteres de controle e tabs":lambda d:d["conceitos"][0].update(explicacao="linha1\x00\x07\ttab\r\nlinha2\u200b zero-width \u00a0 nbsp"),
 "60 conceitos":lambda d:d["conceitos"].extend({"nome":f"C{i}","explicacao":"texto "*40,"pegadinha_banca":"p "*20} for i in range(60)),
 "alternativas como lista":lambda d:d["questoes"].append({"numero":2,"enunciado":"Q","alternativas":["opcao a","opcao b"],"gabarito":"A","comentarios":{}}),
}
ruins=[]
for nome,mut in casos.items():
    d=copy.deepcopy(base); mut(d)
    try: pdf_builder.gerar_pdf_aula(d,"fuzz.pdf"); r="ok"
    except Exception as e: r=f"{type(e).__name__}: {str(e)[:110]}"; ruins.append(nome)
    try: anki_exporter.exportar_para_anki(d,"fuzz_anki"); ra="ok"
    except Exception as e: ra=f"{type(e).__name__}: {str(e)[:90]}"
    print(f"  PDF {'OK   ' if r=='ok' else 'FALHA'} | ANKI {'OK   ' if ra=='ok' else 'FALHA'} | {nome}" + ("" if r=="ok" else f"\n        -> {r}") + ("" if ra=="ok" else f"\n        -> anki: {ra}"))
print("\ncasos que derrubam o PDF:",len(ruins),"de",len(casos))
