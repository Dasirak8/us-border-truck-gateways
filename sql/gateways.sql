-- Analysis grain: border x calendar year x reporting code or grouped gateway.
CREATE VIEW annual_geography AS
WITH g AS (
  SELECT 'port_code' AS geography, border, code, name, month, trucks FROM crossings
  UNION ALL
  SELECT 'gateway', border,
         CASE WHEN border = 'Mexico' AND code IN ('2401','2402') THEN 'el-paso' ELSE code END,
         CASE WHEN border = 'Mexico' AND code IN ('2401','2402') THEN 'El Paso / Ysleta' ELSE name END,
         month, trucks
  FROM crossings
)
SELECT geography, border, substr(month, 1, 4) AS year, code,
       max(name) AS name, sum(trucks) AS trucks
FROM g
GROUP BY geography, border, year, code;

CREATE VIEW ranked AS
SELECT *, row_number() OVER (PARTITION BY geography, border, year ORDER BY trucks DESC, code) AS rank,
       sum(trucks) OVER (PARTITION BY geography, border, year) AS border_total
FROM annual_geography
WHERE trucks > 0;

CREATE VIEW concentration AS
SELECT geography, border, year, max(border_total) AS total, count(*) AS active_count,
       max(CASE WHEN rank = 1 THEN name END) AS lead_gateway,
       100.0 * sum(CASE WHEN rank = 1 THEN trucks ELSE 0 END) / max(border_total) AS lead_share_pct,
       100.0 * sum(CASE WHEN rank <= 3 THEN trucks ELSE 0 END) / max(border_total) AS top3_share_pct,
       sum((100.0 * trucks / border_total) * (100.0 * trucks / border_total)) AS hhi
FROM ranked
GROUP BY geography, border, year;

CREATE VIEW year_change AS
WITH endpoints AS (
    SELECT border, code, max(name) AS name,
           sum(CASE WHEN year = '2024' THEN trucks ELSE 0 END) AS trucks_2024,
           sum(CASE WHEN year = '2025' THEN trucks ELSE 0 END) AS trucks_2025
    FROM annual_geography
    WHERE geography = 'gateway' AND year IN ('2024', '2025')
    GROUP BY border, code
)
SELECT *, trucks_2025 - trucks_2024 AS delta FROM endpoints;
