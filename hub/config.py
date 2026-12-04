import json,os,pathlib,re
from dataclasses import dataclass,replace
from urllib.parse import urlsplit

@dataclass(frozen=True)
class Settings:
    database_url:str
    keys_file:str
    bindings_file:str
    flags_file:str
    model_digest:str
    ollama_url:str='http://ollama:11434'
    model:str='llama3.2:1b'
    context_tokens:int=1024
    output_tokens:int=48
    lease_seconds:int=30

    @classmethod
    def environment(cls):
        data={k:os.environ['HUB_'+k.upper()] for k in ['keys_file','bindings_file','flags_file','model_digest']}
        data['database_url']=os.environ.get('HUB_DATABASE_URL') or pathlib.Path(os.environ['HUB_DATABASE_URL_FILE']).read_text().strip()
        return cls(**data,ollama_url=os.getenv('HUB_OLLAMA_URL','http://ollama:11434'),model=os.getenv('HUB_MODEL','llama3.2:1b'))

    def validate(self):
        u=urlsplit(self.ollama_url)
        if u.scheme!='http' or u.hostname not in {'ollama','raga-ollama','127.0.0.1','localhost'} or u.port!=11434 or u.username or u.password or u.query or u.fragment or u.path not in {'','/'}:
            raise ValueError('Only the fixed local Ollama endpoint is supported')
        from hub.openrouter import MODELS
        if self.model not in {'llama3.2:1b','llama3.2:3b','gemma4:e4b',*MODELS} or not re.fullmatch(r'sha256:[0-9a-f]{64}',self.model_digest):raise ValueError('A pinned admitted model is required')
        if self.external:
            from hub.openrouter import enabled,PINS
            if not enabled() or self.model_digest!=PINS.get(self.model):raise ValueError('External model not admitted')
        if self.context_tokens!=1024 or self.output_tokens!=48 or self.lease_seconds!=30:raise ValueError('Unadmitted capacity profile')
        if not self.database_url.startswith(('sqlite:','postgresql+psycopg:','postgresql+psycopg2:')):raise ValueError('Unsupported database')

    def enabled(self):
        try:
            data=json.loads(pathlib.Path(self.flags_file).read_text(encoding='utf-8'))
            return isinstance(data,dict) and set(data)=={'enabled'} and data['enabled'] is True
        except (OSError,ValueError):return False

    def mapping(self):
        data=json.loads(pathlib.Path(self.bindings_file).read_text(encoding='utf-8'))
        if not isinstance(data,dict):raise ValueError('Invalid bindings')
        return data

    def keys(self):
        data=json.loads(pathlib.Path(self.keys_file).read_text(encoding='utf-8'))
        if not data or any(k not in {'signal','voronka'} or not isinstance(v,str) or len(v)<32 for k,v in data.items()):raise ValueError('Dedicated bridge keys required')
        return data

    def scope_grants(self,scope,workspace):
        file=os.getenv('HUB_SCOPE_ALIASES_FILE')
        if not file:return (scope,)
        groups=json.loads(pathlib.Path(file).read_text(encoding='utf-8'))
        matches=[g for g in groups if scope in g]
        if len(matches)>1:raise ValueError('Ambiguous scope alias')
        aliases=matches[0] if matches else [scope]
        for alias in aliases:
            host,source=alias.split(':',1)
            if self.mapping().get(host,{}).get(source)!=workspace:raise ValueError('Cross-workspace alias forbidden')
        return tuple(sorted(set(aliases)))

    def admitted_models(self):
        path=os.getenv('HUB_MODEL_CATALOG_FILE')
        if not path:data={self.model:self.model_digest}
        else:data=json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        if not isinstance(data,dict) or not data or set(data)-({'llama3.2:1b','llama3.2:3b'} if path else {self.model}):
            raise ValueError('Invalid local model catalog')
        if any(not isinstance(v,str) or not re.fullmatch(r'sha256:[0-9a-f]{64}',v) for v in data.values()):
            raise ValueError('Invalid pinned digest')
        from hub.openrouter import enabled,PINS
        if enabled():data={**data,**PINS}
        return data

    @property
    def external(self):
        from hub.openrouter import MODELS
        return self.model in MODELS

    def for_model(self,name):
        digest=self.admitted_models().get(name)
        if not digest:raise ValueError('Model not admitted')
        route=replace(self,model=name,model_digest=digest);route.validate()
        return route
