"""Modelos de la base destino (esquema en estrella) con SQLAlchemy 2.0."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    DDL, CheckConstraint, ForeignKey, Index, String, Text, event, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DimLinea(Base):
    """Dimension: una fila por combinacion distinta de empresa/linea/geografia."""
    __tablename__ = "dim_linea"

    linea_id: Mapped[int] = mapped_column(primary_key=True)
    empresa: Mapped[str] = mapped_column(String(120))
    linea: Mapped[str] = mapped_column(String(80))
    amba: Mapped[bool]
    tipo_transporte: Mapped[str] = mapped_column(String(20))
    jurisdiccion: Mapped[Optional[str]] = mapped_column(String(20))  # NULL en subte
    provincia: Mapped[Optional[str]] = mapped_column(String(60))     # NULL = no aplica
    municipio: Mapped[Optional[str]] = mapped_column(String(80))     # NULL = no aplica

    __table_args__ = (
        # En SQLite dos NULL cuentan como distintos en un UNIQUE normal.
        # COALESCE los convierte en '' para que la unicidad funcione igual.
        Index(
            "uq_dim_linea",
            "empresa", "linea", "amba", "tipo_transporte",
            func.coalesce(jurisdiccion, ""),
            func.coalesce(provincia, ""),
            func.coalesce(municipio, ""),
            unique=True,
        ),
        Index("ix_dim_linea_municipio", "municipio"),
    )


class EtlEjecucion(Base):
    """Bitacora: una fila por corrida del ETL."""
    __tablename__ = "etl_ejecuciones"

    ejecucion_id: Mapped[int] = mapped_column(primary_key=True)
    inicio: Mapped[datetime]
    fin: Mapped[Optional[datetime]]
    archivo: Mapped[str] = mapped_column(String(260))
    filas_leidas: Mapped[int] = mapped_column(default=0)
    filas_validas: Mapped[int] = mapped_column(default=0)
    filas_rechazadas: Mapped[int] = mapped_column(default=0)
    filas_insertadas: Mapped[int] = mapped_column(default=0)
    filas_actualizadas: Mapped[int] = mapped_column(default=0)
    estado: Mapped[str] = mapped_column(String(10), default="EN_CURSO")
    mensaje_error: Mapped[Optional[str]] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("estado IN ('EN_CURSO', 'OK', 'ERROR')", name="ck_estado"),
    )


class FactUsoDiario(Base):
    """Hechos: usos de una linea en un dia. PK compuesta (fecha, linea)."""
    __tablename__ = "fact_usos_diarios"

    fecha: Mapped[date] = mapped_column(primary_key=True)
    linea_id: Mapped[int] = mapped_column(ForeignKey("dim_linea.linea_id"), primary_key=True)
    cantidad: Mapped[int]  # puede ser negativa: viene neteada de reversas
    dato_preliminar: Mapped[bool]
    ejecucion_id: Mapped[int] = mapped_column(ForeignKey("etl_ejecuciones.ejecucion_id"))

    __table_args__ = (Index("ix_fact_linea", "linea_id"),)


class EtlRechazo(Base):
    """Filas descartadas, con el motivo, para poder auditarlas."""
    __tablename__ = "etl_rechazos"

    rechazo_id: Mapped[int] = mapped_column(primary_key=True)
    ejecucion_id: Mapped[int] = mapped_column(ForeignKey("etl_ejecuciones.ejecucion_id"))
    nro_fila: Mapped[int]
    motivo: Mapped[str] = mapped_column(String(80))
    fila_original: Mapped[str] = mapped_column(Text)


VISTA_USOS_MENSUALES = """\
CREATE VIEW IF NOT EXISTS v_usos_mensuales AS
SELECT strftime('%Y-%m', f.fecha)  AS mes,
       l.tipo_transporte,
       l.jurisdiccion,
       l.provincia,
       l.municipio,
       SUM(f.cantidad)             AS usos,
       COUNT(DISTINCT f.fecha)     AS dias_con_datos
FROM fact_usos_diarios f
JOIN dim_linea l USING (linea_id)
GROUP BY 1, 2, 3, 4, 5;"""

# La vista no es una tabla: SQLAlchemy no la crea sola. Este evento la crea
# justo despues de crear las tablas. DDL() usa % como marcador de formato,
# asi que los % del strftime se escapan como %%.
event.listen(
    Base.metadata, "after_create", DDL(VISTA_USOS_MENSUALES.replace("%", "%%"))
)