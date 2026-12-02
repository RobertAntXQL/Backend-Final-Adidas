# Iniciar predicción y recomendaciones de Adidas

Spring Boot utiliza este servicio Python para las dos consultas de ML. Abre una terminal de Ubuntu dentro de `adidas-inventario/adidas-recomendador`, la carpeta que contiene `main.py`, `forecasting.py` y `requirements.txt`.

## Preparar el entorno en una extracción nueva

Esta entrega se verificó con Python 3.12 y las versiones fijadas en `requirements.txt`. Para preparar esa versión en Ubuntu puedes utilizar uv. Si ya tienes uv instalado, comienza con `uv python install 3.12`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

Estos comandos se ejecutan por separado, en ese orden. Cuando el entorno esté activo, la terminal mostrará `(.venv)`.

La instalación de uv y de una versión específica de Python sigue los procedimientos de su documentación. [Instalar uv](https://docs.astral.sh/uv/getting-started/installation/) · [Instalar Python](https://docs.astral.sh/uv/guides/install-python/).

## Iniciar el servicio

Comprueba que el MySQL existente esté iniciado con `docker start mi-mysql-adidas`. La variable `ADIDAS_DB_PASSWORD` de esta terminal debe contener la contraseña del usuario `adidas_app` de `adidas_app25`.

Para introducirla sin mostrarla en pantalla, ejecuta las siguientes líneas.

```bash
read -rsp 'Contraseña de adidas_app en MySQL ' ADIDAS_DB_PASSWORD
export ADIDAS_DB_PASSWORD
source .venv/bin/activate
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

El servicio debe mostrar `Uvicorn running on http://127.0.0.1:8000`. Conserva abierta esta terminal mientras utilizas el frontend. Spring Boot se ejecuta en su propia consola.

## Comprobarlo en el navegador de Ubuntu

- `http://localhost:8000/docs` abre la documentación de Adidas ML API.
- `http://localhost:8000/predecir?horizonte=MENSUAL` consulta el pronóstico de cuatro semanas.
- En `/docs`, `GET /recomendar/{id_prod}` recibe un identificador real del catálogo y devuelve las alternativas.

Si la terminal indica `python no encontrada`, comprueba que la activación de `.venv` haya terminado correctamente. Si indica que falta `.venv/bin/activate`, prepara el entorno en esa carpeta con los comandos de la primera sección.

Una respuesta 422 al predecir indica historial insuficiente. El mínimo operativo son nueve semanas completas desde la primera venta de una variante, y se recomienda disponer de seis meses o más. Una respuesta 503 indica que debe revisarse la disponibilidad del servicio y la conexión con MySQL.
