"""faster-whisper de MENTIRA para testes: reproduz uma transcricao real (FW_SEGS) e simula download, GPU e falhas de DLL."""
import json, os, time
from pathlib import Path
LOG = Path(os.environ.get("FW_LOG", "/tmp/fw_log.txt"))
def _log(msg):
    with open(LOG, "a", encoding="utf-8") as f: f.write(msg + "\n")
class _Core:
    def __init__(self, device): self.device = device
class _FE: n_mels = 80
class _Seg:
    def __init__(self, d): self.start, self.end, self.text, self.no_speech_prob = d["inicio"], d["fim"], " " + d["texto"], 0.0
class _Info:
    def __init__(self, dur): self.duration = dur
class WhisperModel:
    def __init__(self, nome, device="auto", compute_type="auto", download_root=None):
        real = os.environ.get("FW_DEVICE", "cpu") if device == "auto" else device
        self.model, self.feature_extractor = _Core(real), _FE()
        _log(f"carregou:{nome}:{real}:{compute_type}")
    def encode(self, features):
        assert features.ndim == 2 and features.shape == (80, 3000), f"formato errado do teste de CUDA: {features.shape}"
        if os.environ.get("FW_CUDA_QUEBRADA") and self.model.device == "cuda":
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
    def transcribe(self, caminho, **kw):
        if isinstance(caminho, str):                      # faster-whisper decodifica o arquivo com o PyAV
            if os.environ.get("FW_AV_QUEBRADO"):
                _log("av:erro_metadata_errors"); raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")
            if os.environ.get("FW_TYPEERROR_OUTRO"):
                raise TypeError("transcribe() got an unexpected keyword argument 'clip_timestamps'")
        else:
            _log(f"array:{caminho.dtype}:{caminho.ndim}d:{len(caminho)}")
        _log(f"transcreveu:{self.model.device}:lang={kw.get('language')}:vad={kw.get('vad_filter')}")
        segs = json.load(open(os.environ["FW_SEGS"], encoding="utf-8"))
        falha = os.environ.get("FW_FALHA_NA_TRANSCRICAO") and self.model.device == "cuda"
        def gen():
            if falha: raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            for s in segs:
                time.sleep(float(os.environ.get("FW_ATRASO", "0.004"))); yield _Seg(s)
        return gen(), _Info(segs[-1]["fim"] + 3)
def download_model(nome, output_dir=None, local_files_only=False, cache_dir=None):
    base = Path(cache_dir) / f"models--Systran--faster-whisper-{nome}"
    (base / "snapshots" / "h").mkdir(parents=True, exist_ok=True); (base / "blobs").mkdir(exist_ok=True)
    total = {"tiny": 78, "base": 145, "small": 480, "medium": 1530}.get(nome, 300) * 1_000_000
    passos = int(os.environ.get("FW_PASSOS", "6"))
    for i in range(1, passos + 1):
        with open(base / "blobs" / "m.incomplete", "wb") as f: f.truncate(int(total * i / passos))
        time.sleep(float(os.environ.get("FW_ESPERA", "0.6")))
    (base / "snapshots" / "h" / "model.bin").write_bytes(b"ok")
