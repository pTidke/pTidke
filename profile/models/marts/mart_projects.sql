with projects as (
    select
        *,
        -- the first sentence of the write-up; the whole text when it has no sentence end
        coalesce(nullif(regexp_extract(approach, '^(.*?[.!?])(\s|$)', 1), ''), approach) as first_sentence
    from {{ ref('stg_portfolio__projects') }}
),

site as (
    select rtrim(site_url, '/') as site_url from {{ ref('stg_portfolio__profile') }}
),

-- the metric the portfolio marks as the accent, else the first one
metric as (
    select project_position, value, label
    from {{ ref('stg_portfolio__project_metrics') }}
    qualify row_number() over (partition by project_position order by is_accent desc, position) = 1
),

stack as (
    select
        project_position,
        max(case when position = 1 then tool end) as stack_1,
        max(case when position = 2 then tool end) as stack_2,
        max(case when position = 3 then tool end) as stack_3
    from {{ ref('stg_portfolio__project_stack') }}
    group by project_position
),

-- where the pane links to: something live to try, else the code
link as (
    select project_position, label, href
    from {{ ref('stg_portfolio__project_links') }}
    where kind in ('live', 'repo')
    qualify row_number() over (
        partition by project_position order by case kind when 'live' then 1 else 2 end, position
    ) = 1
),

repo_link as (
    select
        project_position,
        lower(regexp_extract(href, 'github\.com/[^/]+/([^/#?]+)', 1)) as repo_name
    from {{ ref('stg_portfolio__project_links') }}
    where kind = 'repo'
    qualify row_number() over (partition by project_position order by position) = 1
),

repos as (
    select lower(name) as repo_name, cast(last_commit_at as date) as last_commit_date
    from {{ ref('stg_github__repos') }}
)

select
    projects.position,
    projects.file,
    projects.name,
    case
        when contains(first_sentence, ' — ') then rtrim(split_part(first_sentence, ' — ', 1), ' .,;:') || '.'
        when regexp_matches(first_sentence, '[.!?]$') then first_sentence
        else first_sentence || '.'
    end as summary,
    metric.value as metric_value,
    metric.label as metric_label,
    stack.stack_1,
    stack.stack_2,
    stack.stack_3,
    coalesce(
        projects.status,
        case when link.label ilike 'live%' then 'live' else link.label end || ' ↗',
        'portfolio ↗'
    ) as note,
    coalesce(link.href, site.site_url) as link_url,
    repos.last_commit_date
from projects
cross join site
left join metric on metric.project_position = projects.position
left join stack on stack.project_position = projects.position
left join link on link.project_position = projects.position
left join repo_link on repo_link.project_position = projects.position
left join repos on repos.repo_name = repo_link.repo_name
