"""Genera sql/esquema.sql a partir de los modelos (una sola fuente de verdad)."""
from pathlib import Path

from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from etl.modelos import Base, VISTA_USOS_MENSUALES

DESTINO = Path(__file__).resolve().parent.parent / "sql" / "esquema.sql"


def generar() -> str:
    d = sqlite.dialect()
    partes = ["-- Generado por etl/generar_esquema.py. No editar a mano.\n"]
    for tabla in Base.metadata.sorted_tables:
        partes.append(str(CreateTable(tabla, if_not_exists=True).compile(dialect=d)).strip() + ";\n")
        for indice in sorted(tabla.indexes, key=lambda i: i.name):
            partes.append(str(CreateIndex(indice, if_not_exists=True).compile(dialect=d)).strip() + ";\n")
    partes.append(VISTA_USOS_MENSUALES + "\n")
    return "\n".join(partes)


if __name__ == "__main__":
    DESTINO.write_text(generar(), encoding="utf-8")
    print(f"Esquema escrito en {DESTINO}")