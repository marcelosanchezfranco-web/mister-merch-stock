from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .database import init_db
from .routers import productos, reportes, shows

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Mister Merch - Control de Stock y Ventas")

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

app.include_router(productos.router)
app.include_router(shows.router)
app.include_router(reportes.router)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/")
def home_view(request: Request):
    return templates.TemplateResponse("shows.html", {"request": request, "active": "shows"})


@app.get("/productos")
def productos_view(request: Request):
    return templates.TemplateResponse("productos.html", {"request": request, "active": "productos"})


@app.get("/shows/{show_id}")
def show_detalle_view(request: Request, show_id: int):
    return templates.TemplateResponse(
        "show_detalle.html", {"request": request, "show_id": show_id, "active": "shows"}
    )


@app.get("/reportes")
def reportes_view(request: Request):
    return templates.TemplateResponse("reportes.html", {"request": request, "active": "reportes"})
