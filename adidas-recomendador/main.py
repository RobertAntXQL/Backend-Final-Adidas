import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import math
import re
import unicodedata
import logging

import numpy as np
import pandas as pd
import pymysql
from fastapi import FastAPI, HTTPException, Query
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from forecasting import HistorialInsuficiente, entrenar_y_predecir

app = FastAPI(title="Adidas ML API", version="1.0")
logger = logging.getLogger(__name__)

DB_CONFIG = {
    "host": os.getenv("ADIDAS_DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("ADIDAS_DB_PORT", "3307")),
    "user": os.getenv("ADIDAS_DB_USER", "adidas_app"),
    "password": os.environ["ADIDAS_DB_PASSWORD"],
    "database": os.getenv("ADIDAS_DB_NAME", "adidas_app25"),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor,
}
if os.getenv("ADIDAS_DB_SSL", "false").lower() == "true":
    DB_CONFIG["ssl"] = {"check_hostname": False}

def obtener_productos() -> pd.DataFrame:
    query = """
        SELECT 
            p.id_prod,
            p.id_categoria,
            p.codigo,
            p.nombre,
            p.color,
            p.precio_venta,
            p.stock,
            p.imagen_url,
            c.nombre AS categoria
        FROM productos p
        INNER JOIN categorias c ON p.id_categoria = c.id_categoria
    """
    conexion = pymysql.connect(**DB_CONFIG)
    try:
        with conexion.cursor() as cursor:
            cursor.execute(query)
            filas = cursor.fetchall()
        return pd.DataFrame(filas)
    finally:
        conexion.close()


# Reglas de negocio para las familias del catálogo actual, revisables por tienda.
# La categoría sigue viniendo de MySQL: nunca se deduce del precio o del color.
# Al incorporar otra familia, se debe revisar y añadir aquí su uso principal.
# Una familia de calzado sin clasificar no recibe alternativas de uso supuesto.
PERFILES_CALZADO = {
    "URBANO": r"\b(?:SAMBA|SUPERSTAR|GAZELLE|CAMPUS|FORUM|SL\s*72|TECHNOCHAOS)\b",
    "RUNNING": r"\b(?:ADIZERO|ULTRA\s*BOOST)\b",
}


def normalizar(texto) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", " ", texto.upper()).strip()


def perfil_calzado(producto: dict) -> str | None:
    texto = normalizar(f"{producto.get('codigo', '')} {producto.get('nombre', '')}")
    coincidencias = [
        perfil for perfil, patron in PERFILES_CALZADO.items()
        if re.search(patron, texto)
    ]
    return coincidencias[0] if len(coincidencias) == 1 else None


def es_calzado(producto: dict) -> bool:
    return bool(re.search(
        r"\b(?:CALZADO|ZAPATILLAS?|SNEAKERS?|SHOES|FOOTWEAR)\b",
        normalizar(producto.get("categoria")),
    ))


def precio_valido(valor) -> float | None:
    try:
        precio = float(valor)
    except (TypeError, ValueError):
        return None
    return precio if math.isfinite(precio) and precio >= 0 else None


def tiene_stock(producto: dict) -> bool:
    try:
        stock = float(producto.get("stock"))
    except (TypeError, ValueError):
        return False
    return math.isfinite(stock) and stock > 0 and stock.is_integer()


def texto_catalogo(producto: dict) -> str:
    texto = normalizar(f"{producto.get('nombre', '')} {producto.get('color') or ''}")
    texto = re.sub(r"\b(?:ADIDAS|ZAPATILLAS?|CALZADO|DE|PARA|EL|LA|LOS|LAS)\b", " ", texto)
    traducciones = {"WHITE": "BLANCO", "BLACK": "NEGRO", "GREY": "GRIS", "GRAY": "GRIS"}
    return " ".join(traducciones.get(p, p) for p in texto.split())


def clave_modelo(producto: dict) -> tuple:
    return tuple(str(producto.get(campo) or "").strip().casefold()
                 for campo in ("id_categoria", "nombre", "color"))


def recomendar_catalogo(df: pd.DataFrame, id_prod: str, top_n: int = 3) -> dict:
    # Convertir NaN a None también en columnas numéricas para producir JSON válido.
    filas = df.astype(object).where(pd.notnull(df), None).to_dict("records")
    base = next((p for p in filas if p.get("id_prod") == id_prod), None)
    if base is None:
        raise HTTPException(status_code=404, detail=f"El producto '{id_prod}' no existe en el catálogo.")

    respuesta = {"producto_base": id_prod, "recomendaciones": []}
    categoria = base.get("id_categoria")
    if not categoria:
        return respuesta

    requiere_uso = es_calzado(base)
    uso = perfil_calzado(base) if requiere_uso else None
    if requiere_uso and uso is None:
        return respuesta

    candidatas = [
        p for p in filas
        if p.get("id_prod") != id_prod
        and clave_modelo(p) != clave_modelo(base)
        and p.get("id_categoria") == categoria
        and tiene_stock(p)
        and precio_valido(p.get("precio_venta")) is not None
        and (not requiere_uso or perfil_calzado(p) == uso)
    ]
    if not candidatas:
        return respuesta

    # El filtrado ocurre ANTES del ranking y del límite; no se rellenan huecos.
    textos = [texto_catalogo(p) for p in [base, *candidatas]]
    if any(textos):
        matriz = TfidfVectorizer(lowercase=False, token_pattern=r"(?u)\b\w+\b").fit_transform(textos)
        similitudes = cosine_similarity(matriz[0:1], matriz[1:]).ravel()
    else:
        similitudes = np.zeros(len(candidatas))

    precio_base = precio_valido(base.get("precio_venta"))
    ordenadas = []
    for candidata, similitud_texto in zip(candidatas, similitudes):
        precio = precio_valido(candidata.get("precio_venta"))
        if precio_base is None:
            afinidad = float(similitud_texto)
        else:
            mayor = max(precio_base, precio)
            cercania_precio = min(precio_base, precio) / mayor if mayor else 1.0
            afinidad = 0.7 * float(similitud_texto) + 0.3 * cercania_precio
        ordenadas.append((max(0.0, min(1.0, afinidad)), candidata))

    ordenadas.sort(key=lambda par: (-par[0], normalizar(par[1].get("nombre")), str(par[1]["id_prod"])))
    modelos = set()
    seleccionadas = []
    for afinidad, candidata in ordenadas:
        clave = clave_modelo(candidata)
        if clave in modelos:
            continue
        modelos.add(clave)
        seleccionadas.append((afinidad, candidata))
        if len(seleccionadas) == top_n:
            break
    respuesta["recomendaciones"] = [
        {
            "id_prod": p["id_prod"],
            "codigo": p.get("codigo"),
            "nombre": p.get("nombre"),
            "color": p.get("color"),
            "precio_venta": precio_valido(p.get("precio_venta")),
            "stock": int(p["stock"]),
            "imagen_url": p.get("imagen_url"),
            "similitud": round(afinidad * 100, 1),
        }
        for afinidad, p in seleccionadas
    ]
    return respuesta


@app.get("/recomendar/{id_prod}")
async def recomendar_similares(id_prod: str, top_n: int = Query(3, ge=1, le=10)):
    try:
        return recomendar_catalogo(obtener_productos(), id_prod, top_n)
    except pymysql.MySQLError:
        logger.exception("No se pudo leer el catálogo de MySQL")
        raise HTTPException(status_code=503, detail="No se pudo consultar el catálogo en MySQL.")


@app.get("/predecir")
async def predecir_demanda(horizonte: str = "SEMANAL"):
    try:
        return entrenar_y_predecir(DB_CONFIG, horizonte=horizonte)
    except HistorialInsuficiente as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except pymysql.MySQLError:
        logger.exception("No se pudo leer el historial de MySQL")
        raise HTTPException(status_code=503, detail="No se pudo consultar el historial en MySQL.")
    except Exception:
        logger.exception("Falló el cálculo de demanda")
        raise HTTPException(status_code=500, detail="No se pudo calcular la demanda.")
