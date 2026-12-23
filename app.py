"""Launch Matchlens locally with python app.py."""
import argparse
import json
import socket
import threading
import webbrowser

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from documents import DocumentError, MAX_BYTES, extract
from engine import ROOT, analyze

app = FastAPI(title="Matchlens", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin != str(request.base_url).rstrip("/"):
        return JSONResponse({"detail": "Open the app on localhost."}, status_code=403)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                   "img-src 'self' data:; object-src 'none'; "
                                   "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    })
    return response


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/assets/{file}")
def assets(file: str):
    types = {"app.js": "text/javascript", "styles.css": "text/css",
             "demo.json": "application/json", "mark.svg": "image/svg+xml"}
    if file not in types:
        raise HTTPException(404, "Asset not found.")
    return FileResponse(ROOT / file, media_type=types[file])


async def limited_body(request, limit):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "File exceeds 5 MB." if limit == MAX_BYTES else "Request too large.")
        data.extend(chunk)
    return bytes(data)


@app.post("/api/extract/{kind}")
async def read_resume(kind: str, request: Request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Send the file as binary data.")
    try:
        return await run_in_threadpool(extract, await limited_body(request, MAX_BYTES), kind)
    except DocumentError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/analyze")
async def analyze_pair(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected a JSON request.")
    try:
        form = json.loads(await limited_body(request, 650000))
        if not isinstance(form, dict) or not all(isinstance(form.get(k), str) for k in ("job", "resume")):
            raise ValueError("Provide resume and job text.")
        extra = form.get("extra", [])
        if not isinstance(extra, list) or len(extra) > 24 or not all(isinstance(x, str) for x in extra):
            raise ValueError("Use a list of up to 24 custom skills.")
        return await run_in_threadpool(analyze, form["resume"], form["job"], extra)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise HTTPException(400, "Could not read the request.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def main():
    parser = argparse.ArgumentParser(description="Matchlens local resume matcher")
    parser.add_argument("--port", default=0, type=int, help="Default: choose a free local port")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    with socket.socket() as server:
        server.bind(("127.0.0.1", args.port))
        server.listen()
        url = f"http://127.0.0.1:{server.getsockname()[1]}"
        print(f"Matchlens is ready at {url}\nStop with Ctrl+C.", flush=True)
        if not args.no_browser:
            threading.Timer(.65, webbrowser.open, args=(url,)).start()
        uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False)).run(sockets=[server])


if __name__ == "__main__":
    main()

