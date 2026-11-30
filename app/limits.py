"""Request size limit (fix for attacks A1 and A8, see AI_ATTACKS.md).

Pure ASGI middleware: it rejects with 413 before the body is read into memory, both when the
client announces a big Content-Length and when it lies or uses chunked encoding (we count the
bytes as they arrive).
"""
from starlette.responses import JSONResponse

MAX_UPLOAD = 20 * 1024 * 1024       # multipart uploads (images)
MAX_JSON = 1 * 1024 * 1024          # JSON bodies (/color/*: 10000 pixels is ~300 KB)
# S2: videos are bigger. 200 MB fits a few minutes of 1080p; the full BBB (~350 MB) is not
# uploaded, it is read from the server's video folder (`source=` parameter, app/videos.py).
MAX_VIDEO_UPLOAD = 200 * 1024 * 1024
VIDEO_PREFIX = "/video/"


class TooLarge(Exception):
    pass


class BodySizeLimit:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        ctype = headers.get(b"content-type", b"").decode("latin-1")
        if ctype.startswith("application/json"):
            limit = MAX_JSON
        elif scope["path"].startswith(VIDEO_PREFIX):
            limit = MAX_VIDEO_UPLOAD
        else:
            limit = MAX_UPLOAD
        length = headers.get(b"content-length")
        if length is not None and length.isdigit() and int(length) > limit:
            return await self._reject(scope, receive, send, limit)

        seen = 0
        exceeded = False

        async def counting_receive():
            nonlocal seen, exceeded
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    exceeded = True
                    raise TooLarge()
            return message

        async def guarded_send(message):
            # FastAPI turns our TooLarge into a 400 "error parsing the body": answer 413 instead
            if exceeded:
                return
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except TooLarge:
            pass
        if exceeded:
            await self._reject(scope, receive, send, limit)

    @staticmethod
    async def _reject(scope, receive, send, limit):
        resp = JSONResponse({"detail": "request body larger than %d bytes" % limit},
                            status_code=413)
        await resp(scope, receive, send)
