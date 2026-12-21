-- Invoice-line grain. Returns are attributed to the originating invoice line (invoice-date view).
-- cost_amount = shipped cost + replacement shipments (no revenue) - restocked goods.
with priced as (
    select * from {{ ref('int_invoice_lines_priced') }}
),

returns as (
    select * from {{ ref('int_returns_by_line') }}
)

select
    priced.line_id,
    priced.invoice_id,
    priced.invoice_date,
    {{ date_key('priced.invoice_date') }} as invoice_date_key,
    customers.customer_key,
    products.product_key,
    regions.region_key,
    coalesce(priced.supplier_name, 'Unassigned') as supplier_name,
    priced.quantity,
    cast(coalesce(returns.returned_quantity, 0) as integer) as returned_quantity,
    cast(coalesce(returns.replacement_quantity, 0) as integer) as replacement_quantity,
    coalesce(returns.return_events, 0) > 0 as has_return,
    {{ cents_to_usd('priced.unit_price_cents') }} as unit_price_usd,
    {{ cents_to_usd('priced.gross_cents') }} as gross_amount,
    {{ cents_to_usd('priced.discount_cents') }} as discount_amount,
    {{ cents_to_usd('priced.invoiced_cents') }} as invoiced_amount,
    {{ cents_to_usd('coalesce(returns.return_credit_cents, 0)') }} as return_amount,
    {{ cents_to_usd('priced.invoiced_cents - coalesce(returns.return_credit_cents, 0)') }} as net_amount,
    {{ cents_to_usd('priced.shipped_cost_cents + coalesce(returns.replacement_cost_cents, 0) - coalesce(returns.restocked_cost_cents, 0)') }} as cost_amount,
    {{ cents_to_usd('coalesce(returns.replacement_cost_cents, 0)') }} as replacement_cost_amount,
    {{ cents_to_usd('priced.invoiced_cents - coalesce(returns.return_credit_cents, 0) - (priced.shipped_cost_cents + coalesce(returns.replacement_cost_cents, 0) - coalesce(returns.restocked_cost_cents, 0))') }} as gross_margin_amount
from priced
inner join {{ ref('dim_customer') }} as customers on priced.customer_id = customers.customer_id
inner join {{ ref('dim_product') }} as products on priced.sku_id = products.sku_id
inner join {{ ref('dim_region') }} as regions on priced.region_id = regions.region_id
left join returns on priced.line_id = returns.line_id
