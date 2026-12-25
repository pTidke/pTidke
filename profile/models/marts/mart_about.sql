with profile as (
    select *, rtrim(site_url, '/') as site_root from {{ ref('stg_portfolio__profile') }}
)

select
    name,
    title,
    tagline,
    open_to_work,
    site_root as site_url,
    case
        when resume_url like 'http%' then resume_url
        else site_root || '/' || ltrim(resume_url, '/')
    end as resume_url,
    email,
    'https://' || regexp_replace(linkedin, '^https?://', '') as linkedin_url,
    'https://' || regexp_replace(github, '^https?://', '') as github_url
from profile
