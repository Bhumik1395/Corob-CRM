from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class BanApiGet(BaseHTTPMiddleware):
    def __init__(self, app, prefix: str = "/api", allow: tuple[str, ...] = ()):
        super().__init__(app)
        self.prefix, self.allow = prefix, allow

    async def dispatch(self, request, call_next):
        if request.method in ("GET", "HEAD") and request.url.path.startswith(self.prefix) and request.url.path not in self.allow:
            return JSONResponse({"detail": "GET is not allowed on API calls; use POST."}, status_code=405,
                                headers={"Allow": "POST, PUT, OPTIONS"})
        return await call_next(request)