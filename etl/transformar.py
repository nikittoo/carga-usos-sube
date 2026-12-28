"""Transformacion: limpiar, validar y separar filas validas de rechazadas."""
import unicodedata
from dataclasses import dataclass

import numpy as np
import pandas as pd

from etl.extraer import COLUMNAS_REQUERIDAS

# Valores de la fuente que significan "no aplica" (segun la documentacion de SUBE):
# JN = provincia de una linea nacional; SD / SN = municipio de una linea
# nacional / provincial. Los convertimos en NULL.
PROVINCIA_NO_APLICA = {"JN"}
MUNICIPIO_NO_APLICA = {"SD", "SN"}
# Distintas formas de escribir la Ciudad Autonoma de Buenos Aires.
ALIAS_CABA = {"C.A.B.A", "CIUDAD AUTONOMA DE BUENOS AIRES"}

CLAVE = ["fecha", "empresa", "linea", "amba", "tipo_transporte",
         "jurisdiccion", "provincia", "municipio"]


@dataclass
class Resultado:
    validas: pd.DataFrame    # filas limpias, con tipos finales
    rechazos: pd.DataFrame   # nro_fila, motivo, fila_original


def _aplicar(serie: pd.Series, funcion) -> pd.Series:
    """Aplica funcion solo a los valores distintos (miles, no millones)."""
    return serie.map({v: funcion(v) for v in serie.unique()})


def _limpiar(texto: str) -> str:
    return " ".join(texto.split())            # saca bordes y colapsa espacios


def _sin_tildes_mayus(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", _limpiar(texto).upper())
    return "".join(c for c in texto if not unicodedata.combining(c))


def transformar(df: pd.DataFrame) -> Resultado:
    t = pd.DataFrame({"nro_fila": df["nro_fila"]})

    # --- 1. Limpieza de texto -------------------------------------------------
    t["empresa"] = _aplicar(df["NOMBRE_EMPRESA"], _limpiar)
    t["linea"] = _aplicar(df["LINEA"], _limpiar)
    t["tipo_transporte"] = _aplicar(df["TIPO_TRANSPORTE"], _sin_tildes_mayus)
    t["jurisdiccion"] = _aplicar(df["JURISDICCION"], _sin_tildes_mayus)
    t["provincia"] = _aplicar(df["PROVINCIA"], _sin_tildes_mayus)
    t["municipio"] = _aplicar(df["MUNICIPIO"], _sin_tildes_mayus)
    amba = _aplicar(df["AMBA"], _sin_tildes_mayus)
    prelim = _aplicar(df["DATO_PRELIMINAR"], _sin_tildes_mayus)

    # --- 2. Normalizaciones de geografia -------------------------------------
    t.loc[t["provincia"].isin(ALIAS_CABA), "provincia"] = "CABA"
    t.loc[t["jurisdiccion"] == "C.A.B.A", "jurisdiccion"] = "CABA"
    t.loc[t["provincia"].isin(PROVINCIA_NO_APLICA), "provincia"] = ""
    t.loc[t["municipio"].isin(MUNICIPIO_NO_APLICA), "municipio"] = ""

    # --- 3. Validacion fila por fila ------------------------------------------
    fecha_txt = _aplicar(df["DIA_TRANSPORTE"], _limpiar)
    fecha = pd.to_datetime(fecha_txt.where(fecha_txt.str.fullmatch(r"\d{4}-\d{2}-\d{2}"), None),
                           format="%Y-%m-%d", errors="coerce")
    cant_txt = _aplicar(df["CANTIDAD"], _limpiar)
    cant_ok = cant_txt.str.fullmatch(r"-?\d{1,12}")        # entero, puede ser negativo
    cantidad = pd.to_numeric(cant_txt.where(cant_ok, None), errors="coerce")

    motivos = [  # el orden es la prioridad: se informa el primer motivo que falla
        (fecha.isna(),                     "fecha_invalida"),
        (~cant_ok,                         "cantidad_invalida"),
        (t["empresa"] == "",               "empresa_vacia"),
        (t["linea"] == "",                 "linea_vacia"),
        (t["tipo_transporte"] == "",       "tipo_transporte_vacio"),
        (~amba.isin(["SI", "NO"]),         "amba_invalido"),
        (~prelim.isin(["SI", "NO"]),       "dato_preliminar_invalido"),
    ]
    motivo = pd.Series(
        np.select([m for m, _ in motivos], [n for _, n in motivos], default=""),
        index=t.index,
    )

    # --- 4. Tipos finales ------------------------------------------------------
    t["fecha"] = fecha.dt.date
    t["cantidad"] = cantidad
    t["amba"] = amba == "SI"
    t["dato_preliminar"] = prelim == "SI"
    for col in ("jurisdiccion", "provincia", "municipio"):
        t[col] = t[col].astype(object).where(t[col] != "", None)   # "" -> NULL

    # --- 5. Duplicados dentro del archivo (despues de limpiar) -----------------
    ok = motivo == ""
    clave = t.loc[ok, CLAVE].fillna("")
    duplicada = pd.Series(False, index=t.index)
    duplicada.loc[ok] = clave.duplicated(keep="first")
    motivo = motivo.mask(duplicada, "duplicado_en_archivo")

    # --- 6. Separar validas y rechazos -----------------------------------------
    rechazada = motivo != ""
    validas = t.loc[~rechazada].copy()
    validas["cantidad"] = validas["cantidad"].astype("int64")
    originales = df.loc[rechazada, list(COLUMNAS_REQUERIDAS)].agg(",".join, axis=1) \
        if rechazada.any() else pd.Series([], dtype=str)
    rechazos = pd.DataFrame({
        "nro_fila": df.loc[rechazada, "nro_fila"],
        "motivo": motivo[rechazada],
        "fila_original": originales,
    }).reset_index(drop=True)
    return Resultado(validas=validas.reset_index(drop=True), rechazos=rechazos)