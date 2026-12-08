{{config(materialized='table')}}
select ad_id,
date_start::date as date_start,
campaign_id,
impressions,
video_plays,
video_3s_views,
video_100pct_views,
retention_3s_pct,
retention_complete_pct,
thruplay,
curve_3s_pct_api
from {{ref('stg_ad')}}
union ALL
select
'-1' as ad_id,
'1900-01-01' as date_start,
'-1' as campaign_id,
0 as impressions,
0 as video_plays,
0 as video_3s_views,
0 as video_100pct_views,
0 as retention_3s_pct,
0 as retention_complete_pct,
0 as thruplay,
0 as curve_3s_pct_api