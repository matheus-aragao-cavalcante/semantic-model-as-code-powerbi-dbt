select
    backlog.order_line_id,
    backlog.order_id,
    {{ date_key('backlog.order_date') }} as order_date_key,
    {{ date_key('backlog.promised_date') }} as promised_date_key,
    customers.customer_key,
    products.product_key,
    regions.region_key,
    backlog.order_status,
    backlog.ordered_quantity,
    backlog.shipped_quantity,
    backlog.open_quantity,
    {{ cents_to_usd('backlog.backlog_cents') }} as backlog_amount,
    cast(backlog.days_open as integer) as days_open,
    cast(backlog.days_past_due as integer) as days_past_due,
    backlog.is_past_due
from {{ ref('int_open_order_backlog') }} as backlog
inner join {{ ref('dim_customer') }} as customers on backlog.customer_id = customers.customer_id
inner join {{ ref('dim_product') }} as products on backlog.sku_id = products.sku_id
inner join {{ ref('dim_region') }} as regions on backlog.region_id = regions.region_id
