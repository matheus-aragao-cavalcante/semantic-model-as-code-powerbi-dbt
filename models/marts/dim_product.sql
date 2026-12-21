with current_supplier as (
    select sku_id, supplier_name
    from {{ ref('stg_thornvale__supplier_assignments') }}
    where valid_to = cast('9999-12-31' as date)
)

select
    cast(row_number() over (order by products.sku_id) as integer) as product_key,
    products.sku_id,
    products.sku_name,
    products.product_family,
    products.unit_of_measure,
    {{ cents_to_usd('products.list_price_cents') }} as list_price_usd,
    {{ cents_to_usd('products.standard_cost_cents') }} as standard_cost_usd,
    coalesce(current_supplier.supplier_name, 'Unassigned') as current_supplier_name
from {{ ref('stg_thornvale__products') }} as products
left join current_supplier on products.sku_id = current_supplier.sku_id
