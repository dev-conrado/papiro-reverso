"""Configuracoes da plataforma (painel de configuracao). Guardadas em config_plataforma.json."""
import copy
import json
import os
from config import BASE_DIR

ARQUIVO = BASE_DIR / "config_plataforma.json"

PADRAO = {
    "mapa": {
        "modo": "tempo_real",          # tempo_real | completo | oculto
        "tamanho": "quarto",           # quarto (1/4 do video) | expandido | minimizado
        "seguir": True,                # camera segue o no ativo
        "velocidade": "suave",         # suave | rapida
        "mostrar_detalhe": True,       # cartao com descricao/pegadinha do no ativo
        "imagem_modo": "focar",        # focar | revelar  (animacao de imagem estatica)
        "fonte": "auto",               # auto | tec | ia
        "pos": None,                   # {"x","y"} em fracao da area do video (quando o usuario arrasta)
        "tam": None,                   # {"w","h"} em fracao (quando o usuario redimensiona)
    },
    "controles": {
        "botao_lateral": True,         # botoes laterais do mouse (voltar/avancar) = passo anterior/proximo
        "botao_lateral_inverter": False,
        "roda_sobre_mapa": "zoom",     # zoom | passos | nenhum
        "roda_fora_mapa": "nenhum",    # nenhum | passos | volume
        "passos_por_giro": 1,
        "teclas": True,                # setas do teclado = passos; espaco = play/pause
    },
    "questoes": {
        "ativo": True,                 # pop-ups de questoes durante a aula
        "pausar": True,                # pausa o video quando a questao aparece
        "so_minha_banca": False,       # mostrar so as questoes da banca escolhida
        "banca": "CEBRASPE (Certo/Errado)",
    },
    "ia": {"provedor": "auto", "modelo": None},      # IA do computador: auto | ollama | openai_local | gemini
    "whisper": {"ativo": None},
    "sidebar": {"recolhida": False},
}

_ENUMS = {
    ("mapa", "modo"): {"tempo_real", "completo", "oculto"},
    ("mapa", "tamanho"): {"quarto", "expandido", "janela", "minimizado"},
    ("mapa", "velocidade"): {"suave", "rapida"},
    ("mapa", "imagem_modo"): {"focar", "revelar"},
    ("mapa", "fonte"): {"auto", "texto", "tec", "ia", "transcricao"},
    ("controles", "roda_sobre_mapa"): {"zoom", "passos", "nenhum"},
    ("controles", "roda_fora_mapa"): {"nenhum", "passos", "volume"},
}
_BOOLS = {("questoes", "ativo"), ("questoes", "pausar"), ("questoes", "so_minha_banca"), ("mapa", "seguir"), ("mapa", "mostrar_detalhe"), ("controles", "botao_lateral"),
          ("controles", "botao_lateral_inverter"), ("controles", "teclas"), ("sidebar", "recolhida")}


def _caixa(v, chaves):
    if v is None:
        return None
    if isinstance(v, dict) and all(isinstance(v.get(k), (int, float)) for k in chaves):
        return {k: max(0.0, min(1.0, float(v[k]))) for k in chaves}
    raise ValueError


def _valido(secao: str, chave: str, v):
    par = (secao, chave)
    if par in _ENUMS:
        if v not in _ENUMS[par]:
            raise ValueError
        return v
    if par in _BOOLS:
        if not isinstance(v, bool):
            raise ValueError
        return v
    if par == ("controles", "passos_por_giro"):
        return max(1, min(5, int(v)))
    if par == ("mapa", "pos"):
        return _caixa(v, ("x", "y"))
    if par == ("mapa", "tam"):
        return _caixa(v, ("w", "h"))
    if par == ("questoes", "banca"):
        if isinstance(v, str) and 1 <= len(v) <= 60:
            return v
        raise ValueError
    if par == ("ia", "provedor"):
        if v in ("auto", "ollama", "openai_local", "gemini"):
            return v
        raise ValueError
    if par == ("ia", "modelo"):
        if v is None or (isinstance(v, str) and 1 <= len(v) <= 100):
            return v
        raise ValueError
    if par == ("whisper", "ativo"):
        return v if (v is None or isinstance(v, str)) else (_ for _ in ()).throw(ValueError())
    raise KeyError


def carregar() -> dict:
    cfg = copy.deepcopy(PADRAO)
    try:
        salvo = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return cfg
    for secao, itens in (salvo or {}).items():
        if secao in cfg and isinstance(itens, dict):
            for k, v in itens.items():
                try:
                    cfg[secao][k] = _valido(secao, k, v)
                except (KeyError, ValueError, TypeError):
                    pass
    return cfg


def salvar(parcial: dict) -> dict:
    """Mescla so os campos conhecidos e validos; ignora o resto. Retorna a configuracao completa."""
    cfg = carregar()
    for secao, itens in (parcial or {}).items():
        if secao in cfg and isinstance(itens, dict):
            for k, v in itens.items():
                try:
                    cfg[secao][k] = _valido(secao, k, v)
                except (KeyError, ValueError, TypeError):
                    continue
    tmp = ARQUIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARQUIVO)
    return cfg
