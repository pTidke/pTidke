-- Exactly one "all activity" row, and it is the last one.
select *
from (
    select
        count(distinct row_position) filter (where is_total) as total_rows,
        max(row_position) filter (where is_total) as total_position,
        max(row_position) as last_position
    from {{ ref('mart_activity_grid') }}
)
where total_rows != 1 or total_position != last_position
