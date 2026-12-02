# Corrección de productos similares

La función ofrece alternativas del catálogo al trabajador de tienda. Usa datos de MySQL y mantiene las mismas rutas y campos JSON que consume Spring Boot.

## Comportamiento

1. Exige la misma `id_categoria` que el producto elegido.
2. Excluye el producto elegido y las otras tallas del mismo modelo y color, alternativas agotadas y productos sin precio de venta válido.
3. En calzado exige el mismo uso principal. Las reglas iniciales de las familias están en `PERFILES_CALZADO`, dentro de `adidas-recomendador/main.py`.
4. Ordena las alternativas válidas por afinidad: 70 % de similitud del coseno sobre TF-IDF del nombre y color, y 30 % de cercanía de precios (`menor / mayor`). Cuando falta el precio del producto base, usa únicamente el componente de texto.
5. Agrupa las tallas de cada alternativa y después elige hasta tres modelos. Puede devolver una o ninguna. El porcentaje es un puntaje de afinidad de catálogo.

| Uso inicial | Familias del catálogo actual |
| --- | --- |
| Urbano / cotidiano | Samba, Superstar, Gazelle, Campus, Forum, SL72, Technochaos |
| Running | Adizero, Ultraboost |

Estas asignaciones son reglas comerciales iniciales, revisables por la tienda. No son etiquetas aprendidas de las ventas. Las categorías se leen de MySQL. Un calzado cuyo uso no pueda identificarse con estas reglas devuelve una lista vacía y se excluye como alternativa para otros modelos. Al agregar una familia, revisa su uso principal y actualiza el diccionario; una ampliación posterior puede registrar ese atributo en el catálogo.

Referencias utilizadas para revisar la agrupación inicial:

- [Adizero EVO SL: Running, catálogo oficial](https://www.adidas.pe/zapatillas-adizero-evo-sl/KJ1363.html).
- [Catálogo Casual / Originals: Samba, Gazelle, SL72 y Forum](https://www.adidas.pe/casual-originals-home_of_classics).
- [Technochaos 2000: Sportswear, catálogo oficial](https://www.adidas.pe/zapatillas-technochaos-2000/JR7228.html). Su agrupación como uso cotidiano es una regla de esta aplicación.

La disponibilidad de una alternativa no garantiza que sea de la talla solicitada: el trabajador debe comprobarla en el catálogo antes de registrar la venta.

## Aplicación

Las correcciones ya están integradas en este backend completo. Inicia Python desde `adidas-recomendador` con el entorno preparado según `ActivacionRecomendacionService.md`.

```bash
source .venv/bin/activate
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Conserva la variable `ADIDAS_DB_PASSWORD` configurada en esa terminal.

Se utilizan las columnas existentes. Spring consulta Python mediante las rutas habituales y comunica 503 cuando falla el servicio. El frontend puede distinguir ese fallo de una consulta válida sin alternativas.

El frontend `adidas-inventario-fe-actualizado.zip` ofrece acceso a similares desde las tarjetas, la ficha de tallas y la compra. Al abrir una alternativa, consulta sus tallas disponibles y permite agregarla a la misma venta.

## Comprobación

Con el catálogo de ejemplo de las pruebas:

- `/recomendar/MOCHILA-PRUEBA`: devuelve únicamente la otra mochila (`P013`).
- `/recomendar/P005`: Superstar prioriza Samba (`P001`) y excluye Adizero/Ultraboost.
- `/recomendar/P002`: Adizero devuelve Ultraboost (`P009`) como única alternativa disponible de running.

Estas comprobaciones usan datos de ejemplo; no certifican los datos ni las fotografías de la laptop del usuario.

Se aprobaron 37 pruebas de Python con Python 3.12 y las versiones de `requirements.txt`, incluyendo el pronóstico. Los accesos a MySQL se sustituyen por datos de ejemplo durante las pruebas. Para ejecutarlas con uv se utiliza el siguiente comando.

```bash
uv pip install -r requirements-test.txt
python -m unittest -v test_recomendaciones.py test_forecasting.py
```

El entrenamiento de demanda utiliza Random Forest de 100 árboles. `forecasting.py` consulta las ventas vigentes, completa con cero las semanas cerradas sin transacciones y reserva las últimas cuatro semanas completas para evaluar. Las variantes con menos de nueve semanas completas desde su primera venta se omiten hasta contar con suficiente historial. Se recomienda disponer de seis meses o más de ventas. El cálculo puede estimar cero unidades.
