with skills as {{ json_items(
    source('portfolio', 'content'), 'json', '$.skills[*]', item='skill'
) }},

items as {{ json_items('skills', 'skill', '$.tools[*]', keep=['position as skill_position']) }}

select
    skill_position,
    position,
    item ->> '$' as tool
from items
