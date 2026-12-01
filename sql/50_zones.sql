-- 50_zones.sql  (design comparison, step 1)
-- Seven named sea areas used by the comparison workload (sql/workload/).
--
-- These are RECTANGULAR ANALYSIS WINDOWS drawn in longitude/latitude, chosen to cover
-- well-known waters around Denmark. They are not legal or hydrographic boundaries
-- (no EEZ or IHO sea-area polygons are used), and the names are labels only.
-- The Oresund and Great Belt windows are the ones already used by OLAP query Q4 and
-- benchmark query B2.
--
-- geom      the rectangle in WGS84 (EPSG:4326), as stored in the fact tables
-- geom_utm  the same shape in ETRS89 / UTM zone 32N (EPSG:25832), the metric system
--           used by the grid-cell design. A lon/lat rectangle is not a rectangle in
--           UTM, so each edge is first split into short pieces (ST_Segmentize) and
--           then transformed; otherwise the curved edges would be cut straight.

DROP TABLE IF EXISTS dw.dim_zone CASCADE;

CREATE TABLE dw.dim_zone (
    zone_key   int PRIMARY KEY,
    zone_name  text NOT NULL UNIQUE,
    geom       geometry(Polygon, 4326)  NOT NULL,
    geom_utm   geometry(Polygon, 25832) NOT NULL
);

INSERT INTO dw.dim_zone (zone_key, zone_name, geom, geom_utm)
SELECT k, name, g, ST_Transform(ST_Segmentize(g, 0.01), 25832)
FROM (VALUES
    (1, 'Oresund',       ST_MakeEnvelope(12.45, 55.55, 12.85, 56.10, 4326)),
    (2, 'Great Belt',    ST_MakeEnvelope(10.80, 55.10, 11.20, 55.60, 4326)),
    (3, 'Kattegat',      ST_MakeEnvelope(10.60, 56.20, 12.40, 57.50, 4326)),
    (4, 'Skagerrak',     ST_MakeEnvelope( 8.00, 57.60, 11.00, 58.90, 4326)),
    (5, 'Fehmarn Belt',  ST_MakeEnvelope(10.90, 54.45, 11.60, 54.70, 4326)),
    (6, 'Bornholm',      ST_MakeEnvelope(14.50, 54.80, 16.50, 55.60, 4326)),
    (7, 'North Sea',     ST_MakeEnvelope( 5.00, 54.00,  8.00, 56.00, 4326))
) AS z(k, name, g);

CREATE INDEX ON dw.dim_zone USING gist (geom);
ANALYZE dw.dim_zone;
