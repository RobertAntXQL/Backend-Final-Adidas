"""Pruebas con catálogo de ejemplo; no acceden a MySQL ni crean ventas."""

import copy
import unittest
from decimal import Decimal
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from main import app, perfil_calzado, recomendar_catalogo


def producto(pid, nombre, categoria="C001", stock=10, precio=90, color="Negro/Blanco"):
    return {
        "id_prod": pid, "codigo": pid, "nombre": nombre,
        "id_categoria": categoria,
        "categoria": {"C001": "Calzado", "C002": "Medias", "C003": "Mochilas"}.get(categoria, "Otra"),
        "stock": stock, "precio_venta": precio, "color": color, "imagen_url": None,
    }


CATALOGO = [
    producto("P001", "ZAPATILLAS SAMBA OG", precio=90),
    producto("P002", "ZAPATILLAS ADIZERO EVO SL", precio=120, color="Blanco/Negro"),
    producto("P003", "ZAPATILLAS SL72 OG", precio=85, color="Guinda/Oro"),
    producto("P004", "ZAPATILLAS TECHNOCHAOS 2000", precio=110, color="Gris/Plata"),
    producto("P005", "ZAPATILLAS SUPERSTAR", precio=80, color="Blanco/Negro"),
    producto("P006", "ZAPATILLAS GAZELLE", precio=85, color="Azul/Blanco"),
    producto("P007", "ZAPATILLAS FORUM LOW", precio=100, color="Blanco/Azul"),
    producto("P008", "ZAPATILLAS CAMPUS 00S", precio=95, color="Verde/Blanco"),
    producto("P009", "ZAPATILLAS ULTRABOOST 5", precio=160, color="White"),
    producto("P010", "MEDIAS CREW", "C002", precio=25),
    producto("P011", "MEDIAS CREW", "C002", precio=25),
    producto("P013", "MOCHILA CLASSIC", "C003", precio=Decimal("89.90"), color="Negro"),
    producto("MOCHILA-PRUEBA", "Mochila deportiva Adidas", "C003", precio=Decimal("109.90"), color="Negro"),
]


class RecomendacionesTest(unittest.TestCase):
    def setUp(self):
        self.catalogo = copy.deepcopy(CATALOGO)

    def recomendar(self, pid, top_n=3):
        return recomendar_catalogo(pd.DataFrame(self.catalogo), pid, top_n)["recomendaciones"]

    def test_mochila_solo_recomienda_la_otra_mochila(self):
        self.assertEqual([p["id_prod"] for p in self.recomendar("MOCHILA-PRUEBA")], ["P013"])

    def test_superstar_prioriza_samba_y_no_running(self):
        recomendaciones = self.recomendar("P005")
        self.assertEqual(recomendaciones[0]["id_prod"], "P001")
        self.assertTrue(all(perfil_calzado(p) == "URBANO" for p in recomendaciones))
        self.assertFalse({"P002", "P009"} & {p["id_prod"] for p in recomendaciones})

    def test_adizero_solo_recomienda_ultraboost_del_catalogo_actual(self):
        self.assertEqual([p["id_prod"] for p in self.recomendar("P002")], ["P009"])

    def test_no_recomienda_el_producto_elegido(self):
        self.assertNotIn("P005", {p["id_prod"] for p in self.recomendar("P005", 10)})

    def test_agotados_se_filtran_antes_de_limitar(self):
        self.catalogo[0]["stock"] = 0
        recomendaciones = self.recomendar("P005", 2)
        self.assertEqual(len(recomendaciones), 2)
        self.assertNotIn("P001", {p["id_prod"] for p in recomendaciones})

    def test_producto_base_agotado_puede_tener_alternativas(self):
        self.catalogo[4]["stock"] = 0
        self.assertGreater(len(self.recomendar("P005")), 0)

    def test_no_completa_tres_opciones_si_solo_hay_una_valida(self):
        self.assertEqual(len(self.recomendar("MOCHILA-PRUEBA")), 1)

    def test_sin_otras_mochilas_disponibles_devuelve_lista_vacia(self):
        self.catalogo[11]["stock"] = 0
        self.assertEqual(self.recomendar("MOCHILA-PRUEBA"), [])

    def test_modelo_desconocido_no_recibe_uso_supuesto(self):
        self.catalogo.append(producto("NUEVO", "Zapatillas modelo nuevo"))
        self.assertEqual(self.recomendar("NUEVO"), [])
        self.assertNotIn("NUEVO", {p["id_prod"] for p in self.recomendar("P005", 10)})

    def test_conflicto_de_familias_no_se_adivina(self):
        self.assertIsNone(perfil_calzado(producto("X", "Superstar Adizero")))

    def test_sin_precio_de_venta_no_se_recomienda(self):
        self.catalogo[11]["precio_venta"] = None
        self.assertEqual(self.recomendar("MOCHILA-PRUEBA"), [])

    def test_precio_cero_es_un_valor_valido_del_catalogo(self):
        self.catalogo[11]["precio_venta"] = 0
        self.assertEqual(self.recomendar("MOCHILA-PRUEBA")[0]["precio_venta"], 0)

    def test_base_sin_precio_usa_caracteristicas(self):
        self.catalogo[-1]["precio_venta"] = None
        self.assertEqual(len(self.recomendar("MOCHILA-PRUEBA")), 1)

    def test_precio_cercano_se_prefiere_con_caracteristicas_iguales(self):
        self.catalogo = [
            producto("BASE", "MOCHILA CLASSIC", "C003", precio=100),
            producto("CERCA", "MOCHILA CLASSIC DAILY", "C003", precio=90),
            producto("LEJOS", "MOCHILA CLASSIC DAILY", "C003", precio=900),
        ]
        self.assertEqual(self.recomendar("BASE")[0]["id_prod"], "CERCA")

    def test_normaliza_mayusculas_y_alias_sl72(self):
        self.assertEqual(perfil_calzado(producto("X", "zapatillas sL 72 og")), "URBANO")

    def test_afinidades_estan_entre_cero_y_cien(self):
        self.assertTrue(all(0 <= p["similitud"] <= 100 for p in self.recomendar("P005", 10)))

    def test_otras_tallas_del_adizero_no_desplazan_al_ultraboost(self):
        for talla in (40, 41, 43, 44):
            variante = copy.deepcopy(self.catalogo[1])
            variante.update(id_prod=f"ADI-{talla}", codigo=f"ADIZERO-{talla}", talla=str(talla))
            self.catalogo.append(variante)
        self.assertEqual([p['id_prod'] for p in self.recomendar('P002')], ['P009'])

    def test_limite_se_aplica_despues_de_agrupar_las_tallas_de_cada_alternativa(self):
        for talla in (40, 41, 43, 44):
            variante = copy.deepcopy(self.catalogo[0])
            variante.update(id_prod=f"SAM-{talla}", talla=str(talla))
            self.catalogo.append(variante)
        recomendaciones = self.recomendar('P005', 3)
        self.assertEqual(len(recomendaciones), 3)
        self.assertEqual(len({(p['nombre'], p['color']) for p in recomendaciones}), 3)

    def test_no_inventa_foto_para_la_mochila(self):
        self.assertIsNone(self.recomendar("MOCHILA-PRUEBA")[0]["imagen_url"])

    def test_indice_dataframe_no_tiene_que_ser_consecutivo(self):
        df = pd.DataFrame(self.catalogo, index=range(100, 100 + len(self.catalogo)))
        self.assertEqual(len(recomendar_catalogo(df, "MOCHILA-PRUEBA")["recomendaciones"]), 1)


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_contrato_sigue_siendo_compatible_con_spring(self):
        with patch("main.obtener_productos", return_value=pd.DataFrame(CATALOGO)):
            respuesta = self.client.get("/recomendar/MOCHILA-PRUEBA")
        self.assertEqual(respuesta.status_code, 200)
        body = respuesta.json()
        self.assertEqual(set(body), {"producto_base", "recomendaciones"})
        self.assertEqual(set(body["recomendaciones"][0]), {
            "id_prod", "codigo", "nombre", "color", "precio_venta", "stock", "imagen_url", "similitud"
        })

    def test_producto_inexistente_devuelve_404(self):
        with patch("main.obtener_productos", return_value=pd.DataFrame(CATALOGO)):
            self.assertEqual(self.client.get("/recomendar/NO-EXISTE").status_code, 404)

    def test_catalogo_vacio_devuelve_404(self):
        with patch("main.obtener_productos", return_value=pd.DataFrame()):
            self.assertEqual(self.client.get("/recomendar/P001").status_code, 404)

    def test_limite_fuera_de_rango_devuelve_422(self):
        with patch("main.obtener_productos") as lectura:
            for limite in (0, -1, 11):
                self.assertEqual(self.client.get(f"/recomendar/P005?top_n={limite}").status_code, 422)
            lectura.assert_not_called()

    def test_limite_valido_se_respeta(self):
        with patch("main.obtener_productos", return_value=pd.DataFrame(CATALOGO)):
            body = self.client.get("/recomendar/P005?top_n=1").json()
        self.assertEqual(len(body["recomendaciones"]), 1)

    def test_nan_se_serializa_como_null(self):
        catalogo = copy.deepcopy(CATALOGO)
        catalogo[11]["imagen_url"] = float("nan")
        with patch("main.obtener_productos", return_value=pd.DataFrame(catalogo)):
            body = self.client.get("/recomendar/MOCHILA-PRUEBA").json()
        self.assertIsNone(body["recomendaciones"][0]["imagen_url"])

    def test_ruta_de_prediccion_sigue_delegando_al_random_forest_original(self):
        resultado = {"algoritmo": "RandomForestRegressor", "predicciones": []}
        with patch("main.entrenar_y_predecir", return_value=resultado) as predecir:
            respuesta = self.client.get("/predecir?horizonte=MENSUAL")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), resultado)
        self.assertEqual(predecir.call_args.kwargs["horizonte"], "MENSUAL")


if __name__ == "__main__":
    unittest.main()
