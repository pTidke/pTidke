-- Share of each primary language among public, non-fork repos pushed in the last
-- year: the top three and "other", rounded so the shares always add up to 100.
with counts as (
    select primary_language as language, count(*) as repos
    from {{ ref('stg_github__repos') }}
    where not is_fork
      and primary_language is not null
      and pushed_at >= {{ now_ts() }} - interval 365 day
    group by primary_language
),

ranked as (
    select *, row_number() over (order by repos desc, language) as language_rank from counts
),

grouped as (
    select
        case when language_rank <= 3 then language else 'other' end as language,
        min(language_rank) as first_rank,
        sum(repos) as repos
    from ranked
    group by 1
),

shares as (
    select *, 100.0 * repos / sum(repos) over () as exact_pct from grouped
),

-- largest-remainder rounding: floor every share, then hand the missing points
-- to the shares that lost the most
floored as (
    select
        *,
        floor(exact_pct) as base_pct,
        row_number() over (order by exact_pct - floor(exact_pct) desc, first_rank) as remainder_rank,
        100 - sum(floor(exact_pct)) over () as points_left
    from shares
)

select
    cast(row_number() over (order by first_rank) as integer) as position,
    language,
    cast(base_pct + case when remainder_rank <= points_left then 1 else 0 end as integer) as pct
from floored
