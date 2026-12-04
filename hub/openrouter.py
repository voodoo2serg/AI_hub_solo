"""One opt-in, free-only external route. Keys and endpoints are server owned."""
import hashlib
import json
import os
from decimal import Decimal,InvalidOperation
from pathlib import Path
import httpx

MODEL='google/gemma-4-31b-it:free'
CANONICAL='google/gemma-4-31b-it-20260402'
MODELS={MODEL:CANONICAL,'nvidia/nemotron-3.5-lightning:free':'nvidia/nemotron-3.5-lightning-20260807'}
POLICIES={name:{'model':name,'canonical_slug':slug,'free_only':True,'fallbacks':False,'data_collection':'deny_unless_operator_opt_in','reasoning':False,'version':2} for name,slug in MODELS.items()}
PINS={name:'sha256:'+hashlib.sha256(json.dumps(policy,sort_keys=True,separators=(',',':')).encode()).hexdigest() for name,policy in POLICIES.items()}
POLICY=POLICIES[MODEL]
PIN=PINS[MODEL]

def provider_data_policy():
    # A key or model selection alone never relaxes privacy. The operator must
    # explicitly approve provider retention/training for these two free models.
    # The file is provisioned separately after approval; missing/invalid = deny.
    try:
        value=json.loads(Path(os.environ['HUB_OPENROUTER_DATA_POLICY_FILE']).read_text())
        if isinstance(value,dict) and set(value)=={'allow_provider_retention_and_training','models'} and value['allow_provider_retention_and_training'] is True and value['models']==sorted(MODELS):
            return 'allow'
    except (OSError,ValueError,TypeError,KeyError):pass
    return 'deny'

class CostUnverified(ValueError):
    def __init__(self,cost=None):
        super().__init__('provider_cost_unverified');self.cost=cost

def key():
    value=Path(os.environ['HUB_OPENROUTER_KEY_FILE']).read_text().strip()
    if not value.startswith('sk-or-v1-') or not 40<=len(value)<=180:raise ValueError('invalid_provider_credentials')
    return value

def enabled():
    try:
        value=json.loads(Path(os.environ['HUB_OPENROUTER_FLAGS_FILE']).read_text())
        if value!={'enabled':True}:return False
        key();endpoint();return True
    except (OSError,ValueError,TypeError,KeyError):return False

def endpoint():
    value=os.getenv('HUB_OPENROUTER_URL','https://openrouter.ai/api/v1')
    if value not in {'https://openrouter.ai/api/v1','http://openrouter-egress:8080/api/v1'}:raise ValueError('invalid_provider_endpoint')
    return value

def wire(settings,messages):
    model=getattr(settings,'model',MODEL)
    if model not in MODELS:raise ValueError('model_not_admitted')
    return {'model':model,'messages':messages,'stream':False,'max_tokens':settings.output_tokens,'temperature':0,'reasoning':{'enabled':False,'exclude':True},'provider':{'allow_fallbacks':False,'require_parameters':True,'data_collection':provider_data_policy(),'max_price':{'prompt':0,'completion':0,'request':0}}}

def zero(value):
    if isinstance(value,bool) or not isinstance(value,(str,int,float)):return False
    try:
        amount=Decimal(str(value));return amount.is_finite() and amount==0
    except InvalidOperation:return False

async def bounded(client,method,path,**kwargs):
    async with client.stream(method,path,**kwargs) as response:
        response.raise_for_status();body=bytearray()
        limit=4*1024*1024 if path=='/models' else 32768
        async for part in response.aiter_bytes():
            body.extend(part)
            if len(body)>limit:raise ValueError('provider_response_limit')
    value=json.loads(body)
    if not isinstance(value,dict):raise ValueError('invalid_provider_response')
    return value

async def manifest(client,model=MODEL):
    if model not in MODELS:raise ValueError('model_not_admitted')
    result=await bounded(client,'GET','/models')
    row=next((x for x in result.get('data',[]) if x.get('id')==model),None)
    if not row or row.get('canonical_slug')!=MODELS[model]:raise ValueError('model_not_admitted')
    pricing=row.get('pricing')
    if not isinstance(pricing,dict) or not {'prompt','completion'}<=set(pricing) or not all(zero(v) for v in pricing.values()):raise ValueError('nonzero_or_unknown_price')
    return True

def client():
    return httpx.AsyncClient(base_url=endpoint(),trust_env=False,follow_redirects=False,timeout=httpx.Timeout(45,connect=3,pool=3,write=5))

async def check(settings):
    if not enabled() or settings.model_digest!=PINS.get(settings.model):raise ValueError('model_not_admitted')
    async with client() as c:return await manifest(c,settings.model)

class OpenRouter:
    def __init__(self,settings):self.settings=settings
    async def chat(self,messages):
        s=self.settings
        if not enabled() or s.model_digest!=PINS.get(s.model):raise ValueError('model_not_admitted')
        async with client() as c:
            await manifest(c,s.model)
            try:
                body=json.dumps(wire(s,messages),ensure_ascii=False,separators=(',',':')).encode()
                headers={'Authorization':'Bearer '+key(),'Content-Type':'application/json'}
                if getattr(s,'production_scope',None):
                    from hub.working_mode import sign
                    headers['X-Hub-Working-Grant']=sign(key(),s.production_scope,s.production_workspace,body)
                result=await bounded(c,'POST','/chat/completions',content=body,headers=headers)
            except httpx.HTTPStatusError as error:
                if error.response.status_code in {400,401,402,403,404,413,422,429}:raise ValueError('provider_request_rejected') from None
                raise CostUnverified() from None
            except (httpx.HTTPError,ValueError):raise CostUnverified() from None
        usage=result.get('usage',{})
        if not isinstance(usage,dict) or not zero(usage.get('cost')):
            cost=usage.get('cost') if isinstance(usage,dict) else None
            try:cost=str(Decimal(str(cost))) if Decimal(str(cost)).is_finite() else None
            except (InvalidOperation,ValueError):cost=None
            raise CostUnverified(cost)
        choices=result.get('choices')
        if not isinstance(choices,list) or len(choices)!=1:raise ValueError('invalid_model_output')
        choice=choices[0];message=choice.get('message',{});answer=message.get('content')
        if choice.get('finish_reason') not in {'stop','length'} or message.get('tool_calls') or not isinstance(answer,str) or not answer.strip() or len(answer)>4000:raise ValueError('invalid_model_output')
        if any(m in answer.lower() for m in ['<think>','<|channel>thought','<|channel>analysis']):raise ValueError('unsupported_reasoning_output')
        safe={k:usage[k] for k in ['prompt_tokens','completion_tokens'] if type(usage.get(k)) is int and 0<=usage[k]<=100000}
        return answer,{**safe,'provider_cost_usd':'0','provider':'openrouter'}
