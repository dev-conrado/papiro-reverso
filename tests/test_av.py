import os, sys, subprocess, numpy as np
os.chdir('/tmp/plattest'); sys.path.insert(0,'/tmp/plattest')
os.environ["FW_SEGS"]="/tmp/w/segs_real.json"; os.environ["FW_LOG"]="/tmp/fw_log.txt"; os.environ["FW_ATRASO"]="0"
import transcriber, whisper_modelos as wm
ok=lambda c,m: print(("  OK  " if c else " FALHA ")+m)
def log(): return [l.strip() for l in open("/tmp/fw_log.txt",encoding="utf-8")] if os.path.exists("/tmp/fw_log.txt") else []
def zera(): open("/tmp/fw_log.txt","w").close(); transcriber._MODELO_CACHE.clear()
print("== 1) decodificacao com o ffmpeg REAL (audio estereo 44,1 kHz de 5 s, com tom de 440 Hz)")
subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","sine=frequency=440:duration=5:sample_rate=44100","-ac","2","/tmp/tom.wav"],check=True)
a=transcriber._decodificar_ffmpeg("/tmp/tom.wav")
ok(a.dtype==np.float32 and a.ndim==1,f"vetor {a.dtype}, {a.ndim}D (mono)"); ok(abs(len(a)-5*16000)<400,f"{len(a)} amostras = {len(a)/16000:.2f} s a 16 kHz"); ok(0.1<float(np.abs(a).max())<=1.0,f"amplitude coerente ({float(np.abs(a).max()):.2f})")
try: transcriber._decodificar_ffmpeg("/tmp/nao_existe.mp3"); ok(False,"deveria falhar")
except RuntimeError as e: ok("ffmpeg" in str(e),"arquivo inexistente: erro claro -> "+str(e)[:70])
print("== 2) PyAV quebrado (o erro do seu computador: av 19 sem 'metadata_errors')")
zera(); os.environ["FW_AV_QUEBRADO"]="1"; os.environ["FW_DEVICE"]="cpu"
segs,orig=transcriber.transcrever_whisper("/tmp/tom.wav","","base")
L=log(); print("    log:",L)
ok(len(segs)==284,f"{len(segs)} trechos transcritos mesmo com o PyAV incompativel"); ok("av:erro_metadata_errors" in L and any(x.startswith("array:float32:1d") for x in L),"tentou pelo PyAV, deu o erro e refez com o audio decodificado pelo ffmpeg")
print("== 3) outros erros NAO sao engolidos pelo plano B")
zera(); os.environ.pop("FW_AV_QUEBRADO"); os.environ["FW_TYPEERROR_OUTRO"]="1"
try: transcriber.transcrever_whisper("/tmp/tom.wav","","base"); ok(False,"deveria propagar")
except TypeError as e: ok("clip_timestamps" in str(e),"TypeError diferente continua aparecendo: "+str(e)[:60])
os.environ.pop("FW_TYPEERROR_OUTRO")
print("== 4) instalador do componente respeita o limite do av")
import inspect; src=inspect.getsource(wm._instalar_componente); ok('"av<14"' in src and "faster-whisper>=1.1.0" in src,"pip install faster-whisper>=1.1.0 av<14")
print("== 5) testar_whisper.py ponta a ponta (como o usuario rodou), com PyAV quebrado")
import shutil; base=wm.DIR/"models--Systran--faster-whisper-base"; (base/"snapshots"/"h").mkdir(parents=True,exist_ok=True); (base/"snapshots"/"h"/"model.bin").write_bytes(b"ok")
zera(); os.environ["FW_AV_QUEBRADO"]="1"
import testar_whisper as tw
tw.versao=lambda p: {"faster-whisper":"1.2.1","ctranslate2":"4.9.2","av":"19.0.2","onnxruntime":"1.32.0","numpy":"2.5.5","huggingface-hub":"2.6.0"}.get(p)
rc=tw.main(["/tmp/tom.wav","--modelo","base"]); print("    codigo de saida:",rc)
