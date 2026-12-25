-- The portfolio's "at a glance" rows. Role is already the pane's title line and
-- status is drawn as the open-to-work dot, so neither is repeated here.
select
    cast(row_number() over (order by position) as integer) as position,
    key,
    value
from {{ ref('stg_portfolio__glance') }}
where key not in ('role', 'status')
