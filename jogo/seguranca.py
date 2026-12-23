"""Diz ao navegador para só rodar programas que vêm do próprio site."""
POLITICA = "; ".join([
    "default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:", "media-src 'self' blob:", "object-src 'none'", "base-uri 'none'",
    "form-action 'self'", "frame-ancestors 'none'"])


class Cabecalhos:
    def __init__(self, seguir):
        self.seguir = seguir

    def __call__(self, request):
        r = self.seguir(request)
        r["Content-Security-Policy"] = POLITICA
        r["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return r
