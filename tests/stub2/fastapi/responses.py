class FileResponse:
    def __init__(self, path, headers=None): self.path, self.headers = path, headers or {}
class JSONResponse(FileResponse): pass
class RedirectResponse:
    def __init__(self, url): self.url = url
