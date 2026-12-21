with digits as (
    select 0 as d union all select 1 union all select 2 union all select 3 union all select 4
    union all select 5 union all select 6 union all select 7 union all select 8 union all select 9
),

numbers as (
    select
        d0.d + d1.d * 10 + d2.d * 100 + d3.d * 1000 as day_offset
    from digits as d0
    cross join digits as d1
    cross join digits as d2
    cross join (select 0 as d union all select 1) as d3
),

dates as (
    select
        cast(cast('2024-01-01' as date) + cast(day_offset as integer) as date) as date_day
    from numbers
    where day_offset <= 1460
)

select
    cast(date_day as date) as date_day,
    cast(date_trunc('month', date_day) as date) as month_start
from dates
where date_day <= cast('2027-12-31' as date)
