with projects as {{ json_items(
    source('portfolio', 'content'), 'json', '$.projects[*]', item='project'
) }},

items as {{ json_items('projects', 'project', '$.links[*]', keep=['position as project_position']) }}

select
    project_position,
    position,
    item ->> '$.kind' as kind,
    item ->> '$.label' as label,
    item ->> '$.href' as href
from items
