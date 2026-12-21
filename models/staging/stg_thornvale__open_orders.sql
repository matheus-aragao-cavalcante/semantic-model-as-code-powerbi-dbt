select
    upper(trim(cast(order_line_id as varchar))) as order_line_id,
    upper(trim(cast(order_id as varchar))) as order_id,
    upper(trim(cast(customer_id as varchar))) as customer_id,
    upper(trim(cast(region_id as varchar))) as region_id,
    upper(trim(cast(sku_id as varchar))) as sku_id,
    cast(order_date as date) as order_date,
    cast(promised_date as date) as promised_date,
    cast(ordered_quantity as integer) as ordered_quantity,
    cast(shipped_quantity as integer) as shipped_quantity,
    cast(unit_price_cents as bigint) as unit_price_cents,
    lower(trim(cast(order_status as varchar))) as order_status
from {{ ref('open_orders') }}
