with days as {{ json_items(
    source('github', 'contributions'), 'json',
    '$.data.user.contributionsCollection.contributionCalendar.weeks[*].contributionDays[*]'
) }}

select
    cast(item ->> '$.date' as date) as day,
    cast(item ->> '$.contributionCount' as integer) as contributions
from days
