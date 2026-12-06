"""Intersect configured memory aliases with the user's explicit CRM project scope."""
import json,os
from fastapi import HTTPException

def project_grants(policy,scope,grants):
    if not policy or policy['projects'] is None:return grants
    try:
        mapping=json.loads(os.getenv('PLATFORM_HUB_SCOPE_PROJECT_MAP_JSON','{}'))
        if not isinstance(mapping,dict):raise ValueError()
    except (ValueError,TypeError):raise HTTPException(503,'hub_project_mapping_invalid') from None
    allowed=tuple(g for g in grants if isinstance(mapping.get(g),str) and mapping[g] in policy['projects'])
    if scope not in allowed:raise HTTPException(403,'hub_project_not_allowed')
    return allowed
