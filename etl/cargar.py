"""Carga: persiste las filas limpias en SQLite de forma idempotente."""
from datetime import datetime
from pathlib import Path

from sqlalchemy import URL, create_engine, event, func, insert, or_, select, text, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import pandas as pd

from etl.modelos import Base, DimLinea, EtlEjecucion, EtlRechazo, FactUsoDiario
from etl.transformar import Resultado

ATRIBUTOS = ["empresa", "linea", "amba", "tipo_transporte",
             "jurisdiccion", "provincia", "municipio"]
NULABLES = ("jurisdiccion", "provincia", "municipio")
LOTE = 50_000  # filas por INSERT

def detalle_error(e: Exception) -> str:
    """Motivo corto de un error de SQLAlchemy (sin el SQL ni los parametros)."""
    return str(getattr(e, "orig", None) or e)

class ErrorCarga(Exception):
    """Fallo al escribir en la base. La carga se revirtio completa."""


def crear_motor(ruta_db):
    """Motor SQLite con claves foraneas activadas (SQLite las ignora por defecto)."""
    ruta = Path(ruta_db)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    motor = create_engine(URL.create("sqlite", database=str(ruta)))

    @event.listens_for(motor, "connect")
    def _activar_fk(conexion, _registro):
        conexion.execute("PRAGMA foreign_keys=ON")

    return motor


def inicializar(motor):
    """Crea tablas, indices y vista si no existen (se puede llamar siempre)."""
    Base.metadata.create_all(motor)


def _lotes(registros):
    for i in range(0, len(registros), LOTE):
        yield registros[i:i + LOTE]


def _tupla(fila: dict) -> tuple:
    """Clave natural de una linea. NULL se compara como '' (igual que el indice unico)."""
    return tuple("" if fila[c] is None else fila[c] for c in ATRIBUTOS)


def _mapa_lineas(sesion) -> dict:
    return {_tupla(vars(d)): d.linea_id for d in sesion.execute(select(DimLinea)).scalars()}


def cargar(motor, resultado: Resultado, archivo, filas_leidas: int) -> dict:
    """Carga validas y rechazos. Todo o nada: ante un error no queda nada a medias."""
    validas, rechazos = resultado.validas, resultado.rechazos

    # Transaccion 1: abrir la ejecucion. Se confirma aparte para que, si la carga
    # falla y se revierte, igual quede registrado que hubo un intento y por que.
    try:
        with Session(motor) as s, s.begin():
            ejec = EtlEjecucion(
                inicio=datetime.now(), archivo=str(archivo), filas_leidas=filas_leidas,
                filas_validas=len(validas), filas_rechazadas=len(rechazos),
            )
            s.add(ejec)
            s.flush()
            ejec_id = ejec.ejecucion_id
    except SQLAlchemyError as e:
        raise ErrorCarga(
            "No se pudo registrar la ejecucion en la base (si cambiaste el esquema, "
            f"borra el archivo .db y volve a correr): {detalle_error(e)}"
        ) from e

    try:
        # Transaccion 2: toda la carga. Si algo falla, rollback de todo.
        with Session(motor) as s, s.begin():
            # --- dimension: insertar solo las lineas que todavia no existen ---
            mapa = _mapa_lineas(s)
            lineas = validas[ATRIBUTOS].drop_duplicates().to_dict("records")
            nuevas = [f for f in lineas if _tupla(f) not in mapa]
            for lote in _lotes(nuevas):
                s.execute(insert(DimLinea), lote)
            if nuevas:
                mapa = _mapa_lineas(s)

            # --- hechos: upsert por (fecha, linea_id) ---
            claves = pd.Series(list(zip(*(
                validas[c].fillna("") if c in NULABLES else validas[c] for c in ATRIBUTOS
            ))), index=validas.index)
            hechos = pd.DataFrame({
                "fecha": validas["fecha"],
                "linea_id": claves.map(mapa),
                "cantidad": validas["cantidad"],
                "dato_preliminar": validas["dato_preliminar"],
                "ejecucion_id": ejec_id,
            }).to_dict("records")

            antes = s.scalar(select(func.count()).select_from(FactUsoDiario))
            # total_changes() cuenta las filas que SQLite realmente inserto o actualizo
            # (las que saltea el WHERE del upsert no cuentan). rowcount no sirve aca.
            cambios_antes = s.scalar(text("SELECT total_changes()"))
            for lote in _lotes(hechos):
                ins = sqlite_insert(FactUsoDiario)
                upsert = ins.on_conflict_do_update(
                    index_elements=["fecha", "linea_id"],
                    set_={"cantidad": ins.excluded.cantidad,
                          "dato_preliminar": ins.excluded.dato_preliminar,
                          "ejecucion_id": ins.excluded.ejecucion_id},
                    # Solo reescribe si el dato cambio: una re-corrida identica no toca nada.
                    where=or_(FactUsoDiario.cantidad != ins.excluded.cantidad,
                              FactUsoDiario.dato_preliminar != ins.excluded.dato_preliminar),
                )
                s.execute(upsert, lote)
            modificadas = s.scalar(text("SELECT total_changes()")) - cambios_antes
            despues = s.scalar(select(func.count()).select_from(FactUsoDiario))
            insertadas = despues - antes
            actualizadas = modificadas - insertadas

            # --- rechazos de esta corrida ---
            filas_rech = [
                {"ejecucion_id": ejec_id, "nro_fila": int(r.nro_fila),
                 "motivo": r.motivo, "fila_original": r.fila_original}
                for r in rechazos.itertuples(index=False)
            ]
            for lote in _lotes(filas_rech):
                s.execute(insert(EtlRechazo), lote)

            s.execute(update(EtlEjecucion).where(EtlEjecucion.ejecucion_id == ejec_id).values(
                fin=datetime.now(), estado="OK",
                filas_insertadas=insertadas, filas_actualizadas=actualizadas))
    except SQLAlchemyError as e:
        with Session(motor) as s, s.begin():
            s.execute(update(EtlEjecucion).where(EtlEjecucion.ejecucion_id == ejec_id).values(
                fin=datetime.now(), estado="ERROR", mensaje_error=str(e)[:2000]))
        raise ErrorCarga(f"Fallo la carga (se revirtio todo): {detalle_error(e)}") from e

    return {"ejecucion_id": ejec_id, "lineas_nuevas": len(nuevas), "insertadas": insertadas,
            "actualizadas": actualizadas, "sin_cambios": len(hechos) - modificadas,
            "rechazadas": len(rechazos)}