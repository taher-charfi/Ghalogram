from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import WEB_DIR

from .routers import admin, auth, coops, field, reports, requests_admin, requests_public
from .sealing import signing_key

@asynccontextmanager
async def lifespan(_app: FastAPI):
    signing_key()   # fail fast if the signing key is missing in production
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Ghalogram API",
    version="0.1.0",
    description="Sessions from the wand, estimation, sealed reports, verification and cooperative volumes.",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, field.router, reports.router, coops.router, admin.router, requests_admin.router,
          requests_public.router):
    app.include_router(r)


# ---------------------------------------------------------------- client web pages (software/web)
if WEB_DIR.exists():
    app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")

    @app.middleware("http")
    async def revalidate_web_files(request, call_next):
        """Browsers must check the page's scripts and styles on every load (a cheap 304 when unchanged),
        otherwise they keep an old version after an update."""
        response = await call_next(request)
        if request.url.path.startswith("/web/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    def _page():
        return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/r/{share_token}", include_in_schema=False)
    def report_page(share_token: str):
        return _page()

    @app.get("/v", include_in_schema=False)
    @app.get("/v/{code}", include_in_schema=False)
    def verify_page(code: str | None = None):
        return _page()

    # grower's request: form, private tracking link, owner's consent link (docs/demande-et-verger)
    @app.get("/demande", include_in_schema=False)
    @app.get("/suivi/{token}", include_in_schema=False)
    @app.get("/accord/{token}", include_in_schema=False)
    def request_pages(token: str | None = None):
        return _page()

    @app.get("/c", include_in_schema=False)
    def coop_page():
        return _page()

    @app.get("/bo", include_in_schema=False)
    @app.get("/bo/{section}", include_in_schema=False)
    def backoffice_page(section: str | None = None):
        return _page()

    @app.get("/", include_in_schema=False)
    def home_page():
        return _page()


@app.get("/health", tags=["public"])
def health():
    return {"status": "ok"}
