"""Optional Langfuse traces and deterministic evaluations, with guarded content capture."""
from contextlib import contextmanager
import hashlib
from pydantic import BaseModel
from app.guardrails import GuardrailViolation, check_data


def _safe_content(value):
    if isinstance(value, BaseModel): value=value.model_dump(mode='json')
    if isinstance(value, dict): value={key:_safe_content(item) for key,item in value.items() if key not in {'image_url','image_ref','path'}}
    elif isinstance(value, (list,tuple)): value=[_safe_content(item) for item in value]
    elif isinstance(value,str) and ('data:image/' in value or 'base64,' in value): value='[image omitted]'
    try: check_data(value)
    except GuardrailViolation: return '[content omitted by guardrails]'
    return value


class Observation:
    def __init__(self, span=None, capture_content=False):
        self.span=span
        self.capture_content=capture_content

    def update(self, **kwargs):
        if self.span is None: return
        try: self.span.update(**{key:_safe_content(value) for key,value in kwargs.items()})
        except Exception: pass

    def output(self, value):
        if self.capture_content: self.update(output=value)

    def generation(self, parsed, response):
        usage=getattr(response,'usage',None)
        if usage is not None:
            counts={name:getattr(usage,attribute,None) for name,attribute in [('input','prompt_tokens'),('output','completion_tokens'),('total','total_tokens')]}
            self.update(usage_details={name:count for name,count in counts.items() if isinstance(count,int) and count>=0})
        self.output(parsed)


class Telemetry:
    def __init__(self, client=None, *, capture_content=False):
        self.client=client
        self.capture_content=capture_content

    @property
    def enabled(self): return self.client is not None

    @classmethod
    def from_settings(cls, settings):
        if not settings.langfuse_enabled or not settings.langfuse_public_key or not settings.langfuse_secret_key:
            return cls()
        try:
            from langfuse import Langfuse
            client=Langfuse(public_key=settings.langfuse_public_key,secret_key=settings.langfuse_secret_key,base_url=settings.langfuse_base_url,environment=settings.langfuse_environment,timeout=5,flush_interval=1,debug=False)
            return cls(client,capture_content=settings.langfuse_capture_content)
        except Exception:
            return cls()

    def trace_id(self, run_id):
        return hashlib.sha256(run_id.encode()).hexdigest()[:32]

    @contextmanager
    def observation(self,name,*,as_type='span',run_id=None,input=None,model=None,metadata=None):
        context=None
        observation=Observation()
        if self.client is not None:
            options={'name':name,'as_type':as_type}
            if model is not None: options['model']=_safe_content(model)
            if metadata is not None: options['metadata']=_safe_content(metadata)
            if run_id is not None: options['trace_context']={'trace_id':self.trace_id(run_id)}
            if self.capture_content and input is not None: options['input']=_safe_content(input)
            try:
                context=self.client.start_as_current_observation(**options)
                observation=Observation(context.__enter__(),self.capture_content)
            except Exception:
                context=None
        try:
            yield observation
        except BaseException as exc:
            # Never pass provider exception messages or traceback locals to the exporter.
            observation.update(level='ERROR',status_message=type(exc).__name__)
            raise
        finally:
            if context is not None:
                try: context.__exit__(None,None,None)
                except Exception: pass

    def finish(self,snapshot,observation=None):
        if self.client is None: return
        result=snapshot.result
        codes=([snapshot.error.code] if snapshot.error else [])+([error.code for error in result.errors] if result else [])
        blocked=any(code.startswith('GUARDRAIL_') for code in codes)
        if observation is not None:
            observation.update(metadata={'run_id':snapshot.run_id,'status':snapshot.status,'error_codes':codes},level='ERROR' if snapshot.status=='failed' else 'DEFAULT')
            # The response has already passed RunStore's final output guard.
            if result is not None: observation.output({'answer':result.answer,'sources':[{'id':s.id,'title':s.title,'url':s.url} for s in result.research.sources] if result.research else []})
        scores=[('request_completed',int(snapshot.status=='completed'),'BOOLEAN'),('guardrail_triggered',int(blocked),'BOOLEAN')]
        if result and result.research:
            sources={source.id for source in result.research.sources}
            claims=result.research.claims
            scores.append(('source_count',len(sources),'NUMERIC'))
            if claims:
                valid=sum(bool(claim.source_ids) and all(source_id in sources for source_id in claim.source_ids) for claim in claims)
                scores.append(('citation_validity',valid/len(claims),'NUMERIC'))
        for name,value,data_type in scores:
            try: self.client.create_score(name=name,value=value,trace_id=self.trace_id(snapshot.run_id),data_type=data_type,comment='Deterministic application check; not an assessment of factual accuracy.')
            except Exception: pass

    def shutdown(self):
        if self.client is not None:
            try: self.client.shutdown()
            except Exception: pass


DISABLED=Telemetry()


def build_telemetry(settings):
    return Telemetry.from_settings(settings)
