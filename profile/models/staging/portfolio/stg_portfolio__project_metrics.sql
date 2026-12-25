with projects as {{ json_items(
    source('portfolio', 'content'), 'json', '$.projects[*]', item='project'
) }},

items as {{ json_items('projects', 'project', '$.metrics[*]', keep=['position as project_position']) }}

select
    project_position,
    position,
    item ->> '$.value' as value,
    item ->> '$.label' as label,
    coalesce(cast(item ->> '$.accent' as boolean), false) as is_accent
from items
