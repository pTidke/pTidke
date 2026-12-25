select row_position, count(*) as cells, count(distinct day) as days
from {{ ref('mart_activity_grid') }}
group by row_position
having count(*) != 28 or count(distinct day) != 28
