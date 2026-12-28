"""Ejecuta sql/verificacion.sql contra la base y muestra cada resultado como tabla.

Uso (desde la raiz del repo):  python scripts/verificar.py [--db data/usos_sube.db]
"""
import argparse
import re
import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def mostrar(titulo, columnas, filas):
    print(f"\n== {titulo}")
    if not filas:
        print("   (sin filas)")
        return
    celdas = [[str(c) for c in columnas]] + [["NULL" if v is None else str(v) for v in f] for f in filas]
    anchos = [max(len(fila[i]) for fila in celdas) for i in range(len(columnas))]
    for n, fila in enumerate(celdas):
        print("   " + "  ".join(v.rjust(a) if v.replace(".", "").replace("-", "").isdigit() else v.ljust(a)
                                for v, a in zip(fila, anchos)))
        if n == 0:
            print("   " + "  ".join("-" * a for a in anchos))


def main():
    ap = argparse.ArgumentParser(description="Ejecuta las consultas de verificacion.")
    ap.add_argument("--db", type=Path, default=RAIZ / "data" / "usos_sube.db")
    ap.add_argument("--sql", type=Path, default=RAIZ / "sql" / "verificacion.sql")
    args = ap.parse_args()
    if not args.db.is_file():
        print(f"No existe la base {args.db}. Corre primero: python run_etl.py", file=sys.stderr)
        return 3
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)  # solo lectura
    for bloque in args.sql.read_text(encoding="utf-8").split(";"):
        sentencia = "\n".join(l for l in bloque.splitlines() if not l.lstrip().startswith("--")).strip()
        if not sentencia:
            continue
        titulo = next((l.lstrip("- ").strip() for l in bloque.splitlines()
                       if re.match(r"--\s*\d+\.", l.lstrip())), "consulta")
        cur = con.execute(sentencia)
        mostrar(titulo, [d[0] for d in cur.description], cur.fetchall())
    return 0


if __name__ == "__main__":
    sys.exit(main())