"""
Contas do TEC Concursos = PASTAS.

    contas/
      meu.login@email.com/            <- nome da pasta = login
        credenciais.json              <- {"usuario": "...", "senha": "..."}   (ou veja abaixo)
        senha.txt                     <- alternativa: so a senha, 1 linha (o login e o nome da pasta)
        entrada/                      <- jogue aqui o HTML / PNG / PDF salvos pelas extensoes
        aulas/<id>_<titulo>/          <- aula.html, aula.png, aula.pdf, videoaula.html (organizado sozinho)
        sessao/                       <- cookies do navegador do robo (evita logar todo dia)

Duas formas de cadastrar (ambas geram a mesma pasta):
  1) Pelo sistema:  pagina /indice -> "Adicionar conta"   ou   python tec_contas.py adicionar <login>
  2) A mao: crie a pasta com o nome do login e coloque senha.txt (ou credenciais.json) dentro.

ATENCAO: a senha fica em TEXTO PURO nessa pasta, no seu computador. A pasta contas/ ja esta no
.gitignore (o Subir_Para_O_Git.bat nao envia). Nao compartilhe a pasta, nao coloque no Drive/OneDrive.
"""
import re
import sys
import json
import getpass
from pathlib import Path
from config import DIR_CONTAS

LEIA_ME = """Cada subpasta aqui e uma conta do TEC Concursos (nome da pasta = login).
Dentro: senha.txt (so a senha) ou credenciais.json {"usuario": "...", "senha": "..."}.
NAO compartilhe esta pasta e nao envie ao GitHub/Drive: a senha fica em texto puro.
"""


def nome_pasta(login: str) -> str:
    p = re.sub(r'[\\/*?:"<>|\s]+', "_", (login or "").strip()).strip("._ ")
    if not p or p in (".", ".."):
        raise ValueError("Login invalido.")
    return p


def _dir(pasta: str) -> Path:
    d = (DIR_CONTAS / pasta).resolve()
    if DIR_CONTAS.resolve() not in d.parents:
        raise ValueError("Pasta de conta invalida.")
    return d


def preparar_pastas(pasta: str) -> Path:
    d = _dir(pasta)
    for sub in ("entrada", "aulas", "sessao"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    leia = DIR_CONTAS / "LEIA-ME.txt"
    if not leia.exists():
        leia.write_text(LEIA_ME, encoding="utf-8")
    return d


def criar_conta(usuario: str, senha: str) -> dict:
    usuario, senha = (usuario or "").strip(), (senha or "").strip()
    if not usuario or not senha:
        raise ValueError("Informe login e senha.")
    pasta = nome_pasta(usuario)
    d = preparar_pastas(pasta)
    (d / "credenciais.json").write_text(json.dumps({"usuario": usuario, "senha": senha}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    try:
        (d / "credenciais.json").chmod(0o600)
    except OSError:
        pass
    return {"pasta": pasta, "usuario": usuario}


def ler_credenciais(pasta: str) -> tuple:
    """Retorna (usuario, senha). Aceita credenciais.json ou senha.txt (login = nome da pasta)."""
    d = _dir(pasta)
    usuario, senha = pasta, None
    cj = d / "credenciais.json"
    if cj.exists():
        try:
            dados = json.loads(cj.read_text(encoding="utf-8-sig"))
            usuario = (dados.get("usuario") or usuario).strip()
            senha = (dados.get("senha") or "").strip() or None
        except json.JSONDecodeError:
            raise ValueError(f"credenciais.json da conta '{pasta}' esta com JSON invalido.")
    st = d / "senha.txt"
    if not senha and st.exists():
        linhas = [l.strip() for l in st.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        if len(linhas) == 1:
            senha = linhas[0]
        elif len(linhas) >= 2:                      # 1a linha login, 2a senha
            usuario, senha = linhas[0], linhas[1]
    if not senha:
        raise ValueError(f"Conta '{pasta}' sem senha: crie senha.txt ou credenciais.json na pasta.")
    return usuario, senha


def listar_contas() -> list:
    saida = []
    for d in sorted(p for p in DIR_CONTAS.iterdir() if p.is_dir()):
        try:
            usuario, senha = ler_credenciais(d.name)
        except ValueError:
            usuario, senha = d.name, None
        aulas = [x for x in (d / "aulas").glob("*/aula.html")] if (d / "aulas").exists() else []
        saida.append({"pasta": d.name, "usuario": usuario, "tem_senha": bool(senha), "aulas_baixadas": len(aulas)})
    return saida


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["adicionar"] and len(a) == 2:
        r = criar_conta(a[1], getpass.getpass(f"Senha do TEC para {a[1]}: "))
        print(f"[OK] Pasta criada: contas/{r['pasta']}/")
    elif a[:1] == ["listar"]:
        for c in listar_contas():
            print(f"{c['pasta']:<35} {'senha ok' if c['tem_senha'] else 'SEM SENHA':<10} {c['aulas_baixadas']} aula(s)")
    else:
        print(__doc__)
