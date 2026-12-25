-- One row of 28 days per repo for the (up to) five public, non-fork repos with
-- the most of the owner's commits in the window, then a last row with all
-- contribution activity from the calendar. Bot commits are never counted: the
-- ingest only asks for commits the owner authored.
with days as (
    select {{ today() }} - cast(n as integer) as day
    from range(28) as offsets (n)
),

repo_days as (
    select commits.repo_name, commits.committed_day as day, count(*) as commits
    from {{ ref('stg_github__commits') }} as commits
    inner join {{ ref('stg_github__repos') }} as repos on repos.name = commits.repo_name
    where not repos.is_fork
      and commits.committed_day between {{ window_start() }} and {{ today() }}
    group by commits.repo_name, commits.committed_day
),

top_repos as (
    select
        repos.name as repo_name,
        cast(row_number() over (
            order by sum(repo_days.commits) desc, repos.pushed_at desc, repos.name
        ) as integer) as row_position
    from repo_days
    inner join {{ ref('stg_github__repos') }} as repos on repos.name = repo_days.repo_name
    group by repos.name, repos.pushed_at
    qualify row_position <= 5
),

repo_rows as (
    select
        top_repos.row_position,
        left(top_repos.repo_name, 14) as label,
        false as is_total,
        days.day,
        cast(coalesce(repo_days.commits, 0) as integer) as commits
    from top_repos
    cross join days
    left join repo_days on repo_days.repo_name = top_repos.repo_name and repo_days.day = days.day
),

total_row as (
    select
        cast((select count(*) from top_repos) + 1 as integer) as row_position,
        'all activity' as label,
        true as is_total,
        days.day,
        cast(coalesce(calendar.contributions, 0) as integer) as commits
    from days
    left join {{ ref('stg_github__calendar_days') }} as calendar on calendar.day = days.day
),

cells as (
    select * from repo_rows
    union all
    select * from total_row
)

select
    row_position,
    label,
    is_total,
    day,
    commits,
    cast(case
        when commits = 0 then 0
        when commits = 1 then 1
        when commits <= 3 then 2
        when commits <= 6 then 3
        else 4
    end as integer) as level
from cells
