"""Sobe o servidor do Papiro Reverso e abre o navegador direto no indice quando ele estiver pronto."""
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
os.chdir(RAIZ)
sys.path.insert(0, str(RAIZ))

HOST = "127.0.0.1"
PORTA = int(os.getenv("PAPIRO_PORTA", "8000"))
URL = f"http://localhost:{PORTA}/plataforma"


def porta_ocupada() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, PORTA)) == 0


def servidor_responde() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def abrir_navegador():
    if os.getenv("PAPIRO_SEM_NAVEGADOR"):
        print(f"  (navegador nao aberto por PAPIRO_SEM_NAVEGADOR) Endereco: {URL}", flush=True)
    else:
        webbrowser.open(URL)


def abrir_quando_pronto(limite_segundos: int = 90):
    fim = time.time() + limite_segundos
    while time.time() < fim:
        if servidor_responde():
            print(f"\n  Pronto! Abrindo {URL}\n  Para encerrar o programa, feche esta janela.\n", flush=True)
            abrir_navegador()
            return
        time.sleep(0.5)
    print(f"\n  O servidor demorou para responder. Tente abrir {URL} manualmente.", flush=True)


def main() -> int:
    print("=" * 62)
    print("  PAPIRO REVERSO - plataforma de estudos para concursos")
    print("=" * 62)
    if porta_ocupada():
        if servidor_responde():
            print("\n  O programa ja esta aberto. Abrindo o navegador...")
            abrir_navegador()
            return 0
        print(f"\n  A porta {PORTA} esta sendo usada por outro programa.")
        print("  Feche-o, ou rode de novo com outra porta (no terminal:  set PAPIRO_PORTA=8001).")
        return 1
    try:
        import uvicorn
    except ImportError:
        print("\n  Faltam componentes. De dois cliques em Iniciar.bat (ele instala sozinho).")
        return 1
    print(f"\n  Iniciando o servidor em {URL} ...", flush=True)
    threading.Thread(target=abrir_quando_pronto, daemon=True).start()
    uvicorn.run("server:app", host=HOST, port=PORTA, reload=False, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
