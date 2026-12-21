-- Invariant: net = invoiced - returns and margin = net - cost on every invoice line.
select line_id
from {{ ref('fct_sales') }}
where net_amount <> invoiced_amount - return_amount
   or gross_margin_amount <> net_amount - cost_amount
   or invoiced_amount <> gross_amount - discount_amount
