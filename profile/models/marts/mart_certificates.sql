-- Certificates grouped by issuer; issuers stay in the order the portfolio first lists them.
with certificates as (
    select *, min(position) over (partition by issuer) as issuer_first_seen
    from {{ ref('stg_portfolio__certificates') }}
)

select
    cast(dense_rank() over (order by issuer_first_seen) as integer) as issuer_position,
    issuer,
    cast(row_number() over (partition by issuer order by position) as integer) as position,
    regexp_replace(title, '^Academy Accreditation - ', '') as title,
    href
from certificates
