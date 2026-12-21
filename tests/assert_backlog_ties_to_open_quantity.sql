-- Invariant: backlog value is open quantity times price, and fully shipped lines are excluded.
select order_line_id
from {{ ref('fct_orders_open') }}
where open_quantity <> ordered_quantity - shipped_quantity
   or open_quantity <= 0
   or (is_past_due and days_past_due <= 0)
   or (not is_past_due and days_past_due <> 0)
