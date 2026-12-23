"""Launch Matchlens locally with python app.py."""
import argparse
import json
import socket
import threading
import webbrowser

import uvicorn
import local_ai
from coach import HELLO, guide, prompt_facts
from pdf_report import make_pdf
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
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


async def body(request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected a JSON request.")
    try:
        data = json.loads(await limited_body(request, 850000))
        if not isinstance(data, dict):
            raise HTTPException(422, "Use an object.")
        return data
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise HTTPException(400, "Could not read the request.") from exc


def build(form, use_ai=False):
    if not isinstance(form, dict) or not all(isinstance(form.get(k), str) for k in ("job", "resume")):
        raise HTTPException(422, "Provide resume and job text.")
    extra = form.get("extra", [])
    if not isinstance(extra, list) or len(extra) > 24 or not all(isinstance(x, str) for x in extra):
        raise HTTPException(422, "Use a list of up to 24 custom skills.")
    try:
        report = analyze(form["resume"], form["job"], extra, use_ai and form.get("local_ai") is True)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    report["title"] = str(form.get("title") or "Resume review")[:100]
    return report


@app.post("/api/analyze")
async def analyze_pair(request: Request):
    return await run_in_threadpool(build, await body(request), True)


@app.get("/api/models")
def model_status():
    return local_ai.models()


def pair(data, use_ai=False):
    form = data.get("input")
    report = build(form, use_ai)
    old = build({**form, "resume": data["previous"]}, use_ai) if data.get("previous") else None
    return report, old


@app.post("/api/pdf")
async def pdf(request: Request):
    report, old = await run_in_threadpool(pair, await body(request), True)
    data = await run_in_threadpool(make_pdf, report, old)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="matchlens-report.pdf"'})


def event(**values):
    return json.dumps(values) + "\n"


@app.post("/api/chat")
async def chat(request: Request):
    data = await body(request)
    question, history = data.get("question"), data.get("history", [])
    if not isinstance(question, str) or not question.strip() or len(question) > 1200:
        raise HTTPException(422, "Ask a question in 1–1,200 characters.")
    if not isinstance(history, list) or len(history) > 8 or not all(
            isinstance(m, dict) and m.get("role") in ("user", "assistant") and
            isinstance(m.get("content"), str) and len(m["content"]) <= 5000 for m in history):
        raise HTTPException(422, "Invalid recent conversation.")
    report = old = None
    if data.get("input") is not None and not HELLO.fullmatch(question.lower().strip()):
        report, old = await run_in_threadpool(pair, data)
    answer, refs, intent = await run_in_threadpool(guide, report, question, history, old)

    async def stream():
        requested = data.get("use_ai") is True and intent not in {
            "greeting", "empty", "score", "comparison", "tracking", "gaps"}
        if requested:
            model = (await run_in_threadpool(local_ai.models))["chat"]
            if model:
                yield event(mode=model, refs=refs)
                try:
                    facts = await run_in_threadpool(prompt_facts, report, question, history, answer, old)
                    received = False
                    async for token in local_ai.generate(model, facts, history, question):
                        if not isinstance(token, str):
                            raise ValueError("Invalid model response.")
                        received |= bool(token.strip())
                        yield event(delta=token)
                    if received:
                        yield event(done=True)
                        return
                except local_ai.MODEL_ERRORS:
                    pass
        yield event(mode="Guided · AI unavailable" if requested else "Guided", refs=refs, replace=True)
        yield event(delta=answer)
        yield event(done=True)
    return StreamingResponse(stream(), media_type="application/x-ndjson")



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

