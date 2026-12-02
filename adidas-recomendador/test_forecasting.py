"""Comprueba conteo, semanas y separación temporal sin acceder a la BD de la tienda."""
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pymysql
from fastapi.testclient import TestClient

import forecasting
from main import app

HOY = date(2026, 12, 2)
ULTIMA = date(2026, 11, 23)


def historial(semanas=16, pid='P1', unidades=4):
    return [{
        'id_prod': pid, 'codigo': pid, 'nombre': 'ZAPATILLAS ADIZERO EVO SL',
        'talla': '42', 'precio_venta': 120, 'stock': 3,
        'semana': ULTIMA - timedelta(weeks=semanas - 1 - i),
        'unidades_vendidas': unidades,
    } for i in range(semanas)]


class ForecastTest(unittest.TestCase):
    def test_consulta_ventas_sin_sumar_otra_vez_su_movimiento(self):
        conexion = MagicMock()
        cursor = conexion.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []
        with patch('forecasting.pymysql.connect', return_value=conexion):
            forecasting.obtener_historial_semanal({})
        query = cursor.execute.call_args.args[0]
        self.assertIn('FROM ventas v', query)
        self.assertNotIn('movimientos', query)
        self.assertNotIn('UNION', query)
        self.assertIn("v.estado_pedido <> 'Anulado'", query)
        conexion.close.assert_called_once()

    def test_completa_las_semanas_sin_ventas_sin_confundirlas_con_los_retardos(self):
        filas = historial()
        filas.pop(8)
        series = forecasting.preparar_series(filas, HOY)
        self.assertEqual(len(series['P1']), 16)
        self.assertEqual(series['P1'][8]['unidades_vendidas'], 0)
        self.assertEqual(series['P1'][-1]['semana'], ULTIMA)

    def test_excluye_semana_en_curso_y_variantes_sin_pasado_suficiente(self):
        filas = historial() + historial(3, 'NUEVA')
        filas.append({**filas[0], 'semana': date(2026, 11, 30), 'unidades_vendidas': 9999})
        series = forecasting.preparar_series(filas, HOY)
        self.assertEqual(set(series), {'P1'})
        self.assertEqual(series['P1'][-1]['unidades_vendidas'], 4)

    def test_historico_corto_devuelve_mensaje_en_vez_de_entrenar_con_un_conjunto_vacio(self):
        for filas in ([], historial(1), historial(5), historial(8)):
            with self.subTest(semanas=len(filas)), patch('forecasting.obtener_historial_semanal', return_value=filas):
                with self.assertRaisesRegex(forecasting.HistorialInsuficiente, 'nueve'):
                    forecasting.entrenar_y_predecir({}, hoy=HOY)

    def test_usa_random_forest_con_las_ultimas_cuatro_semanas_para_evaluar(self):
        modelos = []
        real = forecasting.RandomForestRegressor
        def crear(*args, **kwargs):
            modelo = real(*args, **kwargs)
            modelo.fit = MagicMock(wraps=modelo.fit)
            modelos.append(modelo)
            return modelo
        with patch('forecasting.obtener_historial_semanal', return_value=historial()), patch('forecasting.RandomForestRegressor', side_effect=crear):
            r = forecasting.entrenar_y_predecir({}, hoy=HOY)
        self.assertEqual(r['metricas_evaluacion']['semanas_prueba'], 4)
        self.assertEqual(r['metricas_evaluacion']['semanas_entrenamiento'], 8)
        self.assertLess(max(modelos[0].fit.call_args.args[0][:, 3]), 12)
        self.assertEqual(len(modelos[1].fit.call_args.args[0]), 12)
        self.assertEqual(r['periodo_objetivo'], 'Semana del 07/12/2026')
        self.assertEqual(r['predicciones'][0]['cantidad_estimada'], 4)
        self.assertEqual(r['predicciones'][0]['deficit_estimado'], 1)

    def test_predice_cuatro_semanas_y_admite_cero_ventas(self):
        for unidades in (0, 4):
            with self.subTest(unidades=unidades), patch('forecasting.obtener_historial_semanal', return_value=historial(unidades=unidades)):
                r = forecasting.entrenar_y_predecir({}, 'MENSUAL', hoy=HOY)
                self.assertEqual(r['predicciones'][0]['cantidad_estimada'], unidades * 4)
                self.assertEqual(r['periodo_objetivo'], '4 semanas desde 07/12/2026')
                self.assertLessEqual(len(r['periodo_objetivo']), 40)

    def test_nueve_semanas_completas_permiten_una_separacion_temporal_minima(self):
        with patch('forecasting.obtener_historial_semanal', return_value=historial(9)):
            r = forecasting.entrenar_y_predecir({}, hoy=HOY)
        self.assertEqual(r['metricas_evaluacion']['semanas_entrenamiento'], 1)
        self.assertEqual(r['metricas_evaluacion']['semanas_prueba'], 4)

    def test_tallas_decimales_y_fraccionarias(self):
        self.assertEqual(forecasting.talla_numerica('42,5'), 42.5)
        self.assertAlmostEqual(forecasting.talla_numerica('42 2/3'), 42 + 2/3)

    def test_422_indica_falta_de_historial_y_503_indica_fallo_de_mysql(self):
        cliente = TestClient(app)
        with patch('main.entrenar_y_predecir', side_effect=forecasting.HistorialInsuficiente('Historial insuficiente')):
            r = cliente.get('/predecir')
        self.assertEqual(r.status_code, 422)
        self.assertIn('Historial', r.json()['detail'])
        with self.assertLogs('main', level='ERROR'), patch('main.entrenar_y_predecir', side_effect=pymysql.OperationalError(2003, 'Fallo de conexión')):
            r = cliente.get('/predecir')
        self.assertEqual(r.status_code, 503)
        with self.assertLogs('main', level='ERROR'), patch('main.obtener_productos', side_effect=pymysql.OperationalError(2003, 'Fallo de conexión')):
            r = cliente.get('/recomendar/P1')
        self.assertEqual(r.status_code, 503)

    def test_horizonte_invalido_se_rechaza_antes_de_consultar_mysql(self):
        with patch('forecasting.obtener_historial_semanal') as leer:
            with self.assertRaises(ValueError):
                forecasting.entrenar_y_predecir({}, 'OTRO', hoy=HOY)
        leer.assert_not_called()


if __name__ == '__main__':
    unittest.main()
