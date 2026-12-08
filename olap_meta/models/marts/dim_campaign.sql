{{config(materialized='table')}}
with campañas_unicas as (
    select distinct on (campaign_id)
        campaign_id,
        account_id,
        campaign_name
    from {{ref('stg_campaign')}}
)
select 
*
from campañas_unicas
union ALL
select
-1 as campaign_id,
'no_account' as account,
'no_name' as campaign_name