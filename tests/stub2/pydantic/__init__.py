class BaseModel:
    def __init__(self, **kw):
        for k in getattr(self.__class__, "__annotations__", {}):
            setattr(self, k, kw.get(k, getattr(self.__class__, k, None)))
    def model_dump(self): return {k: getattr(self, k) for k in getattr(self.__class__, "__annotations__", {})}
