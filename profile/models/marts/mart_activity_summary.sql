with calendar as (
    select day, contributions from {{ ref('stg_github__calendar_days') }} where day <= {{ today() }}
),

-- a streak may end today, or yesterday while today is still empty
anchor as (
    select case
        when coalesce((select max(contributions) from calendar where day = {{ today() }}), 0) > 0
            then {{ today() }}
        else {{ today() }} - 1
    end as day
),

last_gap as (
    select max(calendar.day) as day
    from calendar
    cross join anchor
    where calendar.contributions = 0 and calendar.day <= anchor.day
),

active_repos as (
    select count(distinct commits.repo_name) as repos_active
    from {{ ref('stg_github__commits') }} as commits
    inner join {{ ref('stg_github__repos') }} as repos on repos.name = commits.repo_name
    where not repos.is_fork
      and commits.committed_day between {{ window_start() }} and {{ today() }}
)

select
    totals.contributions_12mo,
    cast(case
        when last_gap.day is not null then date_diff('day', last_gap.day, anchor.day)
        else (select count(*) from calendar where calendar.day <= anchor.day)
    end as integer) as current_streak_days,
    cast(active_repos.repos_active as integer) as repos_active_28d,
    {{ window_start() }} as window_start,
    {{ today() }} as window_end
from {{ ref('stg_github__contribution_totals') }} as totals
cross join anchor
cross join last_gap
cross join active_repos
