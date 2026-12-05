"""
Entrada das aulas do TEC Concursos no banco.

Fontes aceitas (todas caem na pasta tec_inbox/ ou em /api/tec/importar):
  .html / .htm  -> pagina salva pelo SingleFile (melhor fonte: texto completo e estruturado)
  .png / .jpg   -> print de pagina inteira (precisa de OCR: pytesseract ou rapidocr instalado)
  .pdf          -> so se tiver texto selecionavel (pypdf)

Subpasta = conta:  tec_inbox/maria/Acentuacao.html  ->  conta "maria"
Depois de importar, tenta vincular sozinho a aula do YouTube pelo titulo.
"""
import re
import shutil
import difflib
from pathlib import Path
from config import DIR_TEC_INBOX
import banco
from tec_lesson_parser import parse_aula_tec, sem_acento
from chunker import tokens

EXT_HTML = {".html", ".htm", ".txt"}
EXT_IMG = {".png", ".jpg", ".jpeg", ".webp"}


def titulo_do_arquivo(nome: str) -> str:
    t = Path(nome).stem
    t = re.sub(r"\(\d{1,2}[_/.-]\d{1,2}[_/.-]\d{2,4}.*?\)", "", t)          # (24_10_2026 10_32_11)
    t = re.sub(r"[-–|]\s*TEC\s*Concursos.*$", "", t, flags=re.I)
    t = re.sub(r"\bTEC\s*Concursos\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -–_")


def pontuar_titulos(a: str, b: str) -> float:
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    jac = inter / len(ta | tb)
    cont = inter / len(ta)
    ratio = difflib.SequenceMatcher(None, sem_acento(a.lower()), sem_acento(b.lower())).ratio()
    return max(jac, 0.9 * cont, ratio)


def tentar_vincular(tec_id: int, limiar: float = 0.6, margem: float = 0.1) -> dict:
    tec = banco.obter_tec(tec_id)
    if not tec:
        return {"vinculado": False, "motivo": "tec inexistente"}
    ranking = sorted(((pontuar_titulos(tec["titulo"] or "", a["titulo"]), a) for a in banco.listar_aulas()),
                     key=lambda x: x[0], reverse=True)
    if not ranking:
        return {"vinculado": False, "motivo": "nenhuma aula do YouTube cadastrada ainda"}
    melhor = ranking[0]
    segundo = ranking[1][0] if len(ranking) > 1 else 0.0
    if melhor[0] >= limiar and melhor[0] - segundo >= margem:
        banco.vincular_tec(tec_id, melhor[1]["id"], f"auto:{melhor[0]:.2f}")
        return {"vinculado": True, "aula": melhor[1]["titulo"], "youtube_id": melhor[1]["youtube_id"],
                "nota": round(melhor[0], 2)}
    return {"vinculado": False, "motivo": "titulo ambiguo ou parecido demais",
            "candidatas": [{"titulo": a["titulo"], "youtube_id": a["youtube_id"], "nota": round(s, 2)}
                           for s, a in ranking[:3]]}


def revincular_pendentes() -> int:
    n = 0
    for t in banco.listar_tec(pendentes=True):
        if tentar_vincular(t["id"]).get("vinculado"):
            n += 1
    return n


def importar_html(html: str, conta: str = None, origem: str = "html", arquivo: str = None,
                  titulo: str = None) -> dict:
    fallback = titulo or (titulo_do_arquivo(arquivo) if arquivo else "")
    dados = parse_aula_tec(html, titulo_fallback=fallback)
    if titulo:
        dados["titulo"] = titulo
    if len(dados["texto"]) < 300:
        raise ValueError("Pouco texto encontrado no HTML. A pagina carregou por completo antes de salvar?")
    tec_id, novo = banco.salvar_tec(dados, conta, origem, arquivo)
    return {"tec_id": tec_id, "novo": novo, "titulo": dados["titulo"], "materia": dados["materia"],
            "secoes": len(dados["secoes"]), "questoes_reais": len(dados["questoes"]),
            "caracteres": len(dados["texto"]), "imagens_ignoradas": dados["imagens_ignoradas"],
            "vinculo": tentar_vincular(tec_id)}


def _ocr(caminho: Path) -> str:
    try:
        import pytesseract
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        img = Image.open(caminho)
        # print de pagina inteira e muito alto: OCR em fatias
        h, w = img.size[1], img.size[0]
        fatia, partes = 3000, []
        for y in range(0, h, fatia):
            partes.append(pytesseract.image_to_string(img.crop((0, y, w, min(h, y + fatia + 60))), lang="por"))
        return "\n".join(partes)
    except ImportError:
        pass
    try:
        from rapidocr_onnxruntime import RapidOCR
        res, _ = RapidOCR()(str(caminho))
        return "\n".join(r[1] for r in (res or []))
    except ImportError:
        raise RuntimeError("OCR indisponivel. Instale: pip install pytesseract pillow (e o Tesseract com idioma 'por') "
                           "ou pip install rapidocr-onnxruntime")


def importar_texto_puro(texto: str, titulo: str, conta=None, origem="ocr", arquivo=None) -> dict:
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    if len(texto) < 300:
        raise ValueError("Texto extraido muito curto.")
    dados = {"titulo": titulo, "materia": "", "secoes": [{"titulo": "", "nivel": 0, "texto": texto, "destaques": []}],
             "questoes": [], "glossario": [], "resumo": "", "texto": texto}
    tec_id, novo = banco.salvar_tec(dados, conta, origem, arquivo)
    return {"tec_id": tec_id, "novo": novo, "titulo": titulo, "caracteres": len(texto),
            "vinculo": tentar_vincular(tec_id)}


def importar_arquivo(caminho: Path, conta: str = None) -> dict:
    caminho = Path(caminho)
    ext = caminho.suffix.lower()
    if ext in EXT_HTML:
        html = caminho.read_text(encoding="utf-8", errors="ignore")
        return importar_html(html, conta=conta, origem="html", arquivo=caminho.name)
    if ext in EXT_IMG:
        return importar_texto_puro(_ocr(caminho), titulo_do_arquivo(caminho.name), conta, "ocr-imagem", caminho.name)
    if ext == ".pdf":
        from pypdf import PdfReader
        texto = "\n".join((p.extract_text() or "") for p in PdfReader(str(caminho)).pages)
        return importar_texto_puro(texto, titulo_do_arquivo(caminho.name), conta, "pdf", caminho.name)
    raise ValueError(f"Extensao nao suportada: {ext}")


def varrer_inbox() -> list:
    """Importa tudo que estiver em tec_inbox/ e move para tec_inbox/_processados/."""
    resultados = []
    destino = DIR_TEC_INBOX / "_processados"
    destino.mkdir(exist_ok=True)
    for arq in sorted(DIR_TEC_INBOX.rglob("*")):
        if not arq.is_file() or "_processados" in arq.parts or arq.suffix.lower() not in (EXT_HTML | EXT_IMG | {".pdf"}):
            continue
        rel = arq.relative_to(DIR_TEC_INBOX)
        conta = rel.parts[0] if len(rel.parts) > 1 else None
        try:
            r = importar_arquivo(arq, conta)
            r["arquivo"] = str(rel)
            resultados.append(r)
            sub = destino / (conta or "")
            sub.mkdir(parents=True, exist_ok=True)
            shutil.move(str(arq), str(sub / arq.name))
        except Exception as e:  # noqa: BLE001
            resultados.append({"arquivo": str(rel), "erro": str(e)})
    return resultados
