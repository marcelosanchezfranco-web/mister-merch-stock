"""
Importa la orden de produccion (PRODUCCION_31_minutos.xlsx) como productos nuevos
en el stock central: poleras (Bodoque, Juanin, Patana, Guaripolo) en 2 colores
(Negra/Blanca) y polerones de los mismos modelos solo en Negra.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.database import get_conn, init_db  # noqa: E402

EVENTO = "31 Minutos"

# (modelo, talla, cantidad_negra, cantidad_blanca)
POLERAS = [
    ("Bodoque", 8, 10, 10), ("Bodoque", 12, 10, 10), ("Bodoque", "S", 12, 6),
    ("Bodoque", "M", 12, 6), ("Bodoque", "L", 12, 6), ("Bodoque", "XL", 12, 6),

    ("Juanin", 8, 10, 10), ("Juanin", 12, 10, 10), ("Juanin", "S", 10, 6),
    ("Juanin", "M", 10, 6), ("Juanin", "L", 10, 6), ("Juanin", "XL", 10, 6),

    ("Patana", 8, 10, 10), ("Patana", 12, 10, 10), ("Patana", "S", 6, 6),
    ("Patana", "M", 6, 6), ("Patana", "L", 6, 6), ("Patana", "XL", 6, 6),

    ("Guaripolo", 8, 10, 10), ("Guaripolo", 12, 10, 10), ("Guaripolo", "S", 10, 6),
    ("Guaripolo", "M", 10, 6), ("Guaripolo", "L", 10, 6), ("Guaripolo", "XL", 10, 6),
]

# (modelo, talla, cantidad_negra)
POLERONES = [
    ("Bodoque", "S", 10), ("Bodoque", "M", 10), ("Bodoque", "L", 10), ("Bodoque", "XL", 10),
    ("Juanin", "S", 6), ("Juanin", "M", 6), ("Juanin", "L", 6), ("Juanin", "XL", 6),
    ("Patana", "S", 6), ("Patana", "M", 6), ("Patana", "L", 6), ("Patana", "XL", 6),
    ("Guaripolo", "S", 6), ("Guaripolo", "M", 6), ("Guaripolo", "L", 6), ("Guaripolo", "XL", 6),
]


def main():
    productos = []
    for modelo, talla, negra, blanca in POLERAS:
        productos.append((f"Polera {modelo} Negra {talla}", "POLERAS DE COLOR", negra))
        productos.append((f"Polera {modelo} Blanca {talla}", "POLERAS DE COLOR", blanca))
    for modelo, talla, negra in POLERONES:
        productos.append((f"Poleron {modelo} Negra {talla}", "POLERONES", negra))

    init_db()
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            creados = 0
            for nombre, categoria, cantidad in productos:
                cur.execute("SELECT id FROM productos WHERE nombre = %s", (nombre,))
                if cur.fetchone() is not None:
                    print(f"  YA EXISTE, se omite: {nombre}")
                    continue
                cur.execute(
                    """
                    INSERT INTO productos (nombre, categoria, evento, stock_central)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (nombre, categoria, EVENTO, cantidad),
                )
                creados += 1
                print(f"  Creado: {nombre} -> {cantidad}")
        conn.commit()
        print(f"\nOK: {creados} productos nuevos creados (de {len(productos)} en el archivo).")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
