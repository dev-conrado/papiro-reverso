# Papiro Reverso: contexto para continuar o projeto em outra IA

Cole este arquivo (ou o conteúdo dele) na primeira mensagem, junto com a pasta do projeto. Para IAs que editam a pasta
direto (Gemini CLI, Cursor, VS Code com Copilot/Gemini Code Assist, Claude Code) isso basta; em chat de navegador, anexe
`server.py`, `static/plataforma.html` e só os módulos que a tarefa tocar.

## O que é
Plataforma local para estudar para concursos com aulas do YouTube. Roda no Windows em `http://localhost:8000` (clique em `Iniciar.bat`).
FastAPI + SQLite (`papiro.db`) + yt-dlp + faster-whisper; IA opcional (Ollama/Gemini). Interface em português do Brasil, uma página única
(`static/plataforma.html`, HTML+CSS+JS sem build). **Python 3.13** (3.10 a 3.13; o Whisper não funciona no 3.14+).

## Regras do usuário (respeitar sempre)
- Usuário iniciante, no Windows: tudo deve funcionar com **um clique**, sem terminal, sem instalar coisas à mão; mensagens de erro em português e com a solução.
- Nunca pedir login/senha pelo chat; credenciais do TEC ficam em `contas/<login>/` (não enviar essa pasta para ninguém).
- Dizer com honestidade o que foi testado e o que não foi. Não inventar conteúdo (questões, textos) que não venha da aula.
- Mudanças pequenas e testadas; manter o que já funciona (veja "Não quebrar").

## Fluxo principal
1. **Transcrever e montar o mapa** (`rotas_conhecimento.preparar_aula`): baixa o modelo do Whisper se faltar (`whisper_modelos.garantir`), baixa o áudio, transcreve (`transcriber`), salva no banco e monta o mapa. Sem IA, o mapa sai de `mapa_automatico.gerar` (tópicos por mudança de vocabulário).
2. **Mapa mental** (`mapa_mental.montar_mapa`): fontes por prioridade: **arquivo de texto do usuário** (`mapas_texto/<titulo> [<idVideo>]/mapa.txt`) > IA > texto da aula do TEC > transcrição. Cada nó tem `timestamp`; a tela mostra os nós conforme o vídeo passa.
3. **Questões em pop-up** (`questoes_aula`): questões reais que vêm no texto do TEC, mostradas ao fim do trecho certo; respostas em `respostas_questoes.json`.
4. **Ferramentas da aula**: baixar vídeo/áudio (`downloads_aula`), apostila PDF e Anki sem IA (`apostila_dados`), colar HTML do TEC.

## Arquivos
| arquivo | o que faz |
|---|---|
| `ai_processor.py` | (sem descricao) |
| `anki_exporter.py` | (sem descricao) |
| `apostila_dados.py` | Monta os dados da APOSTILA (PDF) e dos FLASHCARDS (Anki) de uma aula sem precisar de IA: |
| `banco.py` | Banco de dados local (SQLite) do Papiro Reverso. |
| `bootstrap.py` | Prepara o ambiente do Papiro Reverso. Chamado pelo Iniciar.bat (voce nao precisa rodar a mao). |
| `chunker.py` | Divide a transcricao em BLOCOS com marcacao de tempo e liga cada bloco aos trechos mais |
| `config.py` | (sem descricao) |
| `downloader.py` | (sem descricao) |
| `downloads_aula.py` | Baixar o video (1080p / 720p / 480p, com audio) ou so o audio (192k / 64k) de uma aula, com progresso real, |
| `gui.py` | (sem descricao) |
| `ia_estudo.py` | PROFESSOR IA (especialista em concursos): gera RESUMO, CONCEITOS (com pegadinhas) e QUESTOES no estilo da banca |
| `ia_provedores.py` | IA DO COMPUTADOR: detecta e usa a IA que ja estiver instalada, SEM instalar bibliotecas (so HTTP). |
| `ingestor.py` | Entrada das aulas do TEC Concursos no banco. |
| `iniciar_plataforma.py` | Sobe o servidor do Papiro Reverso e abre o navegador direto no indice quando ele estiver pronto. |
| `main.py` | (sem descricao) |
| `mapa_automatico.py` | MAPA MENTAL AUTOMATICO A PARTIR DA TRANSCRICAO (sem IA, so Python). |
| `mapa_mental.py` | Mapa mental da plataforma. |
| `mapa_texto.py` | MAPA MENTAL ESCRITO A MAO (arquivo de texto, um por video). |
| `mindmap_generator.py` | (sem descricao) |
| `pdf_builder.py` | (sem descricao) |
| `pipeline_analise.py` | Analise pedagogica da AULA INTEIRA, em blocos, com cache. |
| `plataforma_config.py` | Configuracoes da plataforma (painel de configuracao). Guardadas em config_plataforma.json. |
| `questoes_aula.py` | Questoes da aula para os pop-ups durante o video. |
| `rotas_conhecimento.py` | Rotas da Etapa 1: transcricao precisa + aula do TEC + analise em blocos com cache. |
| `rotas_ia.py` | Rotas da IA do computador: detectar, escolher modelo, testar, baixar modelo (Ollama) e o Professor IA de cada aula. |
| `rotas_indice.py` | Rotas do Indice do TEC: arvore de aulas, viewer (video + HTML/PDF/PNG), contas e robo. |
| `rotas_plataforma.py` | Rotas da plataforma: pagina, configuracoes, mapa mental (+ imagens), material da aula, modelos do Whisper e IA local. |
| `server.py` | (sem descricao) |
| `storage.py` | (sem descricao) |
| `tec_biblioteca.py` | Organiza os arquivos de cada conta e liga tudo ao indice: |
| `tec_contas.py` | Contas do TEC Concursos = PASTAS. |
| `tec_indice.py` | Indice do TEC Concursos ("Teoria - Indice", a arvore ao lado da aula). |
| `tec_lesson_parser.py` | Le a AULA EM TEXTO do TEC Concursos (HTML salvo pelo SingleFile, ou copiado pelo navegador) |
| `tec_parser.py` | (sem descricao) |
| `tec_robo.py` | Robo diario do TEC Concursos (uma ou varias contas = pastas em contas/). |
| `testar_whisper.py` | TESTE DO WHISPER NO SEU COMPUTADOR (de dois cliques em Testar_Whisper.bat) |
| `transcriber.py` | Transcricao PRECISA com timestamps. |
| `whisper_modelos.py` | Modelos do Whisper: escolher, baixar (com progresso real), ter varios instalados, remover e definir o padrao. |

Frontend: `static/plataforma.html` (toda a interface), `static/indice.html` (índice do TEC).

## Rotas da API
- GET /
- GET /arquivos/{conta}/{pasta}/{nome}
- GET /classico
- GET /indice
- GET /midia/mapas/{video_id}/{arquivo}
- GET /plataforma
- POST /api/aula/{video_id}/preparar, GET /api/aula/{video_id}/status, POST /api/aula/{video_id}/ia/gerar, GET /api/aula/{video_id}/ia/status, POST /api/aula/{video_id}/ia/limpar, GET /api/aula/{video_id}/mapa, GET /api/aula/{video_id}/mapa/imagens, POST /api/aula/{video_id}/mapa/imagens, POST /api/aula/{video_id}/mapa/imagens/{img_id}/passos, POST /api/aula/{video_id}/mapa/imagens/{img_id}/ativar, POST /api/aula/{video_id}/mapa/imagens/{img_id}/excluir, POST /api/aula/{video_id}/mapa/imagens/{img_id}/detectar, GET /api/aula/{video_id}/material, POST /api/aula/{video_id}/material, POST /api/aula/{video_id}/material/arquivo, GET /api/aula/{video_id}/mapa-texto, POST /api/aula/{video_id}/mapa-texto, POST /api/aula/{video_id}/mapa-texto/validar, POST /api/aula/{video_id}/mapa-texto/criar, POST /api/aula/{video_id}/mapa-texto/abrir, GET /api/aula/{video_id}/mapa/versao, GET /api/aula/{video_id}/arquivos, POST /api/aula/{video_id}/download, GET /api/aula/{video_id}/download/status, POST /api/aula/{video_id}/arquivos/excluir, POST /api/aula/{video_id}/apostila, POST /api/aula/{video_id}/anki, GET /api/aula/{video_id}/questoes, POST /api/aula/{video_id}/questoes/resposta, GET /api/aula/{video_id}/conteudo, POST /api/aula/{video_id}/gerar_pdf, POST /api/aula/{video_id}/gerar_anki, POST /api/aula/{video_id}/baixar, POST /api/aula/{video_id}/baixar_personalizado
- POST /api/configuracoes
- GET /api/ia/status, POST /api/ia/config, POST /api/ia/testar, POST /api/ia/ligar-ollama, POST /api/ia/baixar-modelo, GET /api/ia/baixar-modelo/status
- GET /api/ia-local
- GET /api/indice, GET /api/indice/no/{chave}, POST /api/indice/importar, POST /api/indice/no/{chave}/video
- GET /api/plataforma/config, POST /api/plataforma/config
- POST /api/playlist/carregar, GET /api/playlist/dados
- POST /api/progresso
- POST /api/tec/importar, POST /api/tec/varrer, GET /api/tec/lista, POST /api/tec/vincular, GET /api/tec/contas, POST /api/tec/contas, POST /api/tec/contas/sincronizar, POST /api/tec/robo/rodar, GET /api/tec/robo/log, POST /api/tec/gerar_pdf
- GET /api/whisper/modelos, POST /api/whisper/instalar, POST /api/whisper/remover, POST /api/whisper/ativar

## IA (Ollama etc.) e Professor IA
- `ia_provedores.py` detecta Ollama (porta 11434), LM Studio/llama.cpp/Jan (API da OpenAI local) e Gemini (REST) **só com HTTP**: não depende das bibliotecas `ollama`/`google-genai`. `ai_processor.chamar_ia_json` usa isso (o pipeline em blocos continua igual).
- `ia_estudo.py` ("Professor IA"): blocos de ~3800 caracteres, prompt de professor de concursos, formato por banca, filtro de ancoragem (descarta questão sem base no trecho), cache por bloco, resultado em `dados_mapas/<video>/estudo_ia.json`. Alimenta `questoes_aula` (pop-ups) e `apostila_dados` (PDF/Anki).
- Modelos sugeridos em `ia_provedores.RECOMENDADOS` (llama3.2:3b, qwen2.5:7b, qwen2.5:14b); qualquer modelo instalado no Ollama funciona. A qualidade real de modelos pequenos em questões de concurso **não foi medida**: revisar as questões geradas.

## Não quebrar
- Arquivos de código em **UTF-8** (a etapa7 veio com `transcriber.py` em Windows-1252; já corrigido).
- `.bat` em CRLF, só ASCII, sem BOM (acentos quebram no cmd). `Iniciar.bat` escolhe o Python 3.13 e recria `.venv` se for incompatível.
- **PyAV:** `faster-whisper` 1.2.x chama `av.open(..., metadata_errors=...)`, removido nas versões novas do `av` (erro visto com av 19). O instalador fixa `av<14` e `transcriber.transcrever_arquivo` decodifica com o ffmpeg se o erro aparecer. Todo `modelo.transcribe` deve passar por ele.
- O teste de CUDA em `transcriber._carregar_faster` usa `encode` com formato `(n_mels, 3000)`; se falhar, cai para CPU int8.
- Prioridade das fontes do mapa (acima); um `mapa.txt` só com a raiz (modelo virgem) não bloqueia as outras fontes.
- Pastas pessoais fora do Git/zip: `.venv`, `contas`, `papiro.db`, `modelos`, `output`, `dados_mapas`, `respostas_questoes.json`.

## Como testar
Na pasta `tests/` há o que foi usado: módulos de mentira (`stub2`, inclusive um `faster_whisper` que reproduz uma transcrição), servidor de teste (`stub_srv.py`), teste de backend (`test_back.py`) e teste no navegador com Playwright (`t_whisper_ui.js`).
Os caminhos apontam para `/tmp` e `/mnt/user-data` (ambiente Linux onde foram criados): ajuste antes de usar. Não testado em máquina real: transcrição com modelo de verdade, download real do Hugging Face/YouTube, geração real de PDF/Anki, execução dos `.bat`.

## Ideias para depois
- **Compartilhar entre amigos (função secundária, anotada pelo usuário):** quem tem PC forte transcreve com o Whisper, gera mapa/questões com IA e **exporta um pacote da aula** (zip/JSON com transcrição, mapa, `estudo_ia.json`, questões); quem tem PC fraco **importa** e tudo aparece. Formatos simples e gratuitos: arquivo `.papiro.zip` enviado por WhatsApp/Google Drive/Dropbox, ou uma **pasta compartilhada** (Google Drive para computador) que o programa lê e mescla pelo código do vídeo (vale o mais novo). Exportar também o **banco de questões** (JSONL) serviria de base para treinar um modelo depois.
- **IA realmente especialista em concursos:** hoje é prompt + material da aula + questões reais como exemplo. Próximos passos: busca nos PDFs/HTML do TEC (RAG) para a IA citar a fonte; juntar o banco de questões reais (TEC) e, no PC forte, afinar um modelo (LoRA) com ele.
Captura automática "Baixar aula em texto" pelo Chrome já logado no TEC; robô de login diário; mapa em janela separada; IA local que faça perguntas ao aluno.
