with source as (
    select * from {{source('campaign','campaign')}}
)
select * from source