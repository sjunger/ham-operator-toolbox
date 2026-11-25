class _L:
    def __getattr__(self, n): return lambda *a, **k: None
def get_logger(*a, **k): return _L()
