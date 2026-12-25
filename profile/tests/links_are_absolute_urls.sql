-- Every address the README links to starts with https://, so no link can turn into a path inside the repo.
select 'mart_projects.link_url' as field, link_url as url from {{ ref('mart_projects') }} where link_url not like 'https://%'
union all
select 'mart_certificates.href', href from {{ ref('mart_certificates') }} where href is not null and href not like 'https://%'
union all
select 'mart_about.site_url', site_url from {{ ref('mart_about') }} where site_url not like 'https://%'
union all
select 'mart_about.resume_url', resume_url from {{ ref('mart_about') }} where resume_url not like 'https://%'
