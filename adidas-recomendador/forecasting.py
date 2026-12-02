from collections import defaultdict
from datetime import date, datetime, timedelta
from fractions import Fraction
from zoneinfo import ZoneInfo

import numpy as np
import pymysql
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error


class HistorialInsuficiente(ValueError):
    pass


def obtener_historial_semanal(db_config: dict) -> list[dict]:
    """Lee ventas de calzado una sola vez; las salidas de almacén son su auditoría."""
    query = """
        SELECT p.id_prod, p.codigo, p.nombre, p.talla, p.precio_venta, p.stock,
               DATE_SUB(DATE(v.fecha), INTERVAL WEEKDAY(v.fecha) DAY) AS semana,
               SUM(vd.cantidad) AS unidades_vendidas
        FROM ventas v
        INNER JOIN ventas_detalle vd ON v.id_venta = vd.id_venta
        INNER JOIN productos p ON p.id_prod = vd.id_prod
        WHERE v.estado_pedido <> 'Anulado' AND p.id_categoria = 'C001'
        GROUP BY p.id_prod, p.codigo, p.nombre, p.talla, p.precio_venta, p.stock,
                 DATE_SUB(DATE(v.fecha), INTERVAL WEEKDAY(v.fecha) DAY)
        ORDER BY semana ASC, p.id_prod ASC
    """
    conexion = pymysql.connect(**db_config)
    try:
        with conexion.cursor() as cursor:
            cursor.execute(query)
            return list(cursor.fetchall())
    finally:
        conexion.close()


def preparar_series(filas: list[dict], hoy: date) -> dict[str, list[dict]]:
    """Completa las semanas sin ventas de cada variante hasta la última semana cerrada."""
    semana_actual = hoy - timedelta(days=hoy.weekday())
    ultima_completa = semana_actual - timedelta(weeks=1)
    por_producto = defaultdict(dict)
    for fila in filas:
        semana = fila['semana']
        if isinstance(semana, datetime):
            semana = semana.date()
        if semana <= ultima_completa:
            por_producto[fila['id_prod']][semana] = fila
    series = {}
    for pid, semanas in por_producto.items():
        primera = min(semanas)
        # Cuatro retardos, al menos una semana para entrenar y cuatro para evaluar.
        if (ultima_completa - primera).days // 7 + 1 < 9:
            continue
        datos = semanas[max(semanas)]
        serie = []
        semana = primera
        while semana <= ultima_completa:
            serie.append({**datos, 'semana': semana,
                          'unidades_vendidas': semanas.get(semana, {}).get('unidades_vendidas', 0)})
            semana += timedelta(weeks=1)
        series[pid] = serie
    return series


def talla_numerica(talla) -> float:
    partes = str(talla or '0').replace(',', '.').split()
    return sum(float(Fraction(parte)) for parte in partes)


def variables(fila: dict, indice_producto: int, inicio: date, ventas_previas: list[float]) -> list[float]:
    return [
        float(indice_producto), talla_numerica(fila['talla']),
        float(fila['precio_venta'] or 0), float((fila['semana'] - inicio).days // 7),
        float(fila['semana'].month), ventas_previas[-1], ventas_previas[-2],
        ventas_previas[-4], float(np.mean(ventas_previas[-4:])),
    ]


def entrenar_y_predecir(db_config: dict, horizonte: str = 'SEMANAL', hoy: date | None = None) -> dict:
    horizonte = horizonte.strip().upper()
    if horizonte not in {'SEMANAL', 'MENSUAL'}:
        raise ValueError('El horizonte debe ser SEMANAL o MENSUAL.')
    hoy = hoy or datetime.now(ZoneInfo('America/Lima')).date()
    filas = obtener_historial_semanal(db_config)
    series = preparar_series(filas, hoy)
    if not series:
        raise HistorialInsuficiente(
            'Historial insuficiente. Se necesita al menos una variante de calzado con nueve '
            'semanas completas desde su primera venta para entrenar y evaluar con las últimas '
            'cuatro semanas. Se recomienda contar con seis meses o más de ventas registradas.'
        )

    productos = sorted(series)
    inicio = min(serie[0]['semana'] for serie in series.values())
    X_list, y_list, fechas = [], [], []
    for indice, pid in enumerate(productos):
        ventas = [float(f['unidades_vendidas']) for f in series[pid]]
        for i in range(4, len(ventas)):
            fila = series[pid][i]
            X_list.append(variables(fila, indice, inicio, ventas[:i]))
            y_list.append(ventas[i])
            fechas.append(fila['semana'])

    X = np.array(X_list, dtype=np.float64)
    y = np.array(y_list, dtype=np.float64)
    ultima_completa = max(fechas)
    corte = ultima_completa - timedelta(weeks=4)
    train = np.array([f <= corte for f in fechas])
    test = ~train
    if not train.any() or not test.any():
        raise HistorialInsuficiente('Faltan semanas completas para separar entrenamiento y evaluación.')

    modelo_evaluacion = RandomForestRegressor(n_estimators=100, max_depth=8, random_state=42, n_jobs=1)
    modelo_evaluacion.fit(X[train], y[train])
    pred_test = modelo_evaluacion.predict(X[test])
    mae = round(float(mean_absolute_error(y[test], pred_test)), 2)
    rmse = round(float(np.sqrt(mean_squared_error(y[test], pred_test))), 2)
    modelo = RandomForestRegressor(n_estimators=100, max_depth=8, random_state=42, n_jobs=1)
    modelo.fit(X, y)

    pasos = 4 if horizonte == 'MENSUAL' else 1
    proxima_semana = hoy - timedelta(days=hoy.weekday()) + timedelta(weeks=1)
    periodo = ('4 semanas desde ' if pasos == 4 else 'Semana del ') + proxima_semana.strftime('%d/%m/%Y')
    resultados = []
    for indice, pid in enumerate(productos):
        ultima = series[pid][-1]
        ventas = [float(f['unidades_vendidas']) for f in series[pid][-4:]]
        estimada = 0
        # La primera iteración estima la semana actual, todavía incompleta.
        # Las siguientes corresponden al horizonte que comienza el próximo lunes.
        for paso in range(1, pasos + 2):
            futura = {**ultima, 'semana': ultima_completa + timedelta(weeks=paso)}
            entrada = np.array([variables(futura, indice, inicio, ventas)], dtype=np.float64)
            unidades = max(0, int(round(float(modelo.predict(entrada)[0]))))
            ventas.append(float(unidades))
            if paso > 1:
                estimada += unidades
        stock = int(ultima['stock'])
        resultados.append({
            'id_prod': pid, 'codigo': ultima['codigo'], 'nombre': ultima['nombre'],
            'talla': ultima['talla'], 'stock_actual': stock,
            'cantidad_estimada': estimada, 'deficit_estimado': max(0, estimada - stock),
        })
    resultados.sort(key=lambda p: (-p['cantidad_estimada'], p['id_prod']))
    return {
        'algoritmo': 'RandomForestRegressor (100 árboles)', 'horizonte': horizonte,
        'periodo_objetivo': periodo,
        'metricas_evaluacion': {
            'semanas_entrenamiento': len({f for f in fechas if f <= corte}),
            'semanas_prueba': len({f for f in fechas if f > corte}),
            'mae_pares': mae, 'rmse_pares': rmse,
        },
        'predicciones': resultados,
    }
