"""Extractor incremental de Meta Ads para las fuentes PostgreSQL de dbt.

Tablas destino por defecto: public.campaign y public.ads.
Las tablas existentes no se reemplazan. Las columnas adicionales se conservan;
para filas nuevas quedan en NULL si no forman parte de las métricas extraídas.

Credenciales de Meta cargadas desde variables de entorno:
    META_APP_ID, META_APP_SECRET, META_ACCESS_TOKEN

Variables opcionales:
    POSTGRES_URL o PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD/PGSCHEMA
    PG_CAMPAIGN_TABLE (por defecto campaign)
    PG_ADS_TABLE (por defecto ads)
    META_START_DATE (solo se usa si una tabla está vacía)
"""

from __future__ import annotations

import os
import json
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
import yaml
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL

from facebook_business.api import FacebookAdsApi
from facebook_business.adobjects.adaccount import AdAccount
from facebook_business.exceptions import FacebookRequestError

load_dotenv(Path(__file__).with_name(".env"), override=False)


PGSCHEMA = os.getenv("PGSCHEMA", "public")
CAMPAIGN_TABLE = os.getenv("PG_CAMPAIGN_TABLE", "campaign")
ADS_TABLE = os.getenv("PG_ADS_TABLE", "ads")

META_APP_ID = os.getenv("META_APP_ID", "").strip()
META_APP_SECRET = os.getenv("META_APP_SECRET", "").strip()
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "").strip()

CAMPAIGN_COLUMNS = [
    "account_id", "date", "campaign_id", "campaign_name", "spend",
    "impressions", "reach", "video_25pct", "clicks_all", "link_clicks",
    "ctr", "unique_link_clicks_ctr", "messaging_started",
    "two_way_conversations",
]

ADS_COLUMNS = [
    "account", "ad_id", "campaign_id", "date_start", "impressions",
    "video_plays", "video_3s_views", "video_100pct_views",
    "retention_3s_pct", "retention_complete_pct", "thruplay",
    "curve_3s_pct_api",
]

CAMPAIGN_FIELDS = [
    "date_start", "campaign_id", "campaign_name", "spend", "impressions",
    "reach", "video_p25_watched_actions", "clicks", "ctr",
    "unique_link_clicks_ctr", "actions",
]

ADS_FIELDS = [
    "ad_id", "campaign_id", "date_start", "impressions", "clicks",
    "video_play_actions", "video_play_curve_actions",
    "video_p100_watched_actions",
]


def postgres_url() -> str:
    explicit = os.getenv("POSTGRES_URL")
    if explicit:
        return explicit

    profile = {}
    profiles_dir = Path(os.getenv("DBT_PROFILES_DIR", Path.home() / ".dbt"))
    profiles_path = profiles_dir / "profiles.yml"
    if profiles_path.exists():
        profiles = yaml.safe_load(profiles_path.read_text(encoding="utf-8")) or {}
        profile_name = os.getenv("DBT_PROFILE_NAME", "olap_meta")
        profile_config = profiles.get(profile_name, {})
        target_name = os.getenv("DBT_TARGET_NAME", profile_config.get("target", "dev"))
        profile = profile_config.get("outputs", {}).get(target_name, {})

    host = os.getenv("PGHOST") or profile.get("host", "localhost")
    port = int(os.getenv("PGPORT") or profile.get("port", 5432))
    database = os.getenv("PGDATABASE") or profile.get("dbname", "olap_meta")
    user = os.getenv("PGUSER") or profile.get("user", "postgres")
    password = os.getenv("PGPASSWORD") or profile.get("password")

    if not profile and not any(os.getenv(name) for name in ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")):
        raise RuntimeError(
            f"No se encontró {profiles_path} ni variables de conexión PostgreSQL. "
            "Configura POSTGRES_URL o las variables PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD."
        )

    return URL.create(
        "postgresql+psycopg2",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database,
    ).render_as_string(hide_password=False)


def load_account_map() -> dict[str, str]:
    raw = os.getenv("META_ACCOUNT_MAP", "").strip()
    if not raw:
        raise RuntimeError("Falta la variable de entorno META_ACCOUNT_MAP.")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("META_ACCOUNT_MAP debe contener un objeto JSON válido.") from exc
    if not isinstance(parsed, dict) or not parsed:
        raise RuntimeError("META_ACCOUNT_MAP debe ser un objeto JSON no vacío.")

    account_map = {}
    for account_id, label in parsed.items():
        if not isinstance(account_id, str) or not account_id.startswith("act_"):
            raise RuntimeError("Cada clave de META_ACCOUNT_MAP debe ser un ID act_...")
        if not isinstance(label, str) or not label.strip():
            raise RuntimeError("Cada valor de META_ACCOUNT_MAP debe ser una etiqueta no vacía.")
        account_map[account_id.strip()] = label.strip()
    return account_map


def qualified_table(name: str) -> str:
    if not name.replace("_", "").isalnum():
        raise ValueError(f"Nombre de tabla no permitido: {name}")
    if not PGSCHEMA.replace("_", "").isalnum():
        raise ValueError(f"Nombre de schema no permitido: {PGSCHEMA}")
    return f'"{PGSCHEMA}"."{name}"'


def daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def max_date(engine, table: str, column: str) -> date | None:
    query = text(f"SELECT MAX(\"{column}\")::date FROM {qualified_table(table)}")
    with engine.connect() as conn:
        value = conn.execute(query).scalar()
    return pd.to_datetime(value, errors="coerce").date() if value is not None else None


def start_date_for(engine, table: str, column: str) -> date:
    latest = max_date(engine, table, column)
    if latest:
        return latest
    configured = os.getenv("META_START_DATE")
    if not configured:
        raise RuntimeError(f"{table} está vacía. Define META_START_DATE=YYYY-MM-DD.")
    return date.fromisoformat(configured)


def api_rows(account_id: str, fields: list[str], level: str, work_date: date):
    for attempt in range(1, 4):
        try:
            return list(AdAccount(account_id).get_insights(
                fields=fields,
                params={
                    "time_range": {"since": work_date.isoformat(), "until": work_date.isoformat()},
                    "level": level,
                    "time_increment": 1,
                },
            ))
        except FacebookRequestError as exc:
            if "Error validating access token" in str(exc) or 'code": 190' in str(exc):
                raise RuntimeError("El token de Meta es inválido o expiró.") from exc
            if attempt == 3:
                raise
            time.sleep(2 * attempt)
    return []


def action_value(actions, accepted_types: set[str]) -> int:
    total = 0
    for action in actions or []:
        if action.get("action_type") in accepted_types:
            try:
                total += int(action.get("value", 0) or 0)
            except (TypeError, ValueError):
                pass
    return total


def campaign_record(row, account_label: str, work_date: date) -> dict:
    return {
        "account_id": account_label,
        "date": row.get("date_start") or work_date,
        "campaign_id": row.get("campaign_id"),
        "campaign_name": row.get("campaign_name"),
        "spend": float(row.get("spend", 0) or 0),
        "impressions": int(row.get("impressions", 0) or 0),
        "reach": int(row.get("reach", 0) or 0),
        "video_25pct": action_value(row.get("video_p25_watched_actions"), {"video_view"}),
        "clicks_all": int(row.get("clicks", 0) or 0),
        "link_clicks": action_value(row.get("actions"), {"link_click"}),
        "ctr": float(row.get("ctr", 0) or 0),
        "unique_link_clicks_ctr": float(row.get("unique_link_clicks_ctr", 0) or 0),
        "messaging_started": action_value(row.get("actions"), {
            "onsite_conversion.messaging_conversation_started_7d",
            "onsite_conversion.messaging_conversation_started",
            "onsite_conversion.messaging_first_reply",
        }),
        "two_way_conversations": action_value(row.get("actions"), {
            "onsite_conversion.messaging_user_depth_2_message_send",
        }),
    }


def ad_video_stats(row):
    video_plays = action_value(row.get("video_play_actions"), {"video_view"})
    curve = []
    for item in row.get("video_play_curve_actions", []) or []:
        if isinstance(item, dict) and item.get("action_type") == "video_view":
            curve = item.get("value", []) if isinstance(item.get("value", []), list) else []
            break
    curve_3s = float(curve[3] or 0) if len(curve) > 3 else 0.0
    video_3s = round(video_plays * curve_3s / 100) if video_plays and curve_3s else 0
    video_100 = action_value(row.get("video_p100_watched_actions"), {"video_view"})
    impressions = int(row.get("impressions", 0) or 0)
    return video_plays, video_3s, video_100, impressions, curve_3s


def ad_record(row, account_label: str, work_date: date) -> dict:
    plays, views_3s, views_100, impressions, curve_3s = ad_video_stats(row)
    return {
        "account": account_label,
        "ad_id": row.get("ad_id"),
        "campaign_id": row.get("campaign_id"),
        "date_start": row.get("date_start") or work_date,
        "impressions": impressions,
        "video_plays": plays,
        "video_3s_views": views_3s,
        "video_100pct_views": views_100,
        "retention_3s_pct": views_3s / impressions if impressions else 0,
        "retention_complete_pct": views_100 / views_3s if views_3s else 0,
        "thruplay": views_100,
        "curve_3s_pct_api": curve_3s,
    }


def table_columns(engine, table: str) -> list[str]:
    columns = inspect(engine).get_columns(table, schema=PGSCHEMA)
    return [column["name"] for column in columns]


def replace_keys(engine, table: str, frame: pd.DataFrame, key_columns: list[str], target_columns: list[str]):
    if frame.empty:
        return 0
    existing = table_columns(engine, table)
    insert_columns = [column for column in target_columns if column in existing]
    missing = [column for column in key_columns if column not in insert_columns]
    if missing:
        raise RuntimeError(f"{table} no contiene claves requeridas: {missing}")

    frame = frame.copy()
    for column in insert_columns:
        if column not in frame:
            frame[column] = None
    frame = frame[insert_columns].drop_duplicates(subset=key_columns, keep="last")

    delete_sql = text(
        f"DELETE FROM {qualified_table(table)} WHERE " + " AND ".join(
            f'"{column}" = :{column}' for column in key_columns
        )
    )
    quoted_columns = ", ".join('"' + column + '"' for column in insert_columns)
    bind_columns = ", ".join(":" + column for column in insert_columns)
    insert_sql = text(
        f"INSERT INTO {qualified_table(table)} ({quoted_columns}) VALUES ({bind_columns})"
    )
    records = frame.astype(object).where(pd.notna(frame), None).to_dict("records")
    with engine.begin() as conn:
        conn.execute(delete_sql, frame[key_columns].astype(object).to_dict("records"))
        conn.execute(insert_sql, records)
    return len(records)


def main():
    missing_meta = [
        name for name, value in (
            ("META_APP_ID", META_APP_ID),
            ("META_APP_SECRET", META_APP_SECRET),
            ("META_ACCESS_TOKEN", META_ACCESS_TOKEN),
        ) if not value
    ]
    if missing_meta:
        raise RuntimeError(
            "Faltan variables de entorno de Meta: " + ", ".join(missing_meta)
        )
    account_map = load_account_map()

    engine = create_engine(postgres_url(), future=True)
    FacebookAdsApi.init(
        META_APP_ID,
        META_APP_SECRET,
        META_ACCESS_TOKEN,
    )
    end_date = date.today() - timedelta(days=1)
    campaign_start = start_date_for(engine, CAMPAIGN_TABLE, "date")
    ads_start = start_date_for(engine, ADS_TABLE, "date_start")
    print(f"campaign: {campaign_start} -> {end_date}")
    print(f"ads: {ads_start} -> {end_date}")

    campaign_rows = []
    ad_rows = []
    for account_id, account_label in account_map.items():
        for work_date in daterange(campaign_start, end_date):
            campaign_rows.extend(
                campaign_record(row, account_label, work_date)
                for row in api_rows(account_id, CAMPAIGN_FIELDS, "campaign", work_date)
            )
            time.sleep(0.25)
        for work_date in daterange(ads_start, end_date):
            ad_rows.extend(
                ad_record(row, account_label, work_date)
                for row in api_rows(account_id, ADS_FIELDS, "ad", work_date)
            )
            time.sleep(0.25)

    campaign_count = replace_keys(
        engine, CAMPAIGN_TABLE, pd.DataFrame(campaign_rows),
        ["account_id", "date", "campaign_id"], CAMPAIGN_COLUMNS,
    )
    ads_count = replace_keys(
        engine, ADS_TABLE, pd.DataFrame(ad_rows),
        ["account", "ad_id", "campaign_id", "date_start"], ADS_COLUMNS,
    )
    print(f"campaign rows written: {campaign_count}")
    print(f"ads rows written: {ads_count}")


if __name__ == "__main__":
    main()
