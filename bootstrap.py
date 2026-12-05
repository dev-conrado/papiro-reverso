"""
Prepara o ambiente do Papiro Reverso. Chamado pelo Iniciar.bat (voce nao precisa rodar a mao).

  python bootstrap.py              confere e instala o que faltar de requirements.txt
  python bootstrap.py --pip        atualiza o pip (feito 1 vez, ao criar o ambiente)
  python bootstrap.py --transcricao  idem, com requirements-transcricao.txt (opcional, pesado)
  python bootstrap.py --verificar  so lista o que falta, sem instalar
Codigo de saida: 0 = tudo certo, 1 = falhou (mensagem em portugues), 2 = Python antigo.
"""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
MODULO_DO_PACOTE = {"yt-dlp": "yt_dlp", "fpdf2": "fpdf", "beautifulsoup4": "bs4", "google-genai": "google.genai",
                    "faster-whisper": "faster_whisper", "openai-whisper": "whisper", "pillow": "PIL"}


def ler_requisitos(arquivo: Path) -> list:
    saida = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#")[0].strip()
        if linha:
            saida.append(linha)
    return saida


def _nome(req: str) -> str:
    return re.split(r"[<>=!~\[; ]", req, maxsplit=1)[0].lower()


def instalado(req: str) -> bool:
    n = _nome(req)
    modulo = MODULO_DO_PACOTE.get(n, n.replace("-", "_"))
    try:
        return importlib.util.find_spec(modulo) is not None
    except (ImportError, ValueError):
        return False


def faltando(reqs: list) -> list:
    return [r for r in reqs if not instalado(r)]


def pip(*args) -> int:
    return subprocess.call([sys.executable, "-m", "pip", "--disable-pip-version-check", *args])


def main(argv: list) -> int:
    if sys.version_info < (3, 10):
        print("  Este programa precisa do Python 3.10 ou mais novo (voce tem %d.%d)." % sys.version_info[:2])
        return 2
    if sys.version_info[:2] > (3, 13):
        print("  AVISO: voce esta no Python %d.%d. A transcricao (Whisper) ainda nao funciona no 3.14 ou mais novo;" % sys.version_info[:2])
        print("         instale o Python 3.13 (pode manter os dois) e de dois cliques em Iniciar.bat de novo.\n")
        if "--transcricao" in argv:
            return 2
    if "--pip" in argv:
        pip("install", "--upgrade", "pip", "-q")          # falha aqui nao impede de continuar
        return 0
    arquivo = RAIZ / ("requirements-transcricao.txt" if "--transcricao" in argv else "requirements.txt")
    reqs = ler_requisitos(arquivo)
    falta = faltando(reqs)
    if "--verificar" in argv:
        print("faltando:", ", ".join(falta) if falta else "nada")
        return 1 if falta else 0
    if not falta:
        print("  Componentes ok.")
        return 0
    print(f"  Instalando {len(falta)} componente(s): {', '.join(_nome(r) for r in falta)}")
    print("  (so na primeira vez; precisa de internet e pode levar alguns minutos)\n")
    rc = pip("install", "--retries", "3", "--timeout", "30", *falta)
    ainda = faltando(reqs)
    if rc != 0 or ainda:
        print("\n  Nao consegui instalar: " + ", ".join(_nome(r) for r in (ainda or falta)))
        print("  O que fazer: 1) confira a conexao com a internet; 2) desligue VPN/antivirus por um minuto;")
        print("               3) de dois cliques em Iniciar.bat de novo (ele continua de onde parou).")
        return 1
    print("\n  Instalacao concluida.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
