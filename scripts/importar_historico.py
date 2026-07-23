"""
Importa el historial de la gira "31 Minutos" desde el Excel de conteo manual
(Conteo_31Minutos_Gira_v2.xlsx) como datos iniciales del sistema.

Uso:
    python scripts/importar_historico.py "ruta\\al\\Conteo_31Minutos_Gira_v2.xlsx"

Crea:
- Un producto por cada fila de detalle del Excel (categoría tomada del encabezado de sección).
- Los 4 shows históricos (Monticello, Concepción, Temuco, Puerto Montt), ya cerrados,
  cada uno con un único puesto ("Puesto único"), precio de venta 0 (el Excel no manejaba precios).
- El stock_final de Puerto Montt de cada producto queda como su stock_central actual.

Es seguro correrlo una sola vez sobre una base de datos recién creada (vacía).
"""
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.database import get_conn, init_db  # noqa: E402

SHEETS = ["Monticello", "Concepcion", "Temuco", "Puerto Montt"]


def leer_hoja(ws, stock_final_previo):
    """Devuelve lista de (nombre, categoria, stock_inicial, stock_final) y el dict
    de stock_final de esta hoja (para pasarlo a la siguiente)."""
    filas = []
    stock_final_actual = {}
    categoria_actual = None

    for row in ws.iter_rows(min_row=5, max_row=200):
        row_num = row[0].row
        nombre = row[0].value
        b_val = row[1].value
        c_val = row[2].value

        if nombre is None:
            continue
        if "TOTAL" in str(nombre):
            break

        if b_val is None and c_val is None:
            categoria_actual = str(nombre)
            continue

        if isinstance(b_val, str) and b_val.startswith("="):
            stock_inicial = stock_final_previo.get(row_num, 0)
        elif isinstance(b_val, (int, float)):
            stock_inicial = b_val
        else:
            stock_inicial = 0

        if isinstance(c_val, str) and c_val.startswith("="):
            formula = c_val[1:]
            if formula == f"B{row_num}":
                stock_final = stock_inicial
            elif formula.startswith(f"B{row_num}-"):
                resta = float(formula.split("-", 1)[1])
                stock_final = stock_inicial - resta
            else:
                stock_final = stock_inicial
        elif isinstance(c_val, (int, float)):
            stock_final = c_val
        else:
            stock_final = stock_inicial

        stock_final_actual[row_num] = stock_final
        filas.append((str(nombre), categoria_actual, float(stock_inicial), float(stock_final)))

    return filas, stock_final_actual


def main():
    if len(sys.argv) < 2:
        print("Uso: python scripts/importar_historico.py <ruta al Excel>")
        sys.exit(1)

    ruta_excel = sys.argv[1]
    wb = load_workbook(ruta_excel, data_only=False)

    datos_por_hoja = {}
    stock_final_previo = {}
    for sheet_name in SHEETS:
        ws = wb[sheet_name]
        filas, stock_final_previo = leer_hoja(ws, stock_final_previo)
        datos_por_hoja[sheet_name] = filas
        print(f"{sheet_name}: {len(filas)} productos leídos")

    init_db()
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            productos_id = {}

            def obtener_o_crear_producto(nombre, categoria):
                if nombre in productos_id:
                    return productos_id[nombre]
                cur.execute(
                    "INSERT INTO productos (nombre, categoria, stock_central) VALUES (%s, %s, 0) RETURNING id",
                    (nombre, categoria),
                )
                pid = cur.fetchone()["id"]
                productos_id[nombre] = pid
                return pid

            for sheet_name in SHEETS:
                cur.execute(
                    "INSERT INTO shows (nombre, fecha, estado, fecha_cierre) VALUES (%s, CURRENT_DATE, 'cerrado', now()) RETURNING id",
                    (sheet_name,),
                )
                show_id = cur.fetchone()["id"]
                cur.execute(
                    "INSERT INTO puestos (show_id, nombre) VALUES (%s, 'Puesto único') RETURNING id",
                    (show_id,),
                )
                puesto_id = cur.fetchone()["id"]

                for nombre, categoria, stock_inicial, stock_final in datos_por_hoja[sheet_name]:
                    producto_id = obtener_o_crear_producto(nombre, categoria)
                    cur.execute(
                        """
                        INSERT INTO show_productos (show_id, producto_id, precio_venta)
                        VALUES (%s, %s, 0)
                        ON CONFLICT (show_id, producto_id) DO NOTHING
                        RETURNING id
                        """,
                        (show_id, producto_id),
                    )
                    row = cur.fetchone()
                    if row is None:
                        cur.execute(
                            "SELECT id FROM show_productos WHERE show_id = %s AND producto_id = %s",
                            (show_id, producto_id),
                        )
                        row = cur.fetchone()
                    show_producto_id = row["id"]

                    cur.execute(
                        """
                        INSERT INTO show_producto_puestos (show_producto_id, puesto_id, stock_inicial, stock_final)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (show_producto_id, puesto_id, stock_inicial, stock_final),
                    )

                print(f"Show '{sheet_name}' importado ({len(datos_por_hoja[sheet_name])} productos)")

            # Stock central final = lo que quedo en Puerto Montt
            for nombre, _, _, stock_final in datos_por_hoja["Puerto Montt"]:
                cur.execute(
                    "UPDATE productos SET stock_central = %s WHERE id = %s",
                    (stock_final, productos_id[nombre]),
                )

        conn.commit()
        print(f"\nOK: {len(productos_id)} productos, {len(SHEETS)} shows importados.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
