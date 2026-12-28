-- Consultas para comprobar que la carga quedo bien.
-- Se ejecutan con:  python scripts/verificar.py [--db data/usos_sube.db]
-- (tambien sirven en cualquier cliente SQLite, por ejemplo DB Browser for SQLite)

-- 1. Filas por tabla
SELECT 'dim_linea' AS tabla, COUNT(*) AS filas FROM dim_linea
UNION ALL SELECT 'fact_usos_diarios', COUNT(*) FROM fact_usos_diarios
UNION ALL SELECT 'etl_ejecuciones', COUNT(*) FROM etl_ejecuciones
UNION ALL SELECT 'etl_rechazos', COUNT(*) FROM etl_rechazos;

-- 2. Hechos cuya linea no existe en la dimension (esperado: 0)
SELECT COUNT(*) AS hechos_huerfanos
FROM fact_usos_diarios f
LEFT JOIN dim_linea l USING (linea_id)
WHERE l.linea_id IS NULL;

-- 3. Lineas repetidas en la dimension (esperado: ninguna fila)
SELECT empresa, linea, amba, tipo_transporte,
       COALESCE(jurisdiccion, '') AS jurisdiccion,
       COALESCE(provincia, '') AS provincia,
       COALESCE(municipio, '') AS municipio,
       COUNT(*) AS veces
FROM dim_linea
GROUP BY 1, 2, 3, 4, 5, 6, 7
HAVING COUNT(*) > 1;

-- 4. Rango de fechas cargado
SELECT MIN(fecha) AS desde, MAX(fecha) AS hasta, COUNT(DISTINCT fecha) AS dias
FROM fact_usos_diarios;

-- 5. La vista mensual suma lo mismo que los hechos (esperado: diferencia = 0)
SELECT (SELECT SUM(cantidad) FROM fact_usos_diarios) AS total_hechos,
       (SELECT SUM(usos) FROM v_usos_mensuales)      AS total_vista,
       (SELECT SUM(cantidad) FROM fact_usos_diarios)
         - (SELECT SUM(usos) FROM v_usos_mensuales)  AS diferencia;

-- 6. Codigos de la fuente que ya no deben aparecer (esperado: todo 0)
SELECT COALESCE(SUM(provincia = 'JN'), 0)                       AS provincia_JN,
       COALESCE(SUM(municipio IN ('SD', 'SN')), 0)              AS municipio_SD_SN,
       COALESCE(SUM(provincia IN ('C.A.B.A', 'CIUDAD AUTONOMA DE BUENOS AIRES')), 0) AS caba_sin_unificar,
       COALESCE(SUM(empresa <> TRIM(empresa)), 0)               AS empresa_con_espacios
FROM dim_linea;

-- 7. Ultimas corridas del ETL
SELECT ejecucion_id, estado, filas_leidas, filas_validas, filas_rechazadas,
       filas_insertadas, filas_actualizadas
FROM etl_ejecuciones
ORDER BY ejecucion_id DESC
LIMIT 5;

-- 8. Filas rechazadas por motivo (todas las corridas)
SELECT motivo, COUNT(*) AS filas
FROM etl_rechazos
GROUP BY motivo
ORDER BY filas DESC;

-- 9. Usos por tipo de transporte
SELECT tipo_transporte, SUM(usos) AS usos
FROM v_usos_mensuales
GROUP BY tipo_transporte
ORDER BY usos DESC;

-- 10. Ejemplo local: usos mensuales de Rafaela
SELECT mes, SUM(usos) AS usos, MAX(dias_con_datos) AS dias_con_datos
FROM v_usos_mensuales
WHERE municipio = 'RAFAELA'
GROUP BY mes
ORDER BY mes;