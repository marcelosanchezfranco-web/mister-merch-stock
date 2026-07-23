from fastapi import APIRouter, HTTPException

from ..database import get_conn
from ..models import ProductoIn

router = APIRouter(prefix="/api/productos", tags=["productos"])

COLUMNAS = "id, nombre, categoria, evento, stock_central, activo"


@router.get("")
def listar(activos: bool = True, q: str = "", evento: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            query = f"SELECT {COLUMNAS} FROM productos WHERE TRUE"
            params: list = []
            if activos:
                query += " AND activo = TRUE"
            if q:
                query += " AND nombre ILIKE %s"
                params.append(f"%{q}%")
            if evento:
                query += " AND evento = %s"
                params.append(evento)
            query += " ORDER BY categoria NULLS LAST, nombre"
            cur.execute(query, params)
            return cur.fetchall()
    finally:
        conn.close()


@router.get("/categorias")
def listar_categorias():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT categoria FROM productos WHERE categoria IS NOT NULL ORDER BY categoria")
            return [row["categoria"] for row in cur.fetchall()]
    finally:
        conn.close()


@router.get("/eventos")
def listar_eventos():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT evento FROM productos WHERE evento IS NOT NULL ORDER BY evento")
            return [row["evento"] for row in cur.fetchall()]
    finally:
        conn.close()


@router.post("")
def crear(producto: ProductoIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO productos (nombre, categoria, evento, stock_central)
                VALUES (%s, %s, %s, %s)
                RETURNING {COLUMNAS}
                """,
                (producto.nombre, producto.categoria, producto.evento, producto.stock_central),
            )
            row = cur.fetchone()
        conn.commit()
        return row
    finally:
        conn.close()


@router.put("/{producto_id}")
def actualizar(producto_id: int, producto: ProductoIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE productos
                SET nombre = %s, categoria = %s, evento = %s, stock_central = %s
                WHERE id = %s
                RETURNING {COLUMNAS}
                """,
                (producto.nombre, producto.categoria, producto.evento, producto.stock_central, producto_id),
            )
            row = cur.fetchone()
        if row is None:
            raise HTTPException(404, "Producto no encontrado")
        conn.commit()
        return row
    finally:
        conn.close()


@router.delete("/{producto_id}")
def eliminar(producto_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE productos SET activo = FALSE WHERE id = %s RETURNING id",
                (producto_id,),
            )
            row = cur.fetchone()
        if row is None:
            raise HTTPException(404, "Producto no encontrado")
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()
