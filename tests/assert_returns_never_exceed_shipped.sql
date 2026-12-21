-- Invariant: a line never gets back more units than it shipped, nor a larger credit than it invoiced.
select line_id
from {{ ref('fct_sales') }}
where returned_quantity > quantity
   or return_amount > invoiced_amount
   or replacement_quantity > returned_quantity
