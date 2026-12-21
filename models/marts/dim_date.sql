{% set latest_month = "date_trunc('month', cast('" ~ var('reporting_end_date') ~ "' as date))" %}

select
    {{ date_key('date_day') }} as date_key,
    date_day,
    cast(extract(year from date_day) as integer) as year_number,
    cast(extract(quarter from date_day) as integer) as quarter_number,
    cast(extract(year from date_day) as varchar) || ' Q' || cast(extract(quarter from date_day) as varchar) as quarter_label,
    cast(extract(month from date_day) as integer) as month_number,
    strftime(date_day, '%b') as month_name,
    month_start,
    strftime(date_day, '%Y-%m') as year_month,
    cast((extract(year from date_day) - 2024) * 12 + extract(month from date_day) as integer) as month_index,
    cast(isodow(date_day) as integer) as weekday_number,
    month_start = cast({{ latest_month }} as date) as is_latest_month
from {{ ref('time_spine_daily') }}
where date_day >= cast('{{ var("calendar_start_date") }}' as date)
  and date_day <= cast('{{ var("calendar_end_date") }}' as date)
