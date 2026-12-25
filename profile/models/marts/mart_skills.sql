select
    skills.position,
    skills.domain,
    skills.accent,
    coalesce(string_agg(tools.tool, ' · ' order by tools.position), '') as tools,
    cast(count(tools.tool) as integer) as tool_count
from {{ ref('stg_portfolio__skills') }} as skills
left join {{ ref('stg_portfolio__skill_tools') }} as tools on tools.skill_position = skills.position
group by skills.position, skills.domain, skills.accent
