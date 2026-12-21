select
    upper(trim(cast(invoice_id as varchar))) as invoice_id,
    upper(trim(cast(customer_id as varchar))) as customer_id,
    upper(trim(cast(region_id as varchar))) as region_id,
    cast(invoice_date as date) as invoice_date,
    trim(cast(payment_terms as varchar)) as payment_terms
from {{ ref('invoices') }}
