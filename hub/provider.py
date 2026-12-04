import json
import httpx

def payload_bytes(settings,messages):
    if settings.external:
        from hub.openrouter import wire
        return json.dumps(wire(settings,messages),ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    data={'model':settings.model,'messages':messages,'stream':False,'keep_alive':'30s','options':{'num_ctx':settings.context_tokens,'num_predict':settings.output_tokens,'num_thread':1,'num_gpu':0,'temperature':0,'seed':42}}
    if settings.model=='gemma4:e4b':
        data['think']=False
        data['keep_alive']=0
    if settings.model=='llama3.2:3b':data['keep_alive']=0
    return json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()

class Ollama:
    def __init__(self,settings):self.settings=settings
    async def chat(self,messages):
        s=self.settings
        if s.external:
            from hub.openrouter import OpenRouter
            return await OpenRouter(s).chat(messages)
        async with httpx.AsyncClient(base_url=s.ollama_url,trust_env=False,follow_redirects=False,timeout=httpx.Timeout(45,connect=3,pool=3,write=5)) as client:
            tags=await client.get('/api/tags');tags.raise_for_status()
            if not any(x.get('name')==s.model and str(x.get('digest','')).removeprefix('sha256:')==s.model_digest.removeprefix('sha256:') for x in tags.json().get('models',[])):raise ValueError('model_not_admitted')
            async with client.stream('POST','/api/chat',content=payload_bytes(s,messages),headers={'content-type':'application/json'}) as response:
                response.raise_for_status();body=bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body)>32768:raise ValueError('provider_response_limit')
            data=json.loads(body)
            if data.get('done') is not True or data.get('message',{}).get('tool_calls'):raise ValueError('unsupported_model_output')
            text=data.get('message',{}).get('content')
            if not isinstance(text,str) or len(text)>4000:raise ValueError('invalid_model_output')
            if any(marker in text.lower() for marker in ['<think>','<|channel>thought','<|channel>analysis']):raise ValueError('unsupported_reasoning_output')
            usage={k:data[k] for k in ['prompt_eval_count','eval_count'] if isinstance(data.get(k),int) and 0<=data[k]<=100000}
            return text,usage
