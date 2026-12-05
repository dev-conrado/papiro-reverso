#!/bin/bash
cd /tmp
export PYTHONPATH=/tmp/w/sp:/tmp/stub2
novo() { rm -rf /tmp/plattest && cp -r /home/claude/plat /tmp/plattest && cd /tmp/plattest && rm -rf papiro.db* dados_mapas modelos output config_plataforma.json dados_plataforma.json respostas_questoes.json logs mapas_texto/*AAAA* && mkdir -p modelos/whisper && cd /tmp; }
echo "### test_ia.py";  novo; timeout 200 python3 /tmp/test_ia.py 2>&1 | grep -E "^  OK|FALHA" | awk '/FALHA/{f++} /OK/{o++} END{print o" OK, "f+0" falhas"}'; novo; timeout 200 python3 /tmp/test_ia.py 2>&1 | grep FALHA
echo "### test_ia2.py (PDF e Anki reais)"; novo; timeout 120 python3 /tmp/test_ia2.py 2>&1 | grep -E "^  OK|FALHA" | awk '/FALHA/{f++} /OK/{o++} END{print o" OK, "f+0" falhas"}'
echo "### test_back.py (Whisper automatico)"; novo; timeout 200 python3 /tmp/test_back.py 2>&1 | grep -E "^  OK|FALHA" | awk '/FALHA/{f++} /OK/{o++} END{print o" OK, "f+0" falhas"}'
echo "### test_av.py (PyAV quebrado, ffmpeg real)"; novo; timeout 100 python3 /tmp/test_av.py 2>&1 | grep -E "^  OK|FALHA" | awk '/FALHA/{f++} /OK/{o++} END{print o" OK, "f+0" falhas"}'
echo "### navegador: Whisper um clique"; /tmp/rodar.sh t_whisper_ui.js "whisper" 150 /tmp/setup3.py
echo "### navegador: IA + Professor IA + apostila"; /tmp/rodar.sh t_ia_ui.js "ia" 240 /tmp/setup4.py; grep "FALHA\|erros JS" /tmp/r_t_ia_ui.js.txt /tmp/r_t_whisper_ui.js.txt
echo FIM
