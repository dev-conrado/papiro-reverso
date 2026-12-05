"""Ollama de MENTIRA para testes (mesmo protocolo HTTP). Gera respostas a partir do texto do trecho recebido no prompt."""
import json, os, re, sys, time, threading, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 11999
MODELOS = [] if os.environ.get("FAKE_SEM_MODELOS") else [{"name": "qwen2.5:7b", "size": 4_700_000_000}]
CHAMADAS = {"chat": 0}; VISTO = {}
MODO = os.environ.get("FAKE_MODO", "")        # "" | "lixo" (JSON quebrado na 1a tentativa) | "off" (questao fora do assunto) | "erro500"
def frases(txt): return [f.strip() for f in re.split(r"(?<=[.!?])\s+", re.sub(r"\[\d+:\d+\]", "", txt)) if len(f.strip()) > 45]
def responder(prompt):
    if '"ok": true' in prompt: return {"ok": True, "resposta": "Concurso público exige estudo constante e muita revisão."}
    m = re.search(r"TRECHO DA TRANSCRIÇÃO \(de .*?\):\n([\s\S]*?)\n\nTAREFA", prompt)
    txt = m.group(1) if m else prompt; fs = frases(txt)
    q = re.search(r"EXATAMENTE (\d+) questão", prompt); n = int(q.group(1)) if q else 0
    cebr = '"C": "Certo"' in prompt
    palavras = re.findall(r"[A-Za-zÀ-ÿ]{7,}", txt); top = sorted(set(palavras), key=lambda w: -palavras.count(w))[:3]
    conceitos = [{"nome": w.capitalize(), "explicacao": next((f for f in fs if w in f), fs[0] if fs else "Conceito explicado pelo professor no trecho."),
                  "pegadinha_banca": "A banca costuma trocar este termo por outro parecido." if i == 0 else ""} for i, w in enumerate(top[:2])]
    questoes = []
    for i in range(n):
        base = fs[i % len(fs)] if fs else "O professor explicou o conteúdo deste trecho da aula com exemplos."
        if cebr:
            errado = i % 2 == 1; enun = base if not errado else base.replace(" é ", " nunca é ", 1) + " (sempre, sem exceções)"
            questoes.append({"enunciado": "Julgue o item a seguir. " + enun, "alternativas": {"C": "Certo", "E": "Errado"}, "gabarito": "E" if errado else "C",
                             "comentarios": {"C": "Certo: coerente com o trecho.", "E": "Errado: o professor não afirmou isso."}})
        else:
            outras = [f for f in fs if f != base][:4] + ["Nenhuma das anteriores é verdadeira.", "Todas as afirmações são absolutas."]
            alts = {l: t for l, t in zip("ABCDE", [base] + outras[:4])}
            questoes.append({"enunciado": "Segundo a aula, assinale a alternativa correta: " + (fs[0][:80] if fs else "tema"), "alternativas": alts, "gabarito": "A",
                             "comentarios": {l: ("Correta, conforme o trecho." if l == "A" else "Incorreta.") for l in alts}})
    if MODO == "off" and n: questoes.append({"enunciado": "Segundo o artigo quinto da Constituição Federal, todos são iguais perante a lei, sem distinção de qualquer natureza?", "alternativas": {"C": "Certo", "E": "Errado"}, "gabarito": "C", "comentarios": {"C": "Certo."}})
    return {"resumo": " ".join(fs[:2]) or "Trecho introdutório.", "conceitos": conceitos if fs else [], "questoes": questoes if fs else []}
class H(BaseHTTPRequestHandler):
    def _j(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/api/tags": return self._j({"models": MODELOS})
        self._j({"erro": "x"}, 404)
    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        if self.path == "/api/chat":
            CHAMADAS["chat"] += 1
            time.sleep(float(os.environ.get("FAKE_ATRASO","0")))
            if MODO == "erro500": return self._j({"error": "model runner crashed"}, 500)
            prompt = corpo["messages"][-1]["content"]; chave = hashlib.md5(prompt.encode()).hexdigest()
            VISTO[chave] = VISTO.get(chave, 0) + 1
            texto = json.dumps(responder(prompt), ensure_ascii=False)
            if MODO == "lixo" and '"ok": true' not in prompt and "SOMENTE com JSON válido" not in prompt and VISTO[chave] == 1: texto = "Claro! Aqui está o que você pediu:\n```json\n" + texto[: len(texto) // 2]   # JSON cortado
            elif MODO == "lixo": texto = "<think>vou pensar um pouco antes</think>\nResposta:\n```json\n" + texto + "\n```\nEspero ter ajudado!"
            return self._j({"message": {"role": "assistant", "content": texto}})
        if self.path == "/api/pull":
            nome = corpo["model"]; self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.end_headers()
            w = lambda o: (self.wfile.write((json.dumps(o) + "\n").encode()), self.wfile.flush())
            w({"status": "pulling manifest"}); total = 4_700_000_000
            for i in range(1, 7): w({"status": "pulling aaa111", "digest": "sha256:aaa111", "total": total, "completed": total * i // 6}); time.sleep(0.4)
            w({"status": "success"}); MODELOS.append({"name": nome, "size": total}); return
        self._j({"erro": "x"}, 404)
    def log_message(self, *a): pass
if __name__ == "__main__": ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
