select
    upper(trim(cast(line_id as varchar))) as line_id,
    upper(trim(cast(invoice_id as varchar))) as invoice_id,
    upper(trim(cast(sku_id as varchar))) as sku_id,
    cast(quantity as integer) as quantity,
    cast(unit_price_cents as bigint) as unit_price_cents,
    cast(discount_bps as integer) as discount_bps
from {{ ref('invoice_lines') }}
