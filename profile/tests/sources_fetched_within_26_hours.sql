-- The page must not be rebuilt from stale bronze: both fetches happened less than 26 hours before this run.
select 'github' as source, fetched_at
from {{ ref('stg_github__meta') }}
where fetched_at < {{ now_ts() }} - interval 26 hour
union all
select 'portfolio' as source, fetched_at
from {{ ref('stg_portfolio__meta') }}
where fetched_at < {{ now_ts() }} - interval 26 hour
