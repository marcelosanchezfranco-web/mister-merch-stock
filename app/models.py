from typing import Optional

from pydantic import BaseModel


class ProductoIn(BaseModel):
    nombre: str
    categoria: Optional[str] = None
    evento: Optional[str] = "31 Minutos"
    stock_central: float = 0


class ShowIn(BaseModel):
    nombre: str
    fecha: str
    puestos: list[str] = ["Puesto único"]


class PuestoIn(BaseModel):
    nombre: str


class AsociarProductoIn(BaseModel):
    producto_id: int
    precio_venta: float = 0
    # cantidad inicial a sacar del stock central, por puesto: {puesto_id: cantidad}
    stock_inicial_por_puesto: dict[int, float]
    # solo si el show ya esta cerrado: stock final ya conocido, por puesto (mismas claves que arriba)
    stock_final_por_puesto: Optional[dict[int, float]] = None


class ReposicionIn(BaseModel):
    show_producto_puesto_id: int
    cantidad: float


class PrecioIn(BaseModel):
    precio_venta: float


class MontoEfectivoIn(BaseModel):
    monto_efectivo: float


class StockFinalIn(BaseModel):
    stock_final: Optional[float] = None


class CierreItemIn(BaseModel):
    show_producto_puesto_id: int
    stock_final: float


class CierreShowIn(BaseModel):
    items: list[CierreItemIn]
    monto_efectivo: float = 0
