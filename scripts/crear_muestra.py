"""Arma data/sample/usos_sube_muestra.csv a partir del CSV completo de SUBE.

Copia lineas ORIGINALES del archivo (sin modificarlas), asi la muestra conserva
las particularidades reales de los datos: espacios de mas, codigos JN/SD/SN,
tildes, valores negativos o cero. Incluye:
  - todas las filas de Rafaela (el ejemplo local del proyecto)
  - una semana (2025-05-01 al 2025-05-07) de subte, trenes, lanchas, CABA,
    provincias con tilde y empresas con espacio al final
  - la unica fila con CANTIDAD = 0

Uso (desde la raiz del repo):
    python scripts/crear_muestra.py --origen data/raw/dat-ab-usos-2025.csv
"""
import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from etl.extraer import extraer  # noqa: E402

SEMANA = ("2025-05-01", "2025-05-07")
DESTINO = RAIZ / "data" / "sample" / "usos_sube_muestra.csv"


def seleccionar(df):
    dia = df["DIA_TRANSPORTE"]
    semana = dia.between(*SEMANA)  # las fechas ISO se ordenan bien como texto
    reglas = {
        "Rafaela (todo el anio)": df["MUNICIPIO"] == "RAFAELA",
        "subte, trenes y lanchas (1 semana)":
            semana & df["TIPO_TRANSPORTE"].isin(["SUBTE", "TREN", "LANCHAS"]),
        "CABA (1 semana)":
            semana & (df["JURISDICCION"].eq("C.A.B.A") | df["PROVINCIA"].str.contains("CIUDAD")),
        "provincias con tilde (1 semana)":
            semana & df["PROVINCIA"].isin(["NEUQUÉN", "ENTRE RÍOS", "RÍO NEGRO"]),
        "empresas con espacio final (1 semana)":
            semana & df["NOMBRE_EMPRESA"].str.endswith(" "),
        "fila con cantidad 0": (dia == "2025-09-15") & (df["CANTIDAD"] == "0"),
    }
    return reglas


def main():
    ap = argparse.ArgumentParser(description="Crea la muestra del repo desde el CSV completo.")
    ap.add_argument("--origen", type=Path, required=True, help="CSV completo de SUBE")
    ap.add_argument("--destino", type=Path, default=DESTINO)
    args = ap.parse_args()

    df = extraer(args.origen)
    reglas = seleccionar(df)
    elegida = None
    for nombre, mascara in reglas.items():
        print(f"  {nombre}: {int(mascara.sum())} filas")
        elegida = mascara if elegida is None else (elegida | mascara)

    # nro_fila es el numero de linea del archivo: copiamos esas lineas tal cual
    lineas = args.origen.read_bytes().splitlines(keepends=True)
    numeros = df.loc[elegida, "nro_fila"].tolist()  # ya estan en orden de archivo
    args.destino.parent.mkdir(parents=True, exist_ok=True)
    with open(args.destino, "wb") as f:
        f.write(lineas[0])
        for n in numeros:
            f.write(lineas[n - 1])
    kb = args.destino.stat().st_size / 1024
    print(f"Muestra guardada en {args.destino} ({len(numeros)} filas, {kb:.0f} KB)")


if __name__ == "__main__":
    main()