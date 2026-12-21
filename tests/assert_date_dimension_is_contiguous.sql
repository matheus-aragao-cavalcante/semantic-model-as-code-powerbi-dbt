-- Invariant: Power BI time intelligence needs a gap-free date table.
select count(*) as days, min(date_day) as first_day, max(date_day) as last_day
from {{ ref('dim_date') }}
having date_diff('day', min(date_day), max(date_day)) + 1 <> count(*)
