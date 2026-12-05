"""
TESTE DO WHISPER NO SEU COMPUTADOR  (de dois cliques em Testar_Whisper.bat)

Confere, em ordem: Python, componentes (faster-whisper, ctranslate2, av...), ffmpeg, modelos baixados, placa de video
e faz uma TRANSCRICAO DE VERDADE de um trecho de audio, mostrando o texto e a velocidade.

  python testar_whisper.py                 usa um audio da pasta output/audios (se houver) ou gera uma frase com a voz do Windows
  python testar_whisper.py meu_audio.mp3   usa o arquivo que voce indicar
  python testar_whisper.py --modelo small  escolhe o modelo (base = Leve, small = Medio, medium = Grande)
"""
import importlib.metadata as md
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
OK, FALHA, AVISO = "  [ OK ]", "  [FALHA]", "  [ ! ]"
resultado = {"falhas": 0}


def linha(tipo, msg):
    if tipo == FALHA:
        resultado["falhas"] += 1
    print(f"{tipo} {msg}")


def versao(pacote):
    try:
        return md.version(pacote)
    except md.PackageNotFoundError:
        return None


def sintetizar_frase(destino: Path) -> bool:
    """Gera um WAV falado com a voz do Windows (System.Speech). Funciona sem internet."""
    if not sys.platform.startswith("win"):
        return False
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          f"$s.SetOutputToWaveFile('{destino}'); "
          "$s.Speak('A acentuação gráfica das palavras oxítonas, paroxítonas e proparoxítonas é cobrada em concursos públicos.'); $s.Dispose()")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True, timeout=60)
        return destino.exists() and destino.stat().st_size > 2000
    except Exception:  # noqa: BLE001
        return False


def escolher_audio(args):
    if args:
        p = Path(args[0])
        return p if p.exists() else None
    for sub in ("audios", "."):
        for ext in ("*.mp3", "*.m4a", "*.wav"):
            achados = sorted((RAIZ / "output" / sub).glob(ext)) if sub != "." else []
            if achados:
                return achados[0]
    return None


def main(argv):
    modelo = "base"
    if "--modelo" in argv:
        modelo = argv[argv.index("--modelo") + 1]
        argv = [a for a in argv if a not in ("--modelo", modelo)]
    print("=" * 62 + "\n  TESTE DO WHISPER\n" + "=" * 62)

    v = sys.version_info
    print(f"\n1) Python {v.major}.{v.minor}.{v.micro}")
    if (3, 10) <= v[:2] <= (3, 13):
        linha(OK, "versao compativel (o recomendado e o 3.13)")
    else:
        linha(FALHA, "o Whisper ainda nao funciona nesta versao. Instale o Python 3.13 e de dois cliques em Iniciar.bat.")

    print("\n2) Componentes")
    for pac in ("faster-whisper", "ctranslate2", "av", "onnxruntime", "numpy", "huggingface-hub"):
        ver = versao(pac)
        linha(OK if ver else FALHA, f"{pac} {ver or 'NAO instalado'}")
        if pac == "av" and ver and int(ver.split(".")[0]) >= 14:
            linha(AVISO, f"av {ver} e novo demais para o faster-whisper: o programa decodifica o audio com o ffmpeg no lugar (funciona normalmente)")
    if not importlib.util.find_spec("faster_whisper"):
        print("\n  O faster-whisper nao esta instalado. Dentro do programa, o botao de transcrever instala sozinho;\n"
              "  ou de dois cliques em Instalar_Transcricao.bat.")
        return 1

    print("\n3) ffmpeg (extrai o audio dos videos)")
    linha(OK if shutil.which("ffmpeg") else AVISO, "ffmpeg no PATH" if shutil.which("ffmpeg") else
          "ffmpeg nao encontrado: instale com  winget  install ffmpeg  (so e preciso para baixar audio de videos)")

    print("\n4) Modelos baixados")
    import whisper_modelos as wm
    inst = [m for m in wm.estado()["modelos"] if m["instalado"]]
    for m in inst:
        linha(OK, f"{m['nome']} ({m['id']}) ocupa {m['ocupa'] / 1e6:.0f} MB")
    if not inst:
        linha(AVISO, f"nenhum modelo baixado ainda: vou baixar o '{modelo}' agora (precisa de internet)")
    elif not any(m["id"] == modelo for m in inst):
        modelo = next((m["id"] for m in inst if m["ativo"]), inst[0]["id"])
        print(f"  usando o modelo instalado '{modelo}'")
    try:
        wm.garantir(modelo, lambda e: print(f"  baixando {e['id']}: {e.get('progresso') or 0}% ...", end="\r"))
    except Exception as e:  # noqa: BLE001
        linha(FALHA, f"nao consegui baixar o modelo: {e}")
        return 1

    print("\n5) Carregando o modelo e verificando a placa de video")
    import transcriber
    t0 = time.time()
    try:
        m = transcriber._carregar_faster(modelo)
    except Exception as e:  # noqa: BLE001
        linha(FALHA, f"erro ao carregar o modelo: {e}")
        return 1
    disp = getattr(getattr(m, "model", None), "device", "cpu")
    linha(OK, f"modelo carregado em {time.time() - t0:.1f} s, rodando em: {'PLACA DE VIDEO (CUDA)' if disp == 'cuda' else 'processador (CPU)'}")

    print("\n6) Transcricao de verdade")
    audio = escolher_audio(argv)
    gerado = None
    if audio is None:
        gerado = Path(tempfile.gettempdir()) / "papiro_teste_fala.wav"
        if sintetizar_frase(gerado):
            audio = gerado
            print("  (usei uma frase falada pela voz do Windows)")
    if audio is None:
        linha(AVISO, "nao achei audio para testar. Rode:  python testar_whisper.py caminho\\do\\audio.mp3")
        return 0 if resultado["falhas"] == 0 else 1
    print(f"  audio: {audio.name}")
    t0 = time.time()
    try:
        try:
            gen, info = transcriber.transcrever_arquivo(m, audio, language="pt", vad_filter=True, clip_timestamps="0,60")    # so o 1o minuto
        except TypeError as e:
            if "clip_timestamps" not in str(e):
                raise
            gen, info = transcriber.transcrever_arquivo(m, audio, language="pt", vad_filter=True)       # faster-whisper antigo: sem recorte
        textos = [(s.start, s.text.strip()) for s in gen]
    except Exception as e:  # noqa: BLE001
        linha(FALHA, f"erro na transcricao: {e}")
        return 1
    gasto = time.time() - t0
    dur = float(getattr(info, "duration", 0) or 0)
    for ini, tx in textos[:6]:
        print(f"   [{int(ini) // 60}:{int(ini) % 60:02d}] {tx}")
    if len(textos) > 6:
        print(f"   ... (+{len(textos) - 6} trechos)")
    if textos:
        linha(OK, f"transcreveu {len(textos)} trecho(s) em {gasto:.1f} s" + (f" (audio de {dur:.0f} s)" if dur else ""))
    else:
        linha(AVISO, "nenhum texto reconhecido (o audio tem fala?)")
    print("\n" + ("TUDO CERTO: o Whisper funciona neste computador." if resultado["falhas"] == 0 else "Houve falhas: veja as linhas [FALHA] acima."))
    return 0 if resultado["falhas"] == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(1)
