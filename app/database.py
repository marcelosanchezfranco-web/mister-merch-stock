import os

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS productos (
    id SERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    categoria TEXT,
    stock_central NUMERIC(12, 2) NOT NULL DEFAULT 0,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

ALTER TABLE productos ADD COLUMN IF NOT EXISTS evento TEXT;
UPDATE productos SET evento = '31 Minutos' WHERE evento IS NULL;

CREATE TABLE IF NOT EXISTS shows (
    id SERIAL PRIMARY KEY,
    nombre TEXT NOT NULL,
    fecha DATE NOT NULL DEFAULT CURRENT_DATE,
    estado TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto', 'cerrado')),
    fecha_cierre TIMESTAMPTZ
);

ALTER TABLE shows ADD COLUMN IF NOT EXISTS monto_efectivo NUMERIC(12, 2);

CREATE TABLE IF NOT EXISTS puestos (
    id SERIAL PRIMARY KEY,
    show_id INTEGER NOT NULL REFERENCES shows(id),
    nombre TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS show_productos (
    id SERIAL PRIMARY KEY,
    show_id INTEGER NOT NULL REFERENCES shows(id),
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    precio_venta NUMERIC(12, 2) NOT NULL DEFAULT 0,
    UNIQUE (show_id, producto_id)
);

CREATE TABLE IF NOT EXISTS show_producto_puestos (
    id SERIAL PRIMARY KEY,
    show_producto_id INTEGER NOT NULL REFERENCES show_productos(id),
    puesto_id INTEGER NOT NULL REFERENCES puestos(id),
    stock_inicial NUMERIC(12, 2) NOT NULL DEFAULT 0,
    stock_final NUMERIC(12, 2),
    UNIQUE (show_producto_id, puesto_id)
);

CREATE TABLE IF NOT EXISTS reposiciones (
    id SERIAL PRIMARY KEY,
    show_producto_puesto_id INTEGER NOT NULL REFERENCES show_producto_puestos(id),
    cantidad NUMERIC(12, 2) NOT NULL,
    fecha TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(SCHEMA)
        conn.commit()
    finally:
        conn.close()
