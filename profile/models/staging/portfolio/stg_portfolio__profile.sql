select
    json ->> '$.profile.name' as name,
    json ->> '$.profile.title' as title,
    json ->> '$.readme.tagline' as tagline,
    cast(json ->> '$.profile.openToWork' as boolean) as open_to_work,
    json ->> '$.profile.email' as email,
    json ->> '$.profile.github' as github,
    json ->> '$.profile.linkedin' as linkedin,
    json ->> '$.site_url' as site_url,
    json ->> '$.resume_url' as resume_url
from {{ source('portfolio', 'content') }}
