import time, re
from pathlib import Path
class YoutubeDL:
    def __init__(self, opts=None, *a, **k): self.o = opts or {}
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def download(self, urls):
        hooks = self.o.get("progress_hooks", [])
        partes = 2 if "bestvideo" in str(self.o.get("format")) else 1
        for p in range(partes):
            for i in range(1, 4):
                for h in hooks: h({"status": "downloading", "downloaded_bytes": i * 10, "total_bytes": 30, "speed": 1, "eta": 1, "filename": "x"})
                time.sleep(0.2)
            for h in hooks: h({"status": "finished", "filename": "x"})
        out = re.sub(r"%\(ext\)s", "mp4" if partes == 2 else "mp3", self.o["outtmpl"]); Path(out).write_bytes(b"x" * 100000)
