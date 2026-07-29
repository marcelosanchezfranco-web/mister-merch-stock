from io import BytesIO

import psycopg
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font

from ..database import get_conn
from ..models import (
    AsociarProductoIn,
    CierreShowIn,
    MontoEfectivoIn,
    PrecioIn,
    PuestoIn,
    ReposicionIn,
    ShowIn,
    StockFinalIn,
)

router = APIRouter(prefix="/api/shows", tags=["shows"])

# Fragmento SQL reutilizado: vendido y monto vendido por cada show_producto_puesto,
# incluyendo reposiciones acumuladas.
CALCULOS_PUESTO = """
    spp.stock_inicial
        + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
        AS stock_inicial_efectivo,
    CASE WHEN spp.stock_final IS NULL THEN NULL ELSE
        (spp.stock_inicial
            + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
            - spp.stock_final)
    END AS vendido
"""


@router.get("")
def listar(desde: str = "", hasta: str = "", evento: str = ""):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            condiciones = ["TRUE"]
            params: list = []
            if desde:
                condiciones.append("s.fecha >= %s")
                params.append(desde)
            if hasta:
                condiciones.append("s.fecha <= %s")
                params.append(hasta)
            if evento:
                condiciones.append(
                    """
                    EXISTS (
                        SELECT 1 FROM show_productos sp2
                        JOIN productos p2 ON p2.id = sp2.producto_id
                        WHERE sp2.show_id = s.id AND p2.evento = %s
                    )
                    """
                )
                params.append(evento)

            cur.execute(
                f"""
                SELECT
                    s.id, s.nombre, s.fecha, s.estado, s.fecha_cierre, s.monto_efectivo,
                    COALESCE(SUM(
                        CASE WHEN spp.stock_final IS NULL THEN 0 ELSE
                            (spp.stock_inicial
                                + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                                - spp.stock_final) * sp.precio_venta
                        END
                    ), 0) AS monto_vendido,
                    COALESCE(SUM(
                        CASE WHEN spp.stock_final IS NULL THEN 0 ELSE
                            (spp.stock_inicial
                                + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                                - spp.stock_final)
                        END
                    ), 0) AS unidades_vendidas
                FROM shows s
                LEFT JOIN show_productos sp ON sp.show_id = s.id
                LEFT JOIN show_producto_puestos spp ON spp.show_producto_id = sp.id
                WHERE {" AND ".join(condiciones)}
                GROUP BY s.id
                ORDER BY s.fecha DESC, s.id DESC
                """,
                params,
            )
            return cur.fetchall()
    finally:
        conn.close()


@router.post("")
def crear(show: ShowIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO shows (nombre, fecha) VALUES (%s, %s) RETURNING id, nombre, fecha, estado, fecha_cierre",
                (show.nombre, show.fecha),
            )
            row = cur.fetchone()
            for nombre_puesto in (show.puestos or ["Puesto único"]):
                cur.execute(
                    "INSERT INTO puestos (show_id, nombre) VALUES (%s, %s)",
                    (row["id"], nombre_puesto),
                )
        conn.commit()
        return row
    finally:
        conn.close()


@router.get("/{show_id}")
def detalle(show_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre, fecha, estado, fecha_cierre, monto_efectivo FROM shows WHERE id = %s",
                (show_id,),
            )
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")

            cur.execute(
                "SELECT id, nombre FROM puestos WHERE show_id = %s ORDER BY id",
                (show_id,),
            )
            show["puestos"] = cur.fetchall()

            cur.execute(
                f"""
                SELECT
                    sp.id AS show_producto_id, sp.producto_id, p.nombre AS producto_nombre,
                    p.categoria, sp.precio_venta,
                    spp.id AS show_producto_puesto_id, spp.puesto_id, pu.nombre AS puesto_nombre,
                    spp.stock_inicial, spp.stock_final,
                    {CALCULOS_PUESTO}
                FROM show_productos sp
                JOIN productos p ON p.id = sp.producto_id
                JOIN show_producto_puestos spp ON spp.show_producto_id = sp.id
                JOIN puestos pu ON pu.id = spp.puesto_id
                WHERE sp.show_id = %s
                ORDER BY p.categoria NULLS LAST, p.nombre, pu.id
                """,
                (show_id,),
            )
            show["items"] = cur.fetchall()

            ids_spp = [item["show_producto_puesto_id"] for item in show["items"]]
            if ids_spp:
                cur.execute(
                    """
                    SELECT id, show_producto_puesto_id, cantidad, fecha
                    FROM reposiciones
                    WHERE show_producto_puesto_id = ANY(%s)
                    ORDER BY fecha
                    """,
                    (ids_spp,),
                )
                show["reposiciones"] = cur.fetchall()
            else:
                show["reposiciones"] = []

            return show
    finally:
        conn.close()


@router.post("/{show_id}/puestos")
def agregar_puesto(show_id: int, puesto: PuestoIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")
            if show["estado"] != "abierto":
                raise HTTPException(400, "El show está cerrado")

            cur.execute(
                "INSERT INTO puestos (show_id, nombre) VALUES (%s, %s) RETURNING id, nombre",
                (show_id, puesto.nombre),
            )
            row = cur.fetchone()
        conn.commit()
        return row
    finally:
        conn.close()


@router.post("/{show_id}/productos")
def asociar_producto(show_id: int, datos: AsociarProductoIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")

            show_cerrado = show["estado"] == "cerrado"
            if show_cerrado:
                if datos.stock_final_por_puesto is None:
                    raise HTTPException(
                        400,
                        "Este show ya está cerrado: debes ingresar también el stock final de cada puesto",
                    )
                if set(datos.stock_final_por_puesto.keys()) != set(datos.stock_inicial_por_puesto.keys()):
                    raise HTTPException(
                        400,
                        "Debes ingresar el stock final para los mismos puestos donde ingresaste stock inicial",
                    )

            cur.execute(
                "SELECT stock_central FROM productos WHERE id = %s",
                (datos.producto_id,),
            )
            producto = cur.fetchone()
            if producto is None:
                raise HTTPException(404, "Producto no encontrado")

            total_inicial = sum(datos.stock_inicial_por_puesto.values())
            total_final = sum(datos.stock_final_por_puesto.values()) if show_cerrado else 0
            # Lo que efectivamente sale del stock central: si el show ya esta cerrado,
            # el sobrante (stock final) vuelve de inmediato, igual que en un cierre normal.
            neto_stock_central = total_inicial - total_final

            if neto_stock_central > float(producto["stock_central"]):
                raise HTTPException(
                    400,
                    f"Stock central insuficiente: disponible {producto['stock_central']}, se necesitan {neto_stock_central}",
                )

            cur.execute(
                """
                INSERT INTO show_productos (show_id, producto_id, precio_venta)
                VALUES (%s, %s, %s)
                ON CONFLICT (show_id, producto_id) DO UPDATE SET precio_venta = EXCLUDED.precio_venta
                RETURNING id
                """,
                (show_id, datos.producto_id, datos.precio_venta),
            )
            show_producto_id = cur.fetchone()["id"]

            for puesto_id, cantidad in datos.stock_inicial_por_puesto.items():
                if show_cerrado:
                    stock_final = datos.stock_final_por_puesto[puesto_id]
                    cur.execute(
                        """
                        INSERT INTO show_producto_puestos (show_producto_id, puesto_id, stock_inicial, stock_final)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (show_producto_id, puesto_id)
                            DO UPDATE SET stock_inicial = show_producto_puestos.stock_inicial + EXCLUDED.stock_inicial,
                                          stock_final = COALESCE(show_producto_puestos.stock_final, 0) + EXCLUDED.stock_final
                        """,
                        (show_producto_id, puesto_id, cantidad, stock_final),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO show_producto_puestos (show_producto_id, puesto_id, stock_inicial)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (show_producto_id, puesto_id)
                            DO UPDATE SET stock_inicial = show_producto_puestos.stock_inicial + EXCLUDED.stock_inicial
                        """,
                        (show_producto_id, puesto_id, cantidad),
                    )

            cur.execute(
                "UPDATE productos SET stock_central = stock_central - %s WHERE id = %s",
                (neto_stock_central, datos.producto_id),
            )
        conn.commit()
        return {"ok": True, "show_producto_id": show_producto_id}
    finally:
        conn.close()


@router.delete("/{show_id}/productos/{show_producto_id}")
def quitar_producto(show_id: int, show_producto_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")
            if show["estado"] != "abierto":
                raise HTTPException(400, "El show está cerrado. Reabrilo para quitar productos.")

            cur.execute(
                "SELECT id, producto_id FROM show_productos WHERE id = %s AND show_id = %s",
                (show_producto_id, show_id),
            )
            sp = cur.fetchone()
            if sp is None:
                raise HTTPException(404, "Producto no encontrado en este show")

            cur.execute(
                """
                SELECT spp.id,
                    spp.stock_inicial + COALESCE(
                        (SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0
                    ) AS a_devolver
                FROM show_producto_puestos spp
                WHERE spp.show_producto_id = %s
                """,
                (show_producto_id,),
            )
            puestos = cur.fetchall()
            total_a_devolver = sum(float(p["a_devolver"]) for p in puestos)

            spp_ids = [p["id"] for p in puestos]
            if spp_ids:
                cur.execute("DELETE FROM reposiciones WHERE show_producto_puesto_id = ANY(%s)", (spp_ids,))
                cur.execute("DELETE FROM show_producto_puestos WHERE id = ANY(%s)", (spp_ids,))
            cur.execute("DELETE FROM show_productos WHERE id = %s", (show_producto_id,))

            cur.execute(
                "UPDATE productos SET stock_central = stock_central + %s WHERE id = %s",
                (total_a_devolver, sp["producto_id"]),
            )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@router.put("/{show_id}/productos/{show_producto_id}/precio")
def editar_precio(show_id: int, show_producto_id: int, datos: PrecioIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE show_productos SET precio_venta = %s
                WHERE id = %s AND show_id = %s
                RETURNING id, precio_venta
                """,
                (datos.precio_venta, show_producto_id, show_id),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(404, "Producto no encontrado en este show")
        conn.commit()
        return row
    finally:
        conn.close()


@router.put("/{show_id}/puestos/{show_producto_puesto_id}/stock-final")
def guardar_stock_final(show_id: int, show_producto_puesto_id: int, datos: StockFinalIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE show_producto_puestos spp
                SET stock_final = %s
                FROM show_productos sp
                WHERE spp.id = %s
                  AND spp.show_producto_id = sp.id
                  AND sp.show_id = %s
                RETURNING spp.id, spp.stock_final,
                    spp.stock_inicial
                        + COALESCE((SELECT SUM(r.cantidad) FROM reposiciones r WHERE r.show_producto_puesto_id = spp.id), 0)
                    AS stock_inicial_efectivo
                """,
                (datos.stock_final, show_producto_puesto_id, show_id),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(404, "Puesto no encontrado en este show")
        conn.commit()
        return row
    finally:
        conn.close()


@router.post("/{show_id}/reposiciones")
def registrar_reposicion(show_id: int, datos: ReposicionIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")
            if show["estado"] != "abierto":
                raise HTTPException(400, "El show está cerrado")

            cur.execute(
                """
                SELECT sp.producto_id, p.stock_central
                FROM show_producto_puestos spp
                JOIN show_productos sp ON sp.id = spp.show_producto_id
                JOIN productos p ON p.id = sp.producto_id
                WHERE spp.id = %s
                """,
                (datos.show_producto_puesto_id,),
            )
            fila = cur.fetchone()
            if fila is None:
                raise HTTPException(404, "Producto/puesto no encontrado en este show")
            if datos.cantidad > float(fila["stock_central"]):
                raise HTTPException(
                    400,
                    f"Stock central insuficiente: disponible {fila['stock_central']}, solicitado {datos.cantidad}",
                )

            cur.execute(
                "INSERT INTO reposiciones (show_producto_puesto_id, cantidad) VALUES (%s, %s) RETURNING id, fecha",
                (datos.show_producto_puesto_id, datos.cantidad),
            )
            row = cur.fetchone()

            cur.execute(
                "UPDATE productos SET stock_central = stock_central - %s WHERE id = %s",
                (datos.cantidad, fila["producto_id"]),
            )
        conn.commit()
        return row
    finally:
        conn.close()


@router.post("/{show_id}/cerrar")
def cerrar_show(show_id: int, datos: CierreShowIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")
            if show["estado"] != "abierto":
                raise HTTPException(400, "El show ya está cerrado")

            cur.execute(
                """
                SELECT spp.id FROM show_producto_puestos spp
                JOIN show_productos sp ON sp.id = spp.show_producto_id
                WHERE sp.show_id = %s
                """,
                (show_id,),
            )
            todos_ids = {r["id"] for r in cur.fetchall()}
            enviados_ids = {item.show_producto_puesto_id for item in datos.items}
            if todos_ids != enviados_ids:
                raise HTTPException(
                    400,
                    "Debes ingresar el stock final de todos los productos/puestos del show antes de cerrarlo",
                )

            for item in datos.items:
                cur.execute(
                    """
                    UPDATE show_producto_puestos SET stock_final = %s
                    WHERE id = %s
                    RETURNING (SELECT sp.producto_id FROM show_productos sp WHERE sp.id = show_producto_id)
                    """,
                    (item.stock_final, item.show_producto_puesto_id),
                )
                producto_id = cur.fetchone()["producto_id"]
                cur.execute(
                    "UPDATE productos SET stock_central = stock_central + %s WHERE id = %s",
                    (item.stock_final, producto_id),
                )

            cur.execute(
                "UPDATE shows SET estado = 'cerrado', fecha_cierre = now(), monto_efectivo = %s WHERE id = %s",
                (datos.monto_efectivo, show_id),
            )
        conn.commit()
        return {"ok": True}
    except psycopg.Error:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.post("/{show_id}/reabrir")
def reabrir_show(show_id: int):
    """Vuelve un show cerrado a 'abierto' sin tocar el stock ni los productos ya
    cargados (stock_final, precios, stock central). Solo limpia el estado de
    cierre para poder seguir editando y volver a cerrarlo mas adelante."""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT estado FROM shows WHERE id = %s", (show_id,))
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")
            if show["estado"] != "cerrado":
                raise HTTPException(400, "El show ya está abierto")

            cur.execute(
                "UPDATE shows SET estado = 'abierto', fecha_cierre = NULL, monto_efectivo = NULL WHERE id = %s RETURNING id, estado",
                (show_id,),
            )
            row = cur.fetchone()
        conn.commit()
        return row
    finally:
        conn.close()


@router.get("/{show_id}/exportar")
def exportar_show(show_id: int):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre, fecha, estado, monto_efectivo FROM shows WHERE id = %s",
                (show_id,),
            )
            show = cur.fetchone()
            if show is None:
                raise HTTPException(404, "Show no encontrado")

            cur.execute(
                f"""
                SELECT
                    p.nombre AS producto_nombre, p.categoria, pu.nombre AS puesto_nombre,
                    sp.precio_venta, spp.stock_inicial, spp.stock_final,
                    {CALCULOS_PUESTO}
                FROM show_productos sp
                JOIN productos p ON p.id = sp.producto_id
                JOIN show_producto_puestos spp ON spp.show_producto_id = sp.id
                JOIN puestos pu ON pu.id = spp.puesto_id
                WHERE sp.show_id = %s
                ORDER BY p.categoria NULLS LAST, p.nombre, pu.id
                """,
                (show_id,),
            )
            items = cur.fetchall()
    finally:
        conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Detalle venta"

    ws.append([f"Show: {show['nombre']}", "", f"Fecha: {show['fecha']}", "", f"Estado: {show['estado']}"])
    ws.append([])

    headers = [
        "Producto", "Categoría", "Puesto", "Precio", "Stock inicial",
        "Inicial efectivo (con reposiciones)", "Stock final", "Vendido", "Monto vendido",
    ]
    ws.append(headers)
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)

    total_vendido = 0
    total_monto = 0
    for it in items:
        vendido = it["vendido"]
        monto = float(vendido) * float(it["precio_venta"]) if vendido is not None else None
        if vendido is not None:
            total_vendido += float(vendido)
        if monto is not None:
            total_monto += monto
        ws.append([
            it["producto_nombre"],
            it["categoria"] or "",
            it["puesto_nombre"],
            float(it["precio_venta"]),
            float(it["stock_inicial"]),
            float(it["stock_inicial_efectivo"]),
            float(it["stock_final"]) if it["stock_final"] is not None else None,
            float(vendido) if vendido is not None else None,
            round(monto, 2) if monto is not None else None,
        ])

    ws.append([])
    fila_total = ["TOTAL", "", "", "", "", "", "", total_vendido, round(total_monto, 2)]
    ws.append(fila_total)
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)

    if show["estado"] == "cerrado":
        monto_efectivo = float(show["monto_efectivo"] or 0)
        monto_tarjeta = total_monto - monto_efectivo
        ws.append([])
        ws.append(["Monto efectivo", monto_efectivo])
        ws.append(["Monto tarjeta (diferencia)", round(monto_tarjeta, 2)])
        ws.append(["Monto total", round(total_monto, 2)])

    for col in ws.columns:
        largo = max((len(str(c.value)) for c in col if c.value is not None), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(45, largo + 2)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    nombre_archivo = f"venta_{show['nombre'].replace(' ', '_')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={nombre_archivo}"},
    )


@router.put("/{show_id}/monto-efectivo")
def editar_monto_efectivo(show_id: int, datos: MontoEfectivoIn):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE shows SET monto_efectivo = %s WHERE id = %s RETURNING id, monto_efectivo",
                (datos.monto_efectivo, show_id),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(404, "Show no encontrado")
        conn.commit()
        return row
    finally:
        conn.close()
