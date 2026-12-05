import sys, os, subprocess
subprocess.run("rm -rf /tmp/plattest && cp -r /home/claude/plat /tmp/plattest && cd /tmp/plattest && rm -rf papiro.db* dados_mapas modelos mapas_texto/*AAAA* config_plataforma.json dados_plataforma.json respostas_questoes.json output tec_inbox __pycache__ contas && mkdir -p modelos/whisper && : > /tmp/fw_log.txt",shell=True,check=True)
os.chdir('/tmp/plattest'); sys.path.insert(0,'.')
import banco, storage
aulas=[{"id":"AAAAAAAAAA1","indice":1,"titulo":"Aula 01 - Ortografia: regras gerais","duracao":1807,"url_youtube":"x","arquivo_local":None,"baixado":False},
       {"id":"AAAAAAAAAA2","indice":2,"titulo":"Aula 02 - Crase","duracao":900,"url_youtube":"x","arquivo_local":None,"baixado":False}]
storage.salvar_playlist("https://youtube.com/playlist?list=TESTE","Português - Gramática",aulas)
for a in aulas: banco.garantir_aula(a['id'],a['titulo'],duracao=a['duracao'])
print("ambiente pronto: 2 aulas, sem transcricao, sem modelo, sem texto")
