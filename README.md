# Meta Ads OLAP

Carga datos de Meta Ads en PostgreSQL y transforma las tablas con dbt.

## Preparación

Desde la raíz del proyecto, en PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\extract_load\requirements.txt dbt-postgres
Copy-Item .\extract_load\.env.example .\extract_load\.env
```

Completa `extract_load/.env` con las credenciales de Meta y el mapa de cuentas. Configura el perfil `olap_meta` en `%USERPROFILE%\.dbt\profiles.yml` para conectar con PostgreSQL.

## Ejecución

```powershell
.\.venv\Scripts\python.exe .\extract_load\extractor_meta_ads_postgres.py
.\.venv\Scripts\dbt.exe deps --project-dir .\olap_meta
.\.venv\Scripts\dbt.exe build --project-dir .\olap_meta
```
## Evidencia de Ejecución y Linaje de Datos (DAG)

### Grafo de Linaje en dbt Docs
![Linaje del modelo dimensional](docs/DAG.png)