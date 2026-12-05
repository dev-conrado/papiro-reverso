import os
from pathlib import Path

# Diretórios base
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

DIR_AUDIO = OUTPUT_DIR / "audios"
DIR_VIDEOS = OUTPUT_DIR / "videos"
DIR_TRANSCRICOES = OUTPUT_DIR / "transcricoes"
DIR_PDFS = OUTPUT_DIR / "apostilas_pdf"
DIR_ANKI = OUTPUT_DIR / "anki"
DIR_MAPAS = OUTPUT_DIR / "mapas_mentais"

for d in [DIR_AUDIO, DIR_VIDEOS, DIR_TRANSCRICOES, DIR_PDFS, DIR_ANKI, DIR_MAPAS]:
    d.mkdir(parents=True, exist_ok=True)

# Bancas suportadas
BANCAS_DISPONIVEIS = [
    "CEBRASPE (Certo/Errado)",
    "FGV (Casos Práticos - A a E)",
    "FCC (Letra de Lei e Súmulas - A a E)",
    "VUNESP (Objetiva e Direta - A a E)",
    "GERAL (Múltipla Escolha - A a D)"
]
BANCA_PADRAO = "CEBRASPE (Certo/Errado)"

# Configurações do Whisper
# 'base' erra muito termo tecnico; 'small' e o minimo recomendado; 'medium'/'large-v3' se tiver GPU
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_MOTOR = os.getenv("WHISPER_MOTOR", "auto")  # auto | faster | openai
# Legenda automatica do YouTube costuma ser pior que o Whisper; so use se quiser rapidez
PREFERIR_LEGENDA = os.getenv("TRANSCRICAO_PREFERIR_LEGENDA", "0") == "1"

# Configurações de IA para Análise Pedagógica
# Provedor: 'ollama' (offline/gratuito) ou 'gemini' (API)
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Pasta onde as extensoes (SingleFile / print) salvam as aulas do TEC Concursos.
# Subpastas viram o nome da conta: tec_inbox/conta_maria/Acentuacao.html
DIR_TEC_INBOX = BASE_DIR / "tec_inbox"
DIR_TEC_INBOX.mkdir(parents=True, exist_ok=True)

# Tamanho de cada bloco enviado a IA (caracteres de transcricao) e janela de contexto do Ollama
BLOCO_CHARS = int(os.getenv("BLOCO_CHARS", "5500"))
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))

# Uma pasta por conta do TEC: contas/<login>/  (credenciais, aulas baixadas, sessao do navegador)
DIR_CONTAS = BASE_DIR / "contas"
DIR_CONTAS.mkdir(parents=True, exist_ok=True)

# Plataforma: modelos do Whisper instalados, dados dos mapas mentais (imagens/regioes) e a pasta da IA local (futuro)
DIR_MODELOS_WHISPER = BASE_DIR / "modelos" / "whisper"
DIR_DADOS_MAPAS = BASE_DIR / "dados_mapas"
DIR_IA_LOCAL = BASE_DIR / "ia_local"
for _d in (DIR_MODELOS_WHISPER, DIR_DADOS_MAPAS, DIR_IA_LOCAL):
    _d.mkdir(parents=True, exist_ok=True)

# Mapas mentais escritos a mao: uma pasta por video, com um mapa.txt editavel no Bloco de Notas
DIR_MAPAS_TEXTO = BASE_DIR / "mapas_texto"
DIR_MAPAS_TEXTO.mkdir(parents=True, exist_ok=True)
