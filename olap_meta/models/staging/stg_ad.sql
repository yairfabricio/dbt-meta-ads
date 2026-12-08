with source as (
    select * from {{ source('ad', 'ads') }}
)
select * from source