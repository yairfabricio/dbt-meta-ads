# Extractor Meta Ads

Carga datos incrementales en `public.campaign` y `public.ads`. Usa la fecha máxima de cada tabla y vuelve a consultar ese día para actualizar sus datos.

## Configuración

1. Desde la raíz, ejecuta `Copy-Item .\extract_load\.env.example .\extract_load\.env`.
2. Define `META_APP_ID`, `META_APP_SECRET`, `META_ACCESS_TOKEN` y `META_ACCOUNT_MAP`.
3. Configura PostgreSQL con `POSTGRES_URL`, las variables `PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER`/`PGPASSWORD`, o el perfil dbt `olap_meta` en `%USERPROFILE%\.dbt\profiles.yml`.

Si una tabla está vacía, define `META_START_DATE`.

## Ejecución

Desde la raíz del proyecto:

```powershell
.\.venv\Scripts\python.exe .\extract_load\extractor_meta_ads_postgres.py
```
