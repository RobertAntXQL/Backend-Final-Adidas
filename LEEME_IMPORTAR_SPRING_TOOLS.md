# Backend Adidas actualizado en Spring Tools

Esta entrega integra las correcciones de predicción y recomendaciones en la estructura original de Spring Boot y en `adidas-recomendador`. Incluye las fuentes completas, la configuración del proyecto y Maven Wrapper.

## Actualizar el proyecto que ya tienes abierto

1. Extrae el ZIP y abre su carpeta `adidas-inventario`.
2. Copia su contenido dentro de la carpeta de tu backend actual y acepta reemplazar los archivos del mismo nombre.
3. En Spring Tools selecciona el proyecto y pulsa F5. Utiliza **Maven → Update Project** si el editor lo solicita.
4. Comprueba las variables `ADIDAS_DB_PASSWORD` y `ADIDAS_JWT_SECRET` de tu configuración de ejecución.
5. Reinicia Spring Boot desde `AdidasInventarioApplication.java`.
6. Sigue `ActivacionRecomendacionService.md` para preparar e iniciar Python dentro de `adidas-recomendador`.

## Importar en otro espacio de trabajo

1. Extrae este ZIP en una carpeta nueva.
2. En Spring Tools selecciona **File → Import → Maven → Existing Maven Projects**.
3. Elige la carpeta `adidas-inventario` que contiene `pom.xml` y pulsa Finish.
4. Espera a que Maven descargue las dependencias. El pom configura Java 17.
5. Abre `src/main/java/com/adidas/inventario/AdidasInventarioApplication.java`.
6. Configura en la ejecución las variables `ADIDAS_DB_PASSWORD` y `ADIDAS_JWT_SECRET` de tu proyecto.
7. Ejecuta con **Run As → Spring Boot App** desde esa clase.

Para reconstruir desde una terminal en la carpeta del backend:

```bash
chmod +x mvnw
./mvnw -U clean compile
```

La clase compilada debe generarse en `target/classes/com/adidas/inventario/AdidasInventarioApplication.class`.

Enciende el MySQL existente con su base `adidas_app25` y el esquema del backend original, incluida `predicciones_demanda` de nueve campos. El servicio Python está en `adidas-recomendador`; crea su entorno virtual e instala `requirements.txt` en tu equipo.

El esquema utilizado es el del backend original. El ingreso por tallas del frontend crea las variantes que faltan y utiliza un movimiento con un detalle por talla. La predicción guarda sus resultados en la tabla existente `predicciones_demanda`.

## Correcciones integradas

- `main.py` excluye otras tallas del modelo base y agrupa las tallas de cada alternativa antes de limitar la lista. Conserva TF-IDF y similitud del coseno con filtros de categoría, uso y disponibilidad.
- `forecasting.py` utiliza Random Forest de 100 árboles. Cuenta las ventas una sola vez y evalúa con las últimas cuatro semanas completas.
- `RecomendacionService.java` informa 503 cuando Python falla y devuelve la lista vacía cuando la consulta válida carece de alternativas.
- `PrediccionDemandaService.java` informa 422 cuando falta historial y guarda juntas las predicciones de una respuesta.

El mínimo operativo del pronóstico es de nueve semanas completas desde la primera venta de una variante. La recomendación para el proyecto es disponer de seis meses o más. El horizonte semanal comienza el próximo lunes y el mensual suma cuatro semanas.

Se aprobaron 37 pruebas de Python y 8 de Java con servicios y datos de prueba. El backend y sus pruebas compilaron para Java 17 con JDK 21. Las pruebas Java se ejecutaron con JUnit Console, porque el ejecutor Surefire de Maven tuvo un fallo de descarga de dependencias en el entorno de validación. La conexión con el MySQL de tu laptop se comprueba al ejecutar los servicios.
