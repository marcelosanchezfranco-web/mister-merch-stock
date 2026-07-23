from fastapi import APIRouter

from ..database import get_conn

router = APIRouter(prefix="/api/reportes", tags=["reportes"])


def _condiciones_venta(desde: str, hasta: str, evento: str, alias_show: str = "s", alias_producto: str = "p"):
    condiciones = ["TRUE"]
    params: list = []
    if desde:
        condiciones.append(f"{alias_show}.fecha >= %s")
        params.append(desde)
    if hasta:
        condiciones.append(f"{alias_show}.fecha <= %s")
        params.append(hasta)
    if evento:
        condiciones.append(f"{alias_producto}.evento = %s")
        params.append(evento)
    return condiciones, params


@router.get("/resumen")
def resumen(desde: str = "", hasta: str = "", evento: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if evento:
                cur.execute(
                    "SELECT COALESCE(SUM(stock_central), 0) AS stock_central_total, COUNT(*) AS productos_activos FROM productos WHERE activo = TRUE AND evento = %s",
                    (evento,),
                )
            else:
                cur.execute(
                    "SELECT COALESCE(SUM(stock_central), 0) AS stock_central_total, COUNT(*) AS productos_activos FROM productos WHERE activo = TRUE"
                )
            stock = cur.fetchone()

            condiciones, params = _condiciones_venta(desde, hasta, "", alias_show="s")
            cur.execute(
                f"SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE estado = 'abierto') AS abiertos FROM shows s WHERE {' AND '.join(condiciones)}",
                params,
            )
            shows = cur.fetchone()

            cur.execute(
                f"""
                SELECT COALESCE(SUM(
                    CASE WHEN spp.stock_final IS NULL THEN 0 ELSE
                        (spp.stock_inicial
                            + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                            - spp.stock_final) * sp.precio_venta
                    END
                ), 0) AS monto_total
                FROM show_productos sp
                JOIN show_producto_puestos spp ON spp.show_producto_id = sp.id
                JOIN shows s ON s.id = sp.show_id
                JOIN productos p ON p.id = sp.producto_id
                WHERE {' AND '.join(condiciones)}
                """,
                params,
            )
            ventas = cur.fetchone()

            return {
                "stock_central_total": stock["stock_central_total"],
                "productos_activos": stock["productos_activos"],
                "shows_total": shows["total"],
                "shows_abiertos": shows["abiertos"],
                "monto_vendido_total": ventas["monto_total"],
            }
    finally:
        conn.close()


@router.get("/productos-mas-vendidos")
def productos_mas_vendidos(limite: int = 10, desde: str = "", hasta: str = "", evento: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            condiciones, params = _condiciones_venta(desde, hasta, evento)
            cur.execute(
                f"""
                SELECT
                    p.id, p.nombre, p.categoria, p.evento,
                    COALESCE(SUM(
                        CASE WHEN spp.stock_final IS NULL THEN 0 ELSE
                            (spp.stock_inicial
                                + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                                - spp.stock_final)
                        END
                    ), 0) AS unidades_vendidas,
                    COALESCE(SUM(
                        CASE WHEN spp.stock_final IS NULL THEN 0 ELSE
                            (spp.stock_inicial
                                + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                                - spp.stock_final) * sp.precio_venta
                        END
                    ), 0) AS monto_vendido
                FROM productos p
                JOIN show_productos sp ON sp.producto_id = p.id
                JOIN show_producto_puestos spp ON spp.show_producto_id = sp.id
                JOIN shows s ON s.id = sp.show_id
                WHERE {' AND '.join(condiciones)}
                GROUP BY p.id
                ORDER BY unidades_vendidas DESC
                LIMIT %s
                """,
                params + [limite],
            )
            return cur.fetchall()
    finally:
        conn.close()
