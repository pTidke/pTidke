-- Fields that only some items carry, and that the page draws from. If no item at all has one,
-- it was renamed or dropped in the portfolio, and the page would go out without that content.
{{ portfolio_fields_missing({
    'projects': ['metrics', 'stack', 'links'],
    'experience': ['client'],
    'skills': ['tools'],
    'certificates': ['href'],
}) }}
