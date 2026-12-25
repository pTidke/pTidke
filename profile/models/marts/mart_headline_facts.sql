-- Two or three headline numbers for each node of the lineage on the page.
with experience as (
    select 'experience' as node, 1 as node_position, position, value, label
    from {{ ref('stg_portfolio__headlines') }}
),

projects as (
    select 'projects' as node, 2 as node_position, 1 as position,
           cast(count(*) as varchar) as value, 'case studies' as label
    from {{ ref('stg_portfolio__projects') }}
    union all
    select 'projects', 2, 2, cast(count(distinct project_position) as varchar), 'live to try'
    from {{ ref('stg_portfolio__project_links') }}
    where kind = 'live'
),

about as (
    select 'about' as node, 3 as node_position, 1 as position,
           split_part(degree, ' ', 1) as value,
           trim(substr(degree, length(split_part(degree, ' ', 1)) + 1)) as label
    from {{ ref('stg_portfolio__education') }}
    where position = 1
    union all
    select 'about', 3, 2, cast(count(*) as varchar), 'certificates & awards'
    from {{ ref('stg_portfolio__certificates') }}
),

facts as (
    select * from experience
    union all
    select * from projects
    union all
    select * from about
)

select
    node,
    cast(node_position as integer) as node_position,
    cast(position as integer) as position,
    value,
    label
from facts
