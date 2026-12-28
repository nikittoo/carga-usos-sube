-- Generado por etl/generar_esquema.py. No editar a mano.

CREATE TABLE IF NOT EXISTS dim_linea (
	linea_id INTEGER NOT NULL, 
	empresa VARCHAR(120) NOT NULL, 
	linea VARCHAR(80) NOT NULL, 
	amba BOOLEAN NOT NULL, 
	tipo_transporte VARCHAR(20) NOT NULL, 
	jurisdiccion VARCHAR(20), 
	provincia VARCHAR(60), 
	municipio VARCHAR(80), 
	PRIMARY KEY (linea_id)
);

CREATE INDEX IF NOT EXISTS ix_dim_linea_municipio ON dim_linea (municipio);

CREATE UNIQUE INDEX IF NOT EXISTS uq_dim_linea ON dim_linea (empresa, linea, amba, tipo_transporte, coalesce(jurisdiccion, ''), coalesce(provincia, ''), coalesce(municipio, ''));

CREATE TABLE IF NOT EXISTS etl_ejecuciones (
	ejecucion_id INTEGER NOT NULL, 
	inicio DATETIME NOT NULL, 
	fin DATETIME, 
	archivo VARCHAR(260) NOT NULL, 
	filas_leidas INTEGER NOT NULL, 
	filas_validas INTEGER NOT NULL, 
	filas_rechazadas INTEGER NOT NULL, 
	filas_insertadas INTEGER NOT NULL, 
	filas_actualizadas INTEGER NOT NULL, 
	estado VARCHAR(10) NOT NULL, 
	mensaje_error TEXT, 
	PRIMARY KEY (ejecucion_id), 
	CONSTRAINT ck_estado CHECK (estado IN ('EN_CURSO', 'OK', 'ERROR'))
);

CREATE TABLE IF NOT EXISTS etl_rechazos (
	rechazo_id INTEGER NOT NULL, 
	ejecucion_id INTEGER NOT NULL, 
	nro_fila INTEGER NOT NULL, 
	motivo VARCHAR(80) NOT NULL, 
	fila_original TEXT NOT NULL, 
	PRIMARY KEY (rechazo_id), 
	FOREIGN KEY(ejecucion_id) REFERENCES etl_ejecuciones (ejecucion_id)
);

CREATE TABLE IF NOT EXISTS fact_usos_diarios (
	fecha DATE NOT NULL, 
	linea_id INTEGER NOT NULL, 
	cantidad INTEGER NOT NULL, 
	dato_preliminar BOOLEAN NOT NULL, 
	ejecucion_id INTEGER NOT NULL, 
	PRIMARY KEY (fecha, linea_id), 
	FOREIGN KEY(linea_id) REFERENCES dim_linea (linea_id), 
	FOREIGN KEY(ejecucion_id) REFERENCES etl_ejecuciones (ejecucion_id)
);

CREATE INDEX IF NOT EXISTS ix_fact_linea ON fact_usos_diarios (linea_id);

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
GROUP BY 1, 2, 3, 4, 5;
