-- Invariant: every Cold-Chain invoice line carries the supplier in force on its invoice date.
select fct.line_id
from {{ ref('fct_sales') }} as fct
inner join {{ ref('dim_product') }} as products on fct.product_key = products.product_key
where products.product_family = 'Cold-Chain Packaging'
  and (
      (fct.invoice_date < cast('2026-09-01' as date) and fct.supplier_name <> 'Northfrost Insulation Co.')
      or (fct.invoice_date >= cast('2026-09-01' as date) and fct.supplier_name <> 'Glacierline Materials')
  )
