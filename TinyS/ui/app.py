"""Thin FastAPI search UI: one route, one template. Talks only to
index.db via IndexStore — never touches crawl.db, keeping the UI (and the
querier it calls into) fully decoupled from the crawler.

A fresh IndexStore connection is opened per request rather than one shared
across the app's lifetime: sqlite3 connections aren't safe to share across
threads without care, and since this route only ever reads, the cost of a
short-lived connection per request is negligible at this scale.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from querier.bm25 import search
from storage.index_store import IndexStore
from ui.rendering import render_snippet_html

TEMPLATES_DIR = Path(__file__).parent / "templates"


def create_app(index_db_path: str) -> FastAPI:
    app = FastAPI(title="TinyS")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    templates.env.filters["highlight"] = render_snippet_html

    @app.get("/", response_class=HTMLResponse)
    def search_page(request: Request, q: str = "") -> HTMLResponse:
        results = []
        if q.strip():
            with IndexStore(index_db_path) as store:
                results = search(q, store)
        return templates.TemplateResponse(request, "results.html", {"query": q, "results": results})

    return app
