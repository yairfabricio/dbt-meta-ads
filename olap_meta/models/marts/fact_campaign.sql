{{config(materialized='table')}}
select 
    campaign_id,
    "date"::DATE as date,
    spend,
    impressions,
    reach,
    video_25pct,
    clicks_all,
    link_clicks,
    ctr,
    unique_link_clicks_ctr,
    messaging_started,
    two_way_conversations
from {{ref('stg_campaign')}}
union ALL
select 
'-1' as campaign_id,
'1900-01-01' as date_start,
0 as spend,
0 as impressions,
0 as reach,
0 as video_25pct,
0 as clicks_all,
0 as link_clicks,
0 as ctr,
0 as unique_link_clicks_ctr,
0 as first_replies,
0 as two_way_conversations
