"""Role-scoped internal API client. Never change global settings between concurrent calls."""
from .understanding import build_request,load_config
from .contracts import decode,require
import json,time,requests

def ask(model,prompt,timeout,events,role):
    start=time.monotonic()
    event=dict(stage=role,model=model)
    events.append(event)
    try:
        req=build_request(dict(load_config(),ANNUITY_MODEL=model),prompt)
        body=json.loads(req.body)
        body.update(temperature=0,thinking={'type':'disabled'},response_format={'type':'json_object'})
        req.prepare_body(None,None,json=body)
        with requests.Session() as client:
            client.trust_env=False
            r=client.send(req,timeout=(min(3,timeout),timeout),allow_redirects=False,verify=True)
        event['http']=r.status_code
        r.raise_for_status()
        data=r.json()
        usage=data.get('usage') or {}
        event.update(tokens=usage.get('total_tokens'),input_tokens=usage.get('prompt_tokens'),output_tokens=usage.get('completion_tokens'))
        raw=data['choices'][0]['message']['content']
        require(type(raw)==str,'reply')
        return decode(raw)
    except Exception as e:
        event['error']=type(e).__name__
        raise
    finally:
        event['ms']=round((time.monotonic()-start)*1000)
