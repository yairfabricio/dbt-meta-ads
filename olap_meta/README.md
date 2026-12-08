# dbt OLAP Meta

Proyecto dbt para transformar los datos de Meta Ads en PostgreSQL. Requiere el perfil `olap_meta` en `%USERPROFILE%\.dbt\profiles.yml`.

Desde la raíz del proyecto:

```powershell
.\.venv\Scripts\dbt.exe deps --project-dir .\olap_meta
.\.venv\Scripts\dbt.exe build --project-dir .\olap_meta
```
