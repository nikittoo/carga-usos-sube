# carga-usos-sube

ETL en Python que lee los **usos diarios de SUBE** (datos abiertos), los limpia y los carga en una base **SQLite** con un esquema en estrella. Se puede ejecutar las veces que se quiera: **no duplica datos** y, si falla a mitad de camino, **no deja nada a medias**.

Proyecto de práctica del curso Data Scientist 2 (Coderhouse).

## Fuente de datos

- Dataset: [SUBE - Cantidad de transacciones (usos) por fecha](https://datos.gob.ar/dataset/transporte-sube---cantidad-transacciones-usos-por-fecha), de datos.gob.ar. Hay un CSV por año. La licencia está en la página del dataset.
- **Cada fila es el total de usos de una línea en un día.** Los datos ya vienen agregados: no son viajes individuales.
- Columnas: `DIA_TRANSPORTE`, `NOMBRE_EMPRESA`, `LINEA`, `AMBA`, `TIPO_TRANSPORTE`, `JURISDICCION`, `PROVINCIA`, `MUNICIPIO`, `CANTIDAD`, `DATO_PRELIMINAR`.
- El CSV completo de 2025 (65 MB, 541.557 filas) **no se incluye en el repo**. Se incluye una muestra de 2.849 filas en `data/sample/` para poder probar todo sin descargar nada.

## Qué hace

```
CSV  ->  extraer  ->  transformar  ->  cargar  ->  SQLite
         (valida     (limpia, valida   (upsert en     (esquema en
         estructura)  fila por fila)    transaccion)   estrella)
```

1. **Extraer** (`etl/extraer.py`): lee el CSV y comprueba que tenga las columnas esperadas. Si el archivo no sirve, se detiene antes de tocar la base.
2. **Transformar** (`etl/transformar.py`): limpia los textos, convierte los tipos y separa las filas válidas de las rechazadas, con el motivo de cada rechazo.
3. **Cargar** (`etl/cargar.py`): inserta o actualiza en la base dentro de una transacción y deja registro de cada corrida.

## Requisitos

- **Python 3.10 o superior**
- Las librerías de `requirements.txt`: `sqlalchemy>=2.0` y `pandas>=2.2`
- SQLite no hay que instalarlo: viene con Python.
- Opcional: el CSV completo de SUBE (ver el paso 7).

## Pasos para ejecutar

**1. Clonar el repo**

```bash
git clone https://github.com/nikittoo/carga-usos-sube.git
cd carga-usos-sube
```

**2. Crear y activar un entorno virtual**

```powershell
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

**3. Instalar las dependencias**

```bash
pip install -r requirements.txt
```

**4. Ejecutar el ETL** (sin argumentos usa la muestra incluida y crea `data/usos_sube.db`)

```bash
python run_etl.py
```

Salida esperada:

```
[INFO] Extraccion: 2849 filas leidas
[INFO] Transformacion: 2849 validas, 0 rechazadas
[INFO] Carga OK (ejecucion 1): 190 lineas nuevas | 2849 filas insertadas | 0 actualizadas | 0 sin cambios
```

**5. Ejecutarlo otra vez** para comprobar que no duplica nada

```bash
python run_etl.py
```

```
[INFO] Carga OK (ejecucion 2): 0 lineas nuevas | 0 filas insertadas | 0 actualizadas | 2849 sin cambios
```

**6. Verificar la carga**

```bash
python scripts/verificar.py
```

Ejecuta las 10 consultas de `sql/verificacion.sql` (conteos, integridad, totales, rechazos, usos de Rafaela) y muestra cada resultado como tabla. Abre la base en solo lectura.

**7. Usar los datos completos** (opcional)

Descargá `dat-ab-usos-2025.csv` desde la página del dataset, guardalo en `data/raw/` (esa carpeta está ignorada por git) y ejecutá:

```bash
python run_etl.py --entrada data/raw/dat-ab-usos-2025.csv --db data/completo.db
```

Resultado esperado: 541.557 filas válidas, 0 rechazadas y 1.949 líneas. Tarda unos 10 segundos.

**8. Ver cómo maneja los errores** (opcional)

`data/sample/usos_sube_muestra_con_errores.csv` tiene 7 filas **inventadas a propósito**: 2 válidas y 5 con un error cada una.

```bash
python run_etl.py --entrada data/sample/usos_sube_muestra_con_errores.csv --db data/prueba.db
```

```
[INFO] Transformacion: 2 validas, 5 rechazadas
[WARNING]   rechazadas por fecha_invalida: 1
[WARNING]   rechazadas por cantidad_invalida: 1
[WARNING]   rechazadas por empresa_vacia: 1
[WARNING]   rechazadas por amba_invalido: 1
[WARNING]   rechazadas por duplicado_en_archivo: 1
```

Usá una base aparte (`--db`) para no mezclar estas filas de prueba con los datos reales. Los rechazos quedan guardados, con su número de fila y el contenido original, en la tabla `etl_rechazos`.

## Opciones del script

| Opción | Qué hace | Por defecto |
|---|---|---|
| `--entrada` | CSV de entrada | `data/sample/usos_sube_muestra.csv` |
| `--db` | Archivo SQLite de destino (se crea si no existe) | `data/usos_sube.db` |
| `--log` | Archivo de log (también se muestra por consola) | `logs/etl.log` |
| `--dry-run` | Extrae, limpia y valida, pero **no escribe** en la base | desactivado |

Códigos de salida, pensados para que otro programa pueda saber qué pasó:

| Código | Significado |
|---|---|
| 0 | Todo bien |
| 1 | Error inesperado (el detalle queda en el log) |
| 2 | Argumentos inválidos |
| 3 | Archivo de entrada inválido (no existe, vacío, columnas que faltan, mal formado) |
| 4 | Error de base de datos (la carga se revirtió completa) |

## Modelo de datos

Esquema en estrella: una tabla de hechos con lo que pasó, y una dimensión con la descripción de cada línea. El DDL completo está en [`sql/esquema.sql`](sql/esquema.sql), generado a partir de los modelos de SQLAlchemy con `python -m etl.generar_esquema`.

```
dim_linea (1.949 filas en 2025)         fact_usos_diarios (541.557 filas en 2025)
  linea_id (PK)           <----------    fecha + linea_id (PK compuesta)
  empresa, linea, amba,                  cantidad
  tipo_transporte, jurisdiccion,         dato_preliminar
  provincia, municipio                   ejecucion_id  ---> etl_ejecuciones
```

| Tabla / vista | Para qué sirve |
|---|---|
| `dim_linea` | Una fila por combinación distinta de empresa, línea y geografía |
| `fact_usos_diarios` | Usos por línea y día. La clave `(fecha, linea_id)` impide repetidos. |
| `v_usos_mensuales` | Vista que suma los usos por mes, tipo de transporte y geografía |
| `etl_ejecuciones` | Bitácora: una fila por corrida (cuándo, cuántas filas, estado, error) |
| `etl_rechazos` | Filas descartadas, con el motivo y el contenido original |

## Reglas de limpieza

| Regla | Ejemplo |
|---|---|
| Se quitan los espacios sobrantes en empresa y línea | `"TRANSPORTES LA PERLITA S.A. "` pasa a `"TRANSPORTES LA PERLITA S.A."` |
| Provincia, municipio y jurisdicción pasan a mayúsculas sin tildes | `NEUQUÉN` pasa a `NEUQUEN` |
| CABA se unifica como `CABA` | `C.A.B.A` y `CIUDAD AUTÓNOMA DE BUENOS AIRES` pasan a `CABA` |
| `JN`, `SD` y `SN` pasan a `NULL` ("no aplica") | Según la documentación del dataset: `JN` es la provincia de una línea nacional; `SD` y `SN` son el municipio de una línea nacional o provincial |
| Los campos vacíos del subte pasan a `NULL` | El subte no tiene jurisdicción, provincia ni municipio |
| `CANTIDAD` puede ser negativa | La fuente la entrega "neteada de eventuales reversas". El único negativo de 2025 es `-1` (SOFSE Mitre, 2025-05-03). |

Una fila se **rechaza** (y se registra en `etl_rechazos`) por el primer motivo que falle: `fecha_invalida` (debe ser `AAAA-MM-DD` y existir), `cantidad_invalida` (debe ser un entero), `empresa_vacia`, `linea_vacia`, `tipo_transporte_vacio`, `amba_invalido` o `dato_preliminar_invalido` (deben ser `SI` o `NO`). También se rechazan los duplicados dentro del archivo (`duplicado_en_archivo`), que se detectan después de limpiar.

## Cómo evita duplicados y cargas a medias

- **Upsert por `(fecha, linea_id)`**: si la fila ya existe se actualiza (solo si el dato cambió); si no, se inserta. Una re-corrida con el mismo archivo no modifica nada.
- **Si un dato cambia en la fuente** (por ejemplo, de preliminar a definitivo), la fila se actualiza y queda marcada con la ejecución que la modificó.
- **Todo o nada**: la dimensión, los hechos y los rechazos se escriben en una sola transacción. Si algo falla, se revierte todo, y el intento queda registrado en `etl_ejecuciones` con estado `ERROR`.
- **Claves foráneas activadas** en cada conexión (SQLite las ignora por defecto).

## Estructura del repo

```
carga-usos-sube/
├── run_etl.py                  punto de entrada (argparse, logging, codigos de salida)
├── requirements.txt
├── etl/
│   ├── extraer.py              lectura y validacion de estructura
│   ├── transformar.py          limpieza, validacion y rechazos
│   ├── cargar.py               carga idempotente con upsert
│   ├── modelos.py              tablas (SQLAlchemy)
│   └── generar_esquema.py      genera sql/esquema.sql desde los modelos
├── sql/
│   ├── esquema.sql             DDL de la base destino
│   └── verificacion.sql        consultas de control
├── scripts/
│   ├── verificar.py            ejecuta verificacion.sql
│   └── crear_muestra.py        arma la muestra desde el CSV completo
└── data/
    ├── raw/                    CSV completo (ignorado por git)
    └── sample/                 muestra y archivo con errores de ejemplo
```

La base (`data/*.db`) y los logs (`logs/`) se generan al ejecutar y no se versionan.

## Ejemplo: usos mensuales de Rafaela, 2025

Con la consulta 10 de `sql/verificacion.sql` (la muestra incluye todas las filas de Rafaela, así que da lo mismo que con los datos completos):

| Mes | Usos | | Mes | Usos |
|---|---:|---|---|---:|
| 2025-01 | 34.832 | | 2025-07 | 50.066 |
| 2025-02 | 37.472 | | 2025-08 | 61.395 |
| 2025-03 | 52.891 | | 2025-09 | 61.799 |
| 2025-04 | 59.974 | | 2025-10 | 59.590 |
| 2025-05 | 63.267 | | 2025-11 | 43.597 |
| 2025-06 | 58.964 | | 2025-12 | 38.560 |

Total: 622.407 usos en las 7 líneas de la Municipalidad de Rafaela.

## Decisiones y limitaciones

- **La fuente es un agregado diario, no una base transaccional.** El proyecto simula el flujo de persistencia de una fuente a una base analítica con datos abiertos reales.
- **SQLite no es una base analítica** (no es columnar). Alcanza de sobra para ~540 mil filas por año; con muchos años de datos convendría DuckDB o PostgreSQL.
- **El upsert no borra.** Si la fuente quita una fila que ya se había cargado, queda en la base.
- **`etl_ejecuciones` y `etl_rechazos` crecen en cada corrida a propósito**: son la auditoría. Lo idempotente es el dato, no el log.
- **Si cambia el esquema, hay que borrar el `.db` y volver a cargar** (`create_all` no migra tablas existentes). La base se reconstruye en segundos.
- **Si la base no se puede abrir**, el error aparece después de leer y limpiar el CSV (unos segundos), no antes.
- **`DATO_PRELIMINAR` es siempre `NO` en 2025.** La actualización de preliminar a definitivo está probada simulando cambios, no con datos reales de 2026.
- **Observaciones sobre los datos que no sé explicar**: en 2025 aparecen 20 provincias más CABA (no hay datos de Misiones, La Rioja ni Salta); las líneas de Rafaela tienen filas en 294 de los 365 días; y las líneas de CABA también traen `SD` como municipio, algo que la documentación del dataset no menciona (también se convierte en `NULL`).

## Posibles mejoras

- Tests automáticos con `pytest` sobre la muestra.
- Carga incremental con el archivo de 2026 y datos preliminares reales.
- Ejecución programada (cron o GitHub Actions) usando los códigos de salida.