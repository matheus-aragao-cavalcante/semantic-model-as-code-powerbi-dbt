select
    upper(trim(cast(sku_id as varchar))) as sku_id,
    trim(cast(sku_name as varchar)) as sku_name,
    trim(cast(product_family as varchar)) as product_family,
    lower(trim(cast(unit_of_measure as varchar))) as unit_of_measure,
    cast(list_price_cents as bigint) as list_price_cents,
    cast(standard_cost_cents as bigint) as standard_cost_cents
from {{ ref('products') }}
