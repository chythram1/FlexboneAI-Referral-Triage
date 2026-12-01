"""Referral triage web app.

Run:  .venv/bin/python app.py   then open http://localhost:8765  (set PORT to change it)
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()

from triage import extract_llm  # noqa: E402  (after load_dotenv so the key is visible)
from triage.pipeline import PACKETS, all_packets, process  # noqa: E402

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Referral triage")


@app.middleware("http")
async def no_stale_pages(request, call_next):
    # Make the browser re-check the page and its scripts on every load, so a plain
    # refresh always shows the current version during development and demos.
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _packet_path(pid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", pid):
        raise HTTPException(400, "Bad packet id")
    p = PACKETS / f"{pid}.pdf"
    if not p.exists():
        raise HTTPException(404, "Packet not found")
    return p


@app.get("/api/status")
def status():
    if not extract_llm.available():
        return {"llm": False, "model": None}
    try:
        return {"llm": True, "model": extract_llm.model()}
    except Exception:
        return {"llm": True, "model": "model unavailable"}


@app.get("/api/how")
def how():
    """What the How it works tab shows from the code itself, so it can't drift from it."""
    from triage.extract_rules import HISTORICAL, NEG_WORDS
    from triage.pipeline import VERSION
    from triage.vocab import CONCEPTS, OUT_OF_SCOPE
    keys = ("label", "category", "specialty", "patterns", "require")
    return {
        "version": VERSION,
        "concepts": {k: {f: v[f] for f in keys if f in v} for k, v in CONCEPTS.items()},
        "out_of_scope": sorted(OUT_OF_SCOPE),
        "neg_words": sorted(NEG_WORDS),
        "historical": HISTORICAL.pattern,
    }


@app.get("/api/packets")
def packets():
    return all_packets()


@app.get("/api/packets/{pid}")
def packet(pid: str):
    return process(_packet_path(pid))


@app.post("/api/packets/{pid}/rerun")
def rerun(pid: str):
    return process(_packet_path(pid), force=True)


@app.delete("/api/packets/{pid}")
def delete_packet(pid: str):
    """Remove a packet from the queue: its PDF, its saved results and its notes."""
    import hashlib

    from triage.pipeline import CACHE

    path = _packet_path(pid)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    for f in CACHE.glob(f"{sha}-*.json"):
        f.unlink(missing_ok=True)
    (ROOT / "notes" / f"{pid}.json").unlink(missing_ok=True)
    path.unlink()
    return {"deleted": pid}


@app.get("/api/packets/{pid}/pdf")
def packet_pdf(pid: str):
    return FileResponse(_packet_path(pid), media_type="application/pdf")


# ---------------- notes and annotations ----------------
# Stored per packet in notes/{pid}.json, which is gitignored because notes are about real patients.
NOTES = ROOT / "notes"


class NoteIn(BaseModel):
    text: str = Field(..., max_length=5000)


class Rect(BaseModel):
    x: float
    y: float
    w: float
    h: float


class AnnotationIn(BaseModel):
    page: int = Field(..., ge=1)
    quote: str = Field(..., min_length=1, max_length=2000)
    rects: list[Rect] = Field(default_factory=list, max_length=200)
    text: str = Field("", max_length=5000)


def _notes_file(pid: str) -> Path:
    _packet_path(pid)  # validates the id and that the packet exists
    return NOTES / f"{pid}.json"


def _load_notes(pid: str) -> dict:
    f = _notes_file(pid)
    if f.exists():
        return json.loads(f.read_text())
    return {"notes": [], "annotations": []}


def _save_notes(pid: str, data: dict) -> None:
    NOTES.mkdir(exist_ok=True)
    f = _notes_file(pid)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(f)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@app.get("/api/packets/{pid}/notes")
def get_notes(pid: str):
    return _load_notes(pid)


@app.post("/api/packets/{pid}/notes")
def add_note(pid: str, body: NoteIn):
    if not body.text.strip():
        raise HTTPException(400, "Write something before saving the note.")
    data = _load_notes(pid)
    note = {"id": uuid.uuid4().hex[:12], "text": body.text.strip(), "created": _now(), "updated": None}
    data["notes"].append(note)
    _save_notes(pid, data)
    return note


@app.post("/api/packets/{pid}/annotations")
def add_annotation(pid: str, body: AnnotationIn):
    data = _load_notes(pid)
    ann = {"id": uuid.uuid4().hex[:12], "page": body.page, "quote": body.quote.strip(),
           "rects": [r.model_dump() for r in body.rects], "text": body.text.strip(), "created": _now(), "updated": None}
    data["annotations"].append(ann)
    _save_notes(pid, data)
    return ann


def _find(data: dict, item_id: str):
    for kind in ("notes", "annotations"):
        for i, item in enumerate(data[kind]):
            if item["id"] == item_id:
                return kind, i
    raise HTTPException(404, "Note not found")


@app.put("/api/packets/{pid}/notes/{item_id}")
def edit_item(pid: str, item_id: str, body: NoteIn):
    data = _load_notes(pid)
    kind, i = _find(data, item_id)
    if kind == "notes" and not body.text.strip():
        raise HTTPException(400, "A note can't be empty. Delete it instead.")
    data[kind][i]["text"] = body.text.strip()
    data[kind][i]["updated"] = _now()
    _save_notes(pid, data)
    return data[kind][i]


@app.delete("/api/packets/{pid}/notes/{item_id}")
def delete_item(pid: str, item_id: str):
    data = _load_notes(pid)
    kind, i = _find(data, item_id)
    data[kind].pop(i)
    _save_notes(pid, data)
    return {"ok": True}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    name = Path(file.filename or "packet.pdf").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Upload a PDF packet.")
    stem = re.sub(r"[^A-Za-z0-9_.\-]+", "_", Path(name).stem)[:60] or "packet"
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "That file is not a PDF.")
    dest = PACKETS / f"{stem}.pdf"
    i = 2
    while dest.exists() and dest.read_bytes() != data:
        dest = PACKETS / f"{stem}_{i}.pdf"
        i += 1
    dest.write_bytes(data)
    try:
        res = process(dest)
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not read this PDF: {type(e).__name__}")
    return {"id": res["id"]}


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

if __name__ == "__main__":
    import os
    import socket

    import uvicorn

    port = int(os.getenv("PORT", "8765"))
    for candidate in range(port, port + 50):  # skip ports other programs already use
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", candidate)) != 0:
                port = candidate
                break
    print(f"Referral triage running at http://localhost:{port}", flush=True)
    uvicorn.run("app:app", host="127.0.0.1", port=port, reload=False)
