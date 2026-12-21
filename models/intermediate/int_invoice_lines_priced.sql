-- One row per invoice line with money in integer cents and the supplier in force on the invoice date.
with lines as (
    select * from {{ ref('stg_thornvale__invoice_lines') }}
),

invoices as (
    select * from {{ ref('stg_thornvale__invoices') }}
),

products as (
    select * from {{ ref('stg_thornvale__products') }}
),

suppliers as (
    select * from {{ ref('stg_thornvale__supplier_assignments') }}
),

priced as (
    select
        lines.line_id,
        lines.invoice_id,
        invoices.invoice_date,
        invoices.customer_id,
        invoices.region_id,
        lines.sku_id,
        lines.quantity,
        lines.unit_price_cents,
        lines.discount_bps,
        products.standard_cost_cents,
        cast(lines.quantity as bigint) * lines.unit_price_cents as gross_cents,
        cast(
            round(
                cast(cast(lines.quantity as bigint) * lines.unit_price_cents as decimal(24, 4))
                * cast(lines.discount_bps as decimal(24, 4)) / 10000.0,
                0
            ) as bigint
        ) as discount_cents,
        cast(lines.quantity as bigint) * products.standard_cost_cents as shipped_cost_cents
    from lines
    inner join invoices on lines.invoice_id = invoices.invoice_id
    inner join products on lines.sku_id = products.sku_id
)

select
    priced.*,
    priced.gross_cents - priced.discount_cents as invoiced_cents,
    suppliers.supplier_name
from priced
left join suppliers
    on priced.sku_id = suppliers.sku_id
    and priced.invoice_date >= suppliers.valid_from
    and priced.invoice_date < suppliers.valid_to
