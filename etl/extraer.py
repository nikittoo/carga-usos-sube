"""Extraccion: leer el CSV de SUBE y validar que tenga la estructura esperada."""
import warnings
from pathlib import Path

import pandas as pd

COLUMNAS_REQUERIDAS = (
    "DIA_TRANSPORTE", "NOMBRE_EMPRESA", "LINEA", "AMBA", "TIPO_TRANSPORTE",
    "JURISDICCION", "PROVINCIA", "MUNICIPIO", "CANTIDAD", "DATO_PRELIMINAR",
)


class ErrorExtraccion(Exception):
    """El archivo de entrada no se puede usar (falta, esta vacio o tiene otra estructura)."""


def extraer(ruta) -> pd.DataFrame:
    """Devuelve un DataFrame con todo como texto y una columna nro_fila.

    nro_fila es el numero de linea del archivo original (el encabezado es la 1),
    para poder informar exactamente que fila se rechazo.
    """
    ruta = Path(ruta)
    if not ruta.is_file():
        raise ErrorExtraccion(f"No existe el archivo de entrada: {ruta}")
    if ruta.stat().st_size == 0:
        raise ErrorExtraccion(f"El archivo esta vacio: {ruta}")

    try:
        # dtype=str: no dejamos que pandas adivine tipos; validamos nosotros.
        # keep_default_na=False: un texto como "NA" no se convierte en NaN.
        # utf-8-sig: tolera el BOM que agrega Excel al guardar CSV.
        # index_col=False: si las filas traen campos de mas, pandas NO debe usar
        #   las primeras columnas como indice (corre todos los valores en silencio).
        #   En su lugar avisa con un ParserWarning, que aca convertimos en error.
        with warnings.catch_warnings():
            warnings.simplefilter("error", pd.errors.ParserWarning)
            df = pd.read_csv(
                ruta, dtype=str, keep_default_na=False,
                encoding="utf-8-sig", index_col=False,
            )
    except pd.errors.ParserWarning as e:
        raise ErrorExtraccion(f"Hay filas con mas campos que el encabezado: {e}") from e
    except pd.errors.EmptyDataError as e:
        raise ErrorExtraccion(f"El archivo no tiene encabezado: {ruta}") from e
    except UnicodeDecodeError as e:
        raise ErrorExtraccion(f"El archivo no esta en UTF-8: {e}") from e
    except pd.errors.ParserError as e:
        raise ErrorExtraccion(f"El CSV esta mal formado: {e}") from e

    df.columns = [c.strip().upper() for c in df.columns]
    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df.columns]
    if faltantes:
        raise ErrorExtraccion(
            f"Faltan columnas en el CSV: {', '.join(faltantes)}. "
            f"Columnas encontradas: {', '.join(df.columns)}"
        )
    if df.empty:
        raise ErrorExtraccion(f"El archivo tiene encabezado pero ninguna fila de datos: {ruta}")

    df = df[list(COLUMNAS_REQUERIDAS)].fillna("")  # filas cortas: campo faltante = vacio
    df.insert(0, "nro_fila", range(2, len(df) + 2))
    return df