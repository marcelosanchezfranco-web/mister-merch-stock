# Control de Stock y Ventas — Mister Merch

Sistema web para manejar un stock central de productos y asignarlo a "shows" (eventos), con uno o más puestos de venta por show. Al cerrar un show se ingresa el stock sobrante y el sistema calcula automáticamente lo vendido y el monto recaudado.

## Cómo funciona

1. Se cargan productos en el **stock central**.
2. Se crea un **show** (evento) y se le agregan uno o más **puestos** de venta.
3. Por cada puesto, se **asocian productos** al show: se define el precio de venta y la cantidad que se saca del stock central (esto descuenta el stock central).
4. Si falta stock durante el show, se puede registrar una **reposición** (también descuenta del stock central).
5. Al **cerrar el show**, se ingresa el stock final (sobrante) de cada producto por puesto. El sistema calcula:
   - Vendido = (Stock inicial + reposiciones) − Stock final
   - Monto vendido = Vendido × Precio de venta
   - El sobrante vuelve automáticamente al stock central.
6. Los **reportes** muestran el detalle de cada show (por puesto y consolidado) y el historial completo de la gira.

## Cómo correr en local (Windows)

1. Tener PostgreSQL corriendo localmente y crear una base de datos vacía (ej. `mister_merch_stock`).
2. Copiar `.env.example` a `.env` y completar `DATABASE_URL` con los datos de esa base.
3. Ejecutar `iniciar.bat` (crea el entorno virtual, instala dependencias y levanta el servidor en `http://localhost:8010`).

## Importar datos históricos

Para cargar el historial de la gira "31 Minutos" (Monticello, Concepción, Temuco, Puerto Montt) desde el Excel:

```
.venv\Scripts\activate
python scripts\importar_historico.py "ruta\al\Conteo_31Minutos_Gira_v2.xlsx"
```

## Despliegue

Pensado para desplegarse igual que el proyecto `minimarket` (ej. Railway con PostgreSQL): usa `Procfile` y variables de entorno, sin cambios de código entre local y producción.
