# 🎓 Papiro Reverso — Plataforma de estudos para concursos

## ▶ Como abrir
1. Extraia o .zip numa pasta simples (ex.: `C:\papiro_reverso`).
2. Dê dois cliques em **`Iniciar.bat`**. Na primeira vez ele prepara tudo sozinho (precisa de internet e do **Python 3.13**; veja abaixo).
3. O navegador abre em **`http://localhost:8000/plataforma`**.

## 🖥️ A plataforma (`/plataforma`)
- **Esquerda:** capa (mini imagem) acima do título de cada vídeo, com barra de progresso e tempo assistido. No topo, a barra **Sua evolução** (% do conteúdo assistido e aulas concluídas). Voltar o vídeo não faz a barra recuar.
- **Vídeo (YouTube)** com barra própria: ±10 s, velocidade, volume, tela cheia, passo anterior/próximo e marcas amarelas dos passos do mapa.
- **Mapa mental animado sobre o vídeo:** os nós aparecem conforme o professor fala e a câmera acompanha.
  - **Estrutura:** vem do texto da aula (HTML/PDF/imagem do TEC), sem precisar de IA, ou do mapa da IA quando existir.
  - **Tempos:** se a aula foi transcrita (Whisper), cada nó é ligado ao trecho certo do vídeo (nunca "volta no tempo"). Sem transcrição, são estimados pelo tamanho do texto.
  - **Tamanho:** fixo em 1/4 do vídeo, **expandido** sobre o vídeo (⤢) ou minimizado (_). Arraste pelo título e redimensione pelos cantos de baixo.
  - **Zoom:** botões **+ −**, roda do mouse, Ctrl+roda; arraste para mover; 🎯 centraliza. Clique num nó para o vídeo pular para o trecho.
  - **Avançar/voltar passo:** botões ⏮ ⏭, setas ← →, **botões laterais do mouse** e roda (configurável).
- **⚙ Configurações:** mapa (fonte, tempo real/tudo de uma vez, tamanho, câmera), controles (botão lateral do mouse, inverter, roda sobre o mapa / sobre o vídeo, passos por giro), transcrição e IA local.
- **Imagens de mapa mental (Gemini ou outro lugar):** ⚙ → Mapa mental → *Adicionar imagem*. Marque a região de cada passo (*Marcar regiões*), use a *Grade automática* ou *Detectar com IA* (precisa de `GEMINI_API_KEY`). A imagem parada é animada passo a passo: **focar** (destaca a região) ou **revelar** (vai descobrindo a imagem).
- **Material da aula:** botão *Adicionar HTML / PDF / imagem* (PDF precisa ter texto; imagem precisa de OCR) ou ligar a um texto já importado. *Transcrever e analisar* escolhe o modelo do Whisper para aquela aula.
- **Transcrição automática (um clique):** em qualquer aula, **Transcrever e montar o mapa** faz tudo sozinho: instala o componente do Whisper (`faster-whisper`) e baixa o modelo se ainda não existirem (o **Médio, ≈ 480 MB**, ou o que você escolher), baixa o áudio da aula, transcreve mostrando o andamento (`Transcrevendo: 35% (12:40 de 36:10)`) e monta o mapa mental a partir do texto, **sem precisar de IA**. Se houver Ollama/Gemini, a análise com IA é usada também.
- **Whisper (⚙ → Transcrição):** escolha entre **Leve (~145 MB), Médio (~480 MB) e Grande (~1,5 GB)**, com o peso, a barra de progresso, a velocidade e o tempo restante. Depois de baixado mostra quanto ocupa e tem o botão **🗑 Excluir** (libera o espaço) para você baixar outro; dá para manter vários e escolher qual usar (inclusive só para uma aula). Ficam em `modelos/whisper/`. Se a placa de vídeo estiver sem as DLLs do CUDA, o programa usa o processador sozinho.
- **Testar o Whisper no seu computador:** dê dois cliques em **`Testar_Whisper.bat`**. Ele confere o Python, os componentes, o ffmpeg e os modelos, e faz uma transcrição de verdade (de um áudio seu ou de uma frase falada pela voz do Windows), mostrando o texto e a velocidade. Se o `av` (PyAV) instalado for novo demais para o `faster-whisper` (erro `metadata_errors`), o programa decodifica o áudio com o **ffmpeg** no lugar e a transcrição funciona do mesmo jeito.
- **Mapa automático da transcrição (sem IA):** depois de transcrever, o mapa se monta sozinho: divide a fala em tópicos, dá nome a cada um, põe no tempo certo e mostra a explicação e a pegadinha (quando o professor avisa). Com o texto da aula do TEC ou com IA o resultado é melhor; o mapa em texto (acima) dá controle total. Transcrever **não exige mais IA**.
- **Questões durante a aula:** ao fim de cada trecho o vídeo pausa e aparece uma questão (**questões reais de prova** que vêm no texto da aula do TEC, com banca, ano, cargo, gabarito e comentário do professor; e as geradas pela IA, se houver). Você responde, vê o gabarito e continua. Acertos ficam guardados por aula. Ajustes em ⚙ → Questões (ligar/desligar, pausar, sua banca); botão **Treinar agora** abre as questões quando quiser.
- **IA do seu computador (⚙ → IA local):** o programa **procura sozinho** uma IA instalada (Ollama, LM Studio, llama.cpp, Jan; ou o Gemini, se você definir `GEMINI_API_KEY`), mostra o que achou, a memória e a placa de vídeo do seu PC, deixa **testar**, escolher o modelo e **baixar um modelo recomendado** (Leve, Equilibrado ou Forte) com barra de progresso, velocidade e tempo restante. Não precisa instalar nenhuma biblioteca Python: a conversa com a IA é feita direto por HTTP. Se não houver Ollama, o botão leva ao site oficial (gratuito).
- **Professor IA (cartão em cada aula):** com a aula transcrita e uma IA disponível, **✨ Gerar questões e resumo com a IA** lê a transcrição em blocos e cria **resumo, conceitos (com pegadinhas) e questões no estilo da sua banca** (CEBRASPE certo/errado; FGV, FCC e VUNESP A a E; geral A a D). A IA só enxerga o trecho da aula (e o texto do TEC, se houver), recebe questões reais da mesma banca como exemplo de estilo e as questões **sem base no trecho são descartadas**. As questões viram **pop-ups** e entram na **apostila** e no **Anki**. Cada bloco fica em cache: se interromper, continua de onde parou. A IA pode errar: confira. Sem IA, a apostila usa o mapa, um resumo extraído da própria aula e as questões reais do TEC.
- **Ferramentas da aula (abaixo do vídeo):** baixar o **vídeo** (1080p, 720p ou 480p, com áudio) ou **só o áudio** (192k ou 64k), com o peso estimado e barra de progresso real; **apostila em PDF** e **flashcards Anki** montados do mapa e das questões da aula (sem IA); **colar o HTML do TEC** (importa para a aula ou gera o PDF do caderno "TEC CONCURSO"); lista dos arquivos da aula com abrir e 🗑 excluir. Precisa do `ffmpeg` (`winget install ffmpeg`) para juntar vídeo/áudio e gerar MP3.
- **Mapa mental escrito por você, no Bloco de Notas (o mais confiável):** cada vídeo tem uma pasta em `mapas_texto/` com um `mapa.txt`. Na aula, clique em **📝 Abrir no Bloco de Notas** (cartão *Mapa em texto*): ele cria a pasta e o arquivo com instruções. Escreva, por exemplo:
  ```
  0:10 Acentuação > filho Oxitona 1:20
  Acentuação > filho Paroxitona 2:00
  Oxitona > filho Divisão silábica 4:00
  ```
  Salvou (Ctrl+S)? O mapa atualiza sozinho em ~2 s e **cresce conforme o vídeo passa**: cada item surge no tempo que você escreveu. Também aceita recuos no lugar de setas, explicação (depois de `|`) e pegadinha (depois de `!`). Avisos com número de linha aparecem no cartão. Veja `mapas_texto/LEIA-ME.txt` e a pasta de exemplo.
- **Tela inteira:** botão ▣ no mapa cobre o navegador todo (Esc sai); o mapa tem o próprio ▶/⏸ e o tempo.
- **IA local (futuro):** pasta `ia_local/` com um texto explicando o plano. Nada é executado ainda.

A página antiga de índice continua em `/indice`.

---

# 🎓 Papiro Reverso - Plataforma Completa de Estudos para Concursos

Plataforma integrada de videoaulas, simulados adaptativos, mapas mentais interativos e geração de apostilas para concursos públicos.

---

## 🌟 O que a Plataforma oferece:

1. **Player Híbrido (Online ou Uso Local)**:
   - **Online**: Assista diretamente a videoaulas e playlists do YouTube via player IFrame integrado.
   - **Opções de Download Personalizado**:
     - **Vídeo (com áudio integrado)** em 3 resoluções: **1080p (Full HD)**, **720p (HD Padrão)** e **480p (Econômico)**.
     - **Áudio MP3** em 2 tamanhos: **192 kbps (Alta Fidelidade)** e **64 kbps (Super Leve)**.
   - **Player Local Offline**: Execute arquivos de áudio/vídeo baixados diretamente pelo navegador.

2. **Barra Lateral com Progresso em Tempo Real**:
   - Lista todas as aulas da playlist com identificação do canal e duração.
   - Barrinha de progresso azul individual para cada aula com percentual e tempo assistido.
   - Botão para recolher/expandir a barra lateral para modo cinema / tela cheia.

3. **Mapa Mental Interativo & HUD Dinâmico**:
   - **3 Modos de Visualização**:
     1. **⏳ Em Tempo Real**: Os nós nascem e expandem sincronizados com a fala do professor no vídeo.
     2. **🌐 Ver Completo**: Exibe a árvore inteira renderizada para visão panorâmica do assunto.
     3. **👁️ Ocultar Mapa**: Minimiza o HUD para quem prefere foco total apenas no vídeo.
   - **Navegação com Mouse & Teclado**:
     - **Scroll do mouse**: Zoom in / Zoom out suave.
     - **Arrastar do mouse (Pan)**: Navegação livre por qualquer área do mapa.
     - **Setinhas do Teclado (← / →)** ou botões do HUD: Avanço e recuo passo a passo pelos conceitos.
     - **Nós Clicáveis**: Clique em qualquer nó para o vídeo saltar direto para o minuto exato da explicação.

4. **Motor de Questões Pop-Up (Estilo Tablet)**:
   - Pausa automática do vídeo durante a aula nos intervalos configuráveis (20s, 30s, 60s) ou ao término.
   - **Seleção de Banca**: CEBRASPE (Certo/Errado), FGV, FCC, VUNESP e Geral (Múltipla Escolha).
   - Feedback imediato (verde/vermelho) com justificativa pedagógica e **comentário alternativa por alternativa**.
   - Botão "Continuar Aula ▶" para retomar o estudo sem perder o ritmo.

5. **Importador do TEC CONCURSOS**:
   - Cole o código HTML ou importe arquivos `.html`/`.txt` do caderno de questões do TEC Concursos.
   - Gera automaticamente o PDF oficial diagramado: `Apostila_[Nome da Aula]_TEC_CONCURSO.pdf`.

6. **Apostilas Editoriais em PDF & Flashcards Anki**:
   - Geração imediata de apostilas em PDF com layout profissional, quadros "CUIDADO CONCURSEIRO" e tabelas comparativas.
   - Exportação automática de baralhos Anki (`.apkg`) para memorização por repetição espaçada.

---

## 🚀 Como Executar o Projeto

### Pré-requisitos:
- **Python 3.13 (recomendado)**; funciona do 3.10 ao 3.13. **Não use o 3.14 ou mais novo:** o Whisper ainda não tem pacotes para eles. Pode manter os dois instalados: o `Iniciar.bat` escolhe o 3.13 sozinho e recria o ambiente (`.venv`) se ele tiver sido criado com um Python incompatível
- (Opcional) FFmpeg instalado no PATH do Windows para mesclagem de vídeo/áudio

### Instalação das dependências:
```bash
pip install -r requirements.txt
```

### Iniciar a Plataforma:
- **No Windows**: Duplo clique em `Iniciar_Plataforma.bat`
- **Ou pelo terminal**:
```bash
python iniciar_plataforma.py
```
A plataforma abrirá automaticamente no seu navegador padrão em: `http://localhost:8000`.

---

## 🧠 Etapa 1 — Transcrição precisa + Aula do TEC + Análise em blocos (com cache)

**Fluxo:** `vídeo → Whisper (com o vocabulário do TEC) → blocos com tempo → IA por bloco (já com o trecho do TEC) → análise final → cache`

- `papiro.db` (SQLite) liga **aula do YouTube ↔ transcrição com timestamps ↔ texto do TEC ↔ análises**.
- A aula inteira é analisada (antes só os primeiros 8.000 caracteres). Cada bloco fica em cache: se cair a luz ou a IA falhar no bloco 5, a próxima execução continua do bloco 5.
- Trocar de banca reaproveita os blocos; só a etapa final é refeita.

### Trazendo as aulas do TEC
1. Salve a página com a extensão **SingleFile** (HTML) e/ou o print de página inteira.
2. Coloque em `tec_inbox/` (ou em `tec_inbox/<conta>/` para separar por conta).
3. `POST /api/tec/varrer` importa tudo e tenta vincular sozinho à aula do YouTube pelo título.
   Pendentes: `GET /api/tec/lista?pendentes=true` → `POST /api/tec/vincular`.
4. Alternativa: `POST /api/tec/importar` com o HTML colado.

### Preparar uma aula
`POST /api/aula/{video_id}/preparar` (baixa o áudio se faltar, transcreve, analisa) · acompanhe em `GET /api/aula/{video_id}/status`.

### Índice do TEC + contas por pasta  →  abra `http://localhost:8000/indice`
- **Conta = pasta:** `contas/<login>/`. Cadastre pelo botão **+ Conta** da página (ou `python tec_contas.py adicionar <login>`) **ou à mão**: crie a pasta com o nome do login e coloque `senha.txt` (só a senha) ou `credenciais.json` (`{"usuario":"...","senha":"..."}`). Pode ter várias pastas.
  ⚠️ A senha fica em **texto puro** nessa pasta, só no seu PC. `contas/` já está no `.gitignore`; não coloque no Drive/OneDrive.
- **Índice:** a árvore "Teoria – Índice" do TEC vem junto em qualquer HTML salvo pelo SingleFile. Cada importação só **acrescenta** itens. Clique numa aula para ver **Vídeo** (YouTube embutido), **Aula (HTML)**, **PDF** e **Imagem**. Selos V/H/P mostram o que já existe.
- **Colocando arquivos:** jogue HTML/PNG/PDF das extensões em `contas/<login>/entrada/` e clique **Sincronizar pasta**: tudo é organizado em `contas/<login>/aulas/<id>_<titulo>/aula.html|png|pdf`, o texto é importado e ligado ao vídeo.
- **Vídeo:** cole o link do YouTube da aula na aba Vídeo (ou o robô tenta achar). Daí o botão "Preparar aula" transcreve e analisa junto com o texto do TEC.
- **Robô diário (opcional, não testado no site):** `python tec_robo.py --visivel` na 1ª vez. Veja o cabeçalho do arquivo e preencha `tec_robo_config.json`.

### Variáveis úteis
`WHISPER_MODEL` (padrão `small`; `medium`/`large-v3` se tiver GPU) · `OLLAMA_NUM_CTX` (padrão 8192) · `BLOCO_CHARS` (padrão 5500) · `TRANSCRICAO_PREFERIR_LEGENDA=1` (usa legenda do YouTube em vez do Whisper).
