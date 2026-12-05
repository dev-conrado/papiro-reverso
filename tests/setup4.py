import sys, os, subprocess, json
subprocess.run("rm -rf /tmp/plattest && cp -r /home/claude/plat /tmp/plattest && cd /tmp/plattest && rm -rf papiro.db* dados_mapas modelos mapas_texto/*AAAA* config_plataforma.json dados_plataforma.json respostas_questoes.json output tec_inbox __pycache__ contas logs && mkdir -p modelos/whisper",shell=True,check=True)
os.chdir('/tmp/plattest'); sys.path.insert(0,'.')
import banco, storage
segs=json.load(open('/tmp/w/segs_real.json',encoding='utf-8')); dur=int(segs[-1]['fim'])
aulas=[{"id":"AAAAAAAAAA1","indice":1,"titulo":"Aula 01 - Ortografia: regras gerais","duracao":dur,"url_youtube":"x","arquivo_local":None,"baixado":False},
       {"id":"AAAAAAAAAA2","indice":2,"titulo":"Aula 02 - Crase","duracao":900,"url_youtube":"x","arquivo_local":None,"baixado":False}]
storage.salvar_playlist("https://youtube.com/playlist?list=TESTE","Português",aulas)
for a in aulas: banco.garantir_aula(a['id'],a['titulo'],duracao=a['duracao'])
banco.salvar_transcricao(banco.aula_por_youtube("AAAAAAAAAA1")["id"],segs,"whisper","faster:base")
print("ambiente: aula 1 com transcricao real (%ds), aula 2 vazia"%dur)
