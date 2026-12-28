"""Punto de entrada del ETL: SUBE (CSV) -> limpieza -> SQLite.

Codigos de salida: 0 ok | 1 error inesperado | 2 argumentos invalidos (argparse)
                   3 archivo de entrada invalido | 4 error de base de datos
"""
import argparse
import logging
import sys
import time
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from etl.cargar import ErrorCarga, cargar, crear_motor, detalle_error, inicializar
from etl.extraer import ErrorExtraccion, extraer
from etl.transformar import transformar

RAIZ = Path(__file__).resolve().parent
log = logging.getLogger("etl")


def parsear(argv):
    p = argparse.ArgumentParser(
        description="ETL de usos diarios de SUBE hacia una base SQLite.")
    p.add_argument("--entrada", type=Path,
                   default=RAIZ / "data" / "sample" / "usos_sube_muestra.csv",
                   help="CSV de entrada (por defecto, la muestra incluida en el repo)")
    p.add_argument("--db", type=Path, default=RAIZ / "data" / "usos_sube.db",
                   help="archivo SQLite de destino (se crea si no existe)")
    p.add_argument("--log", type=Path, default=RAIZ / "logs" / "etl.log",
                   help="archivo de log")
    p.add_argument("--dry-run", action="store_true",
                   help="extrae, limpia y valida, pero no escribe en la base")
    return p.parse_args(argv)


def configurar_logging(ruta_log: Path) -> None:
    formato = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    consola = logging.StreamHandler()
    consola.setFormatter(formato)
    log.addHandler(consola)
    try:
        ruta_log.parent.mkdir(parents=True, exist_ok=True)
        archivo = logging.FileHandler(ruta_log, encoding="utf-8")
        archivo.setFormatter(formato)
        log.addHandler(archivo)
    except OSError as e:
        log.warning("No se pudo escribir el log en %s (%s). Sigo solo con la consola.", ruta_log, e)


def main(argv=None) -> int:
    args = parsear(argv)
    configurar_logging(args.log)
    inicio = time.perf_counter()
    try:
        log.info("Inicio. Entrada: %s | Base: %s%s", args.entrada, args.db,
                 " | DRY-RUN" if args.dry_run else "")
        df = extraer(args.entrada)
        log.info("Extraccion: %d filas leidas", len(df))

        resultado = transformar(df)
        log.info("Transformacion: %d validas, %d rechazadas",
                 len(resultado.validas), len(resultado.rechazos))
        for motivo, n in resultado.rechazos["motivo"].value_counts().items():
            log.warning("  rechazadas por %s: %d", motivo, n)

        if args.dry_run:
            log.info("Dry-run: no se escribio nada en la base.")
        else:
            try:
                motor = crear_motor(args.db)
                inicializar(motor)
            except (SQLAlchemyError, OSError) as e:
                raise ErrorCarga(f"No se pudo abrir o crear la base {args.db}: {detalle_error(e)}") from e
            r = cargar(motor, resultado, args.entrada, len(df))
            log.info("Carga OK (ejecucion %d): %d lineas nuevas | %d filas insertadas | "
                     "%d actualizadas | %d sin cambios",
                     r["ejecucion_id"], r["lineas_nuevas"], r["insertadas"],
                     r["actualizadas"], r["sin_cambios"])
        log.info("Fin OK en %.1f s", time.perf_counter() - inicio)
        return 0
    except ErrorExtraccion as e:
        log.error("Entrada invalida: %s", e)
        return 3
    except ErrorCarga as e:
        log.error("%s", e)
        return 4
    except Exception:
        log.exception("Error inesperado")
        return 1


if __name__ == "__main__":
    sys.exit(main())