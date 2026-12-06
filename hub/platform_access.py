from fastapi import APIRouter,HTTPException,Request
from hub.platform_admin import verified_platform_command
from hub.platform_policy import read_policy,mode
router=APIRouter()


@router.post('/internal/platform-access')
async def apply_platform_access(request:Request):
    command,_=await verified_platform_command(request,'ai_hub',read_policy)
    if mode()!='enforce' or not request.app.state.settings.enabled():raise HTTPException(503,'policy_not_enforced')
    if command['enabled'] and command['projects'] is not None:
        import json,os
        try:
            mapping=json.loads(os.getenv('PLATFORM_HUB_SCOPE_PROJECT_MAP_JSON','{}'))
            if not isinstance(mapping,dict):raise ValueError()
            native=request.app.state.settings.mapping()
            ready=any(isinstance(project,str) and project in command['projects'] and ':' in scope and scope.split(':',1)[1] in native.get(scope.split(':',1)[0],{}) for scope,project in mapping.items())
        except (ValueError,TypeError):raise HTTPException(503,'hub_project_mapping_invalid') from None
        if not ready:raise HTTPException(409,'hub_project_mapping_missing')
    # Hub identity/capability authorization is evaluated on each signed host request.
    # There is no second mutable user-role database and no memory ID is changed.
    return {'applied':True,'service':'ai_hub','revision':command['assignmentRevision'],'platformPolicyMode':'enforce','identityProtocol':'hub-bridge-oidc-v1'}
