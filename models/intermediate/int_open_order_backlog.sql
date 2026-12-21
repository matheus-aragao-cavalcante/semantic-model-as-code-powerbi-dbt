-- Open order lines valued at the order price; past-due means promised before the as-of date.
{% set as_of = "cast('" ~ var('reporting_end_date') ~ "' as date)" %}

select
    order_line_id,
    order_id,
    customer_id,
    region_id,
    sku_id,
    order_date,
    promised_date,
    order_status,
    ordered_quantity,
    shipped_quantity,
    ordered_quantity - shipped_quantity as open_quantity,
    unit_price_cents,
    cast(ordered_quantity - shipped_quantity as bigint) * unit_price_cents as backlog_cents,
    date_diff('day', order_date, {{ as_of }}) as days_open,
    greatest(date_diff('day', promised_date, {{ as_of }}), 0) as days_past_due,
    promised_date < {{ as_of }} as is_past_due
from {{ ref('stg_thornvale__open_orders') }}
where ordered_quantity - shipped_quantity > 0
