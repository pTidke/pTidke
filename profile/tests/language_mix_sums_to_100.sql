-- An empty mix is allowed (no repo pushed in a year); anything else adds up to 100.
select sum(pct) as total
from {{ ref('mart_language_mix') }}
having count(*) > 0 and sum(pct) != 100
