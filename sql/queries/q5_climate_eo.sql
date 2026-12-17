-- Q5. What do NASA climate data and NASA Earth-observation data say about the study area?
-- One row, one JSON document:
--   * primary_month : NASA POWER daily 2026-10-01..2026-10-31 (the brief's window)
--   * context_13m   : NASA POWER daily 2025-10-01..2026-10-31 (396 days) for seasonal context
--   * monthly_context: month-by-month aggregates of the context window
--   * primary extremes: warmest / coolest / wettest day of October 2026
--   * satellite_scenes: GIBS true-colour + NDVI-8day tiles actually downloaded (metadata only;
--                       the PNG/JPG pixels are rendered references, not calibrated measurements)
--   * eo_numeric_gaps : the recorded AppEEARS gap (no numeric land-cover/NDVI values fabricated)
-- Solar irradiance is stored both as delivered (MJ/m^2/day) and canonical (kWh/m^2/day = /3.6).
SET search_path TO heuro, public;

SELECT jsonb_build_object(
    'primary_month', (SELECT to_jsonb(s) FROM v_climate_series_summary s WHERE s.series = 'primary_month'),
    'context_13m',   (SELECT to_jsonb(s) FROM v_climate_series_summary s WHERE s.series = 'context_13m'),
    'monthly_context', (
        SELECT jsonb_agg(to_jsonb(m) ORDER BY m.month)
        FROM v_climate_monthly m WHERE m.series = 'context_13m'
    ),
    'primary_extremes', jsonb_build_object(
        'warmest_day', (SELECT to_jsonb(x) FROM (
            SELECT observation_date, temp_c, precip_mm, solar_kwh_m2
            FROM climate_observation WHERE series = 'primary_month'
            ORDER BY temp_c DESC, observation_date LIMIT 1) x),
        'coolest_day', (SELECT to_jsonb(x) FROM (
            SELECT observation_date, temp_c, precip_mm, solar_kwh_m2
            FROM climate_observation WHERE series = 'primary_month'
            ORDER BY temp_c ASC, observation_date LIMIT 1) x),
        'wettest_day', (SELECT to_jsonb(x) FROM (
            SELECT observation_date, precip_mm, temp_c, solar_kwh_m2
            FROM climate_observation WHERE series = 'primary_month'
            ORDER BY precip_mm DESC, observation_date LIMIT 1) x)
    ),
    'satellite_scenes', (
        SELECT jsonb_agg(jsonb_build_object(
            'scene_id', scene_id,
            'product', product,
            'layer', layer,
            'observation_date', observation_date,
            'tile_matrix_set', tile_matrix_set,
            'zoom', zoom,
            'tile_row', tile_row,
            'tile_col', tile_col,
            'bbox', jsonb_build_object(
                'min_lon', round(ST_XMin(bbox)::numeric, 6),
                'min_lat', round(ST_YMin(bbox)::numeric, 6),
                'max_lon', round(ST_XMax(bbox)::numeric, 6),
                'max_lat', round(ST_YMax(bbox)::numeric, 6)),
            'image_path', image_path,
            'source_url', source_url,
            'accessed_date', accessed_date,
            'sha256', sha256,
            'notes', notes
        ) ORDER BY observation_date, scene_id)
        FROM satellite_scene
    ),
    'eo_numeric_gaps', (
        SELECT jsonb_agg(jsonb_build_object(
            'gap_id', gap_id, 'dataset', dataset, 'field', field,
            'http_status', http_status, 'observed', observed, 'impact', impact, 'resolution', resolution)
            ORDER BY gap_id)
        FROM data_gap WHERE dataset = 'NASA AppEEARS'
    ),
    'sensor_fill_value', (SELECT DISTINCT raw_fill_value FROM climate_observation LIMIT 1),
    'units', jsonb_build_object(
        'temp_c', 'degrees Celsius (T2M, 2 m air temperature, daily mean)',
        'precip_mm', 'mm/day (PRECTOTCORR; summed to mm for totals)',
        'solar_mj_m2_day', 'MJ/m^2/day as delivered by NASA POWER (ALLSKY_SFC_SW_DWN)',
        'solar_kwh_m2', 'kWh/m^2/day canonical = MJ/m^2/day / 3.6'
    )
) AS climate_eo;
