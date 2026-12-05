"""
Robo diario do TEC Concursos (uma ou varias contas = pastas em contas/).

A cada execucao, para cada conta:
  1. entra no site (sessao salva em contas/<login>/sessao; so digita a senha quando expira);
  2. abre a pagina inicial, EXPANDE o indice lateral e atualiza o indice (so acrescenta);
  3. pega as proximas N aulas que a conta ainda nao tem (ordem do indice; padrao N=1 por dia);
  4. de cada aula salva: aula.html, aula.png (pagina inteira), aula.pdf (so no modo oculto) e
     videoaula.html (aba Videoaula) + o link do video, se achar;
  5. importa o texto para o banco e liga tudo ao indice (tec_biblioteca.sincronizar_conta).

  >>> NAO TESTADO CONTRA O SITE REAL (nao tenho acesso daqui). <<<
  Conferido no HTML que voce enviou: o indice (.indice-assuntos), o conteudo da aula
  (.conteudo-capitulo) e as URLs ...?videoaulas. NAO conferido: tela de login, a aba de video
  e o comportamento ao expandir pastas. Os seletores de login ficam em tec_robo_config.json.

Boas praticas embutidas: uma conta por vez, pausa aleatoria entre acoes, poucas paginas por dia,
e CAPTCHA / verificacao em 2 etapas NAO sao contornados (o robo para e avisa; use --visivel).
Confira os Termos de Uso do TEC antes de automatizar o acesso.

Instalar:  pip install playwright   e   playwright install chromium
Usar:      python tec_robo.py --visivel      (1a vez: voce ve o navegador e resolve CAPTCHA se aparecer)
           python tec_robo.py                (diario)          python tec_robo.py --conta meu.login@email.com
Agendar (Windows):  schtasks /create /sc daily /st 07:00 /tn PapiroTEC /tr "python C:\\caminho\\tec_robo.py"
"""
import json
import random
import sys
import time
from config import BASE_DIR
import banco
import tec_contas
import tec_biblioteca
import tec_indice

CONFIG = BASE_DIR / "tec_robo_config.json"

MODELO_CONFIG = {
    "url_login": "PREENCHER: endereco da pagina de login",
    "seletor_usuario": "PREENCHER: seletor CSS do campo de login/e-mail",
    "seletor_senha": "PREENCHER: seletor CSS do campo de senha",
    "seletor_entrar": "PREENCHER: seletor CSS do botao Entrar",
    "seletor_logado": "PREENCHER: algo que so existe logado (ex.: o link 'Sair')",
    "seletor_desafio": "",
    "url_inicial": "https://www.tecconcursos.com.br/aulas/materias/3/assuntos/8207",
    "aguardar_conteudo": ".conteudo-capitulo",
    "aulas_por_dia": 1,
    "pausa_segundos": [8, 25],
}

JS_EXPANDIR = """() => { let n = 0;
  document.querySelectorAll('.indice-assuntos li').forEach(li => {
    const d = li.querySelector(':scope > div.assunto');
    const ic = d && d.querySelector('.icone-arvore:not(.icone-assunto)');
    if (ic && li.querySelectorAll(':scope > ul > li').length === 0) { ic.click(); n++; }
  }); return n; }"""

JS_VIDEOS = """() => Array.from(document.querySelectorAll(
  'iframe[src], video[src], video source[src], a[href*="youtube.com/watch"], a[href*="youtu.be/"], a[href*="vimeo.com"]'))
  .map(e => e.src || e.href || '').filter(u => u && !u.includes('/channel/'))"""


def _config() -> dict:
    if not CONFIG.exists():
        CONFIG.write_text(json.dumps(MODELO_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
        raise SystemExit(f"Criei {CONFIG.name}. Preencha os campos PREENCHER e rode de novo.")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    if any(str(v).startswith("PREENCHER") for v in cfg.values()):
        raise SystemExit(f"Ainda ha campos PREENCHER em {CONFIG.name}.")
    return cfg


def _pausa(cfg):
    lo, hi = cfg.get("pausa_segundos", [8, 25])
    time.sleep(random.uniform(lo, hi))


def _login(page, cfg, usuario, senha):
    page.goto(cfg["url_login"], wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    if page.query_selector(cfg["seletor_logado"]):
        return
    page.fill(cfg["seletor_usuario"], usuario)
    page.fill(cfg["seletor_senha"], senha)
    page.click(cfg["seletor_entrar"])
    page.wait_for_timeout(3000)
    if cfg.get("seletor_desafio") and page.query_selector(cfg["seletor_desafio"]):
        raise RuntimeError("O site pediu verificacao (CAPTCHA/2 etapas). Rode com --visivel e resolva na janela.")
    page.wait_for_selector(cfg["seletor_logado"], timeout=30000)


def _atualizar_indice(page, cfg) -> dict:
    page.goto(cfg["url_inicial"], wait_until="domcontentloaded")
    page.wait_for_selector(".indice-assuntos", timeout=60000, state="attached")
    for _ in range(8):                                   # expande pastas ate nao sobrar nenhuma vazia
        if not page.evaluate(JS_EXPANDIR):
            break
        page.wait_for_timeout(1200)
    return tec_indice.importar_indice_html(page.content())


def _baixar_aula(page, cfg, conta: str, no: dict, headless: bool) -> str:
    destino = tec_biblioteca.pasta_da_aula(conta, no["assunto_id"], no["titulo"])
    page.goto(no["url"], wait_until="domcontentloaded")
    page.wait_for_selector(cfg["aguardar_conteudo"], timeout=60000)
    page.wait_for_timeout(3000)                          # deixa o Angular terminar de montar
    (destino / "aula.html").write_text(page.content(), encoding="utf-8")
    page.screenshot(path=str(destino / "aula.png"), full_page=True)
    if headless:                                         # page.pdf() so funciona no Chromium oculto
        try:
            page.pdf(path=str(destino / "aula.pdf"), print_background=True)
        except Exception as e:  # noqa: BLE001
            print(f"   (sem PDF: {e})")
    _pausa(cfg)
    page.goto(no["url"] + "?videoaulas", wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    (destino / "videoaula.html").write_text(page.content(), encoding="utf-8")
    achados = page.evaluate(JS_VIDEOS)
    escolhido = next((u for u in achados if tec_indice.extrair_youtube_id(u)), achados[0] if achados else None)
    if escolhido and not no.get("video_url"):
        tec_indice.definir_video(no["chave"], escolhido)
    return f"{no['titulo'][:60]} | video: {escolhido or 'nao encontrado'}"


def rodar_conta(p, cfg, conta: str, visivel: bool):
    usuario, senha = tec_contas.ler_credenciais(conta)
    sessao = tec_contas.preparar_pastas(conta) / "sessao"
    ctx = p.chromium.launch_persistent_context(str(sessao), headless=not visivel)
    try:
        page = ctx.new_page()
        _login(page, cfg, usuario, senha)
        print(f"[{conta}] indice:", _atualizar_indice(page, cfg))
        for no in banco.indice_pendentes(conta, int(cfg.get("aulas_por_dia", 1))):
            _pausa(cfg)
            print(f"[{conta}] aula:", _baixar_aula(page, cfg, conta, no, headless=not visivel))
    finally:
        ctx.close()
    r = tec_biblioteca.sincronizar_conta(conta)
    print(f"[{conta}] biblioteca:", r["contagem"])


def rodar(visivel=False, so_conta=None):
    from playwright.sync_api import sync_playwright
    cfg = _config()
    contas = [c["pasta"] for c in tec_contas.listar_contas() if c["tem_senha"] and (not so_conta or c["pasta"] == so_conta)]
    if not contas:
        raise SystemExit("Nenhuma conta com senha em contas/. Veja: python tec_contas.py")
    with sync_playwright() as p:
        for i, conta in enumerate(contas):
            try:
                rodar_conta(p, cfg, conta, visivel)
            except Exception as e:  # noqa: BLE001
                print(f"[{conta}] ERRO: {e}")
            if i < len(contas) - 1:
                time.sleep(random.uniform(20, 60))


if __name__ == "__main__":
    args = sys.argv[1:]
    rodar(visivel="--visivel" in args, so_conta=args[args.index("--conta") + 1] if "--conta" in args else None)
