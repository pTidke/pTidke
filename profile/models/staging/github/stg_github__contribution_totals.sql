select
    cast(
        json ->> '$.data.user.contributionsCollection.contributionCalendar.totalContributions' as integer
    ) as contributions_12mo
from {{ source('github', 'contributions') }}
