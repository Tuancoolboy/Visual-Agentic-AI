"""Một hàm dựng chung: tools → Research/Visual agents → LangGraph."""
import asyncio
import base64
import inspect
import json
import re
import time
from contextlib import nullcontext
from langgraph.graph import StateGraph, START, END
from app.schemas import (GraphState,RouteDecision,VisualInput,VisualResult,ResearchInput,ResearchResult,ResearchDraft,AnalysisResult,ResultMeta,ToolError)
from app.guardrails import GuardrailViolation, check_data, check_text
from app.image_safety import private_image_call
from app.observability import DISABLED
from app.prompting import prompt_messages
from app.tools import build_tools, tool_context


def build_workflow(settings, resources):
    """Nhiệm vụ: dựng hai agent và graph một lần.
    Input: settings và client/model/image store đã khởi tạo.
    Output: CompiledStateGraph dùng state mới cho mỗi request.
    """
    # 1. TOOLS — toàn bộ BaseTool nằm trong tools.py
    telemetry=resources.telemetry or DISABLED
    groups=build_tools(settings,resources)
    tools={tool.name:tool for group in groups.values() for tool in group}

    async def parse_model(schema, model, prompt_name, data, *, image=None):
        """Nhiệm vụ: gọi structured output. Input: schema/model/prompt/data. Output: Pydantic object."""
        check_data(data,direction='input')
        if resources.openai is None: raise RuntimeError('OPENAI_NOT_CONFIGURED')
        messages=prompt_messages(prompt_name,data)
        if image is not None:
            await resources.images.screen_image(image)
            messages[-1]['content']=[
                {'type':'text','text':json.dumps(data,ensure_ascii=False)},
                {'type':'image_url','image_url':{'url':f'data:{image.mime};base64,{base64.b64encode(image.path.read_bytes()).decode("ascii")}', 'detail':'auto'}},
            ]
        with telemetry.observation('generate-'+prompt_name,as_type='generation',model=model,input=data,metadata={'few_shot_examples':3}) as observation:
            with private_image_call() if image is not None else nullcontext():
                async with asyncio.timeout(settings.tool_timeout_seconds):
                    response=await resources.openai.beta.chat.completions.parse(model=model,response_format=schema,messages=messages)
            observation.generation(None,response)
            parsed=response.choices[0].message.parsed
            if parsed is None: raise ValueError('model refusal')
            check_data(parsed)
            observation.output(parsed)
            return parsed

    # 2. AGENTS — hai hàm chuyên trách, tool list được giới hạn theo nhóm
    async def run_visual(input, run_id):
        """Nhiệm vụ: chạy Visual Agent. Input: VisualInput. Output: VisualResult và danh sách lỗi."""
        result=VisualResult(image_width=input.image_ref.width,image_height=input.image_ref.height)
        resources.partial_results.setdefault(run_id,{})['visual_result']=result
        issues=[]
        for task in input.tasks:
            name='count_objects' if task=='count' else 'describe_image'
            if task=='count' and input.attribute_filter:
                result.status='unsupported'
                result.limitations.append('MVP chưa đếm theo thuộc tính hoặc vị trí; số đếm lớp chung sẽ không trả lời chính xác yêu cầu này.')
                continue
            args={'image_id':input.image_ref.id}
            if task=='count': args.update(target_class=input.target_class,confidence=settings.yolo_confidence,iou=settings.yolo_iou)
            else: args.update(question=input.question,language=input.language)
            output=await tools[name].ainvoke(args)
            result.tools_used.append(name)
            if output.status=='ok':
                if task=='count': result.detection=output.data
                else:
                    result.description=output.data
                    result.limitations.extend(output.data.uncertainties)
            else:
                if output.error:
                    issues.append(output.error)
                    result.limitations.append(output.error.message)
        if issues:
            useful=result.description is not None or result.detection is not None
            result.status='partial' if useful else 'unsupported' if all(e.code=='UNSUPPORTED_CLASS' for e in issues) else 'error'
        return result,issues

    async def run_research(input, run_id):
        """Nhiệm vụ: chạy Research Agent. Input: ResearchInput. Output: ResearchResult và lỗi nguồn/model."""
        result=ResearchResult()
        resources.partial_results.setdefault(run_id,{})['research_result']=result
        issues=[]
        query=input.query.strip()
        visual=input.visual_context
        if visual and visual.description:
            if visual.description.uncertainties:
                result.limitations.append('Khái niệm suy ra từ ảnh chưa chắc chắn; tài liệu dưới đây cần được đối chiếu.')
            if not query and visual.description.topics: query=' '.join(visual.description.topics[:2])
        if not query and visual and visual.detection and visual.detection.counting:
            query=' '.join(visual.detection.counting.keys())
        if not query:
            result.status='empty'
            result.limitations.append('Chưa xác định được chủ đề từ ảnh. Hãy ghi rõ tên khái niệm cần tìm.')
            return result,issues
        check_text(query)
        result.queries.append(query)
        for provider in input.sources:
            name='search_arxiv' if provider=='arxiv' else 'search_wikipedia'
            args={'query':query,'limit':settings.arxiv_top_k if provider=='arxiv' else settings.wikipedia_top_k}
            if provider=='arxiv': args['sort']='submitted_date' if re.search(r'latest|mới nhất',input.question,re.I) else 'relevance'
            else: args['language']=input.language
            output=await tools[name].ainvoke(args)
            if output.status=='empty' and provider=='wikipedia' and input.language=='vi':
                args['language']='en'
                output=await tools[name].ainvoke(args)
            if output.error: issues.append(output.error)
            if output.data:
                for source in output.data:
                    try:
                        check_data(source)
                    except GuardrailViolation:
                        issues.append(ToolError(code='GUARDRAIL_SOURCE_BLOCKED',component='guardrails',message='Đã loại bỏ nguồn có dữ liệu cá nhân hoặc chỉ dẫn không an toàn.' if input.language=='vi' else 'A source containing personal data or unsafe instructions was excluded.',retryable=False))
                    else:
                        result.sources.append(source)
                result.sources=list({source.url:source for source in result.sources}.values())
                for i,source in enumerate(result.sources,1): source.id=f'S{i}'
        unique={source.url:source for source in result.sources}
        result.sources=list(unique.values())
        for i,source in enumerate(result.sources,1): source.id=f'S{i}'
        if not result.sources:
            result.status='error' if issues else 'empty'
            result.summary='Không tìm thấy nguồn phù hợp với truy vấn.' if input.language=='vi' else 'No relevant sources found.'
            return result,issues
        try:
            draft=await parse_model(ResearchDraft,settings.research_model,'research',{'question':input.question,'language':input.language,'sources':[s.model_dump() for s in result.sources]})
            valid={s.id for s in result.sources}
            for claim in draft.claims:
                if claim.source_ids and all(s in valid for s in claim.source_ids):
                    claim.text=re.sub(r'\[S\d+\]','',claim.text).strip()
                    result.claims.append(claim)
            result.limitations.extend(draft.limitations)
            result.summary='\n\n'.join(c.text+' '+''.join(f'[{sid}]' for sid in c.source_ids) for c in result.claims)
            if not result.summary: raise ValueError('no supported claims')
        except GuardrailViolation:
            raise
        except Exception:
            result.summary='\n\n'.join(f'{s.title}: {s.excerpt[:700]} [{s.id}]' for s in result.sources)
            result.limitations.append('Đang hiển thị trích đoạn nguồn; chưa có phần tổng hợp bằng AI.')
            issues.append(ToolError(code='RESEARCH_SUMMARY_UNAVAILABLE',component='research',message='Không tổng hợp được qua OpenAI; các nguồn đã tìm thấy vẫn được giữ lại.',retryable=True))
        result.status='partial' if issues else 'ok'
        return result,issues

    # 3. NODES — mỗi hàm một nhiệm vụ, input/output qua GraphState
    async def route_request(state):
        """Nhiệm vụ: chọn agent tự động. Input: GraphState. Output: RouteDecision."""
        request=state['request']
        check_text(request.question)
        route=RouteDecision.model_validate(await parse_model(
            RouteDecision,settings.router_model,'route',
            {'question':request.question,'has_image':state.get('image_ref') is not None,'language':request.language},
            image=state.get('image_ref')))
        # Normalize the model's declared intent, never infer a task from text.
        if route.intent in {'out_of_scope','clarify'}:
            return route.model_copy(update={'needs_visual':False,'needs_research':False,'visual_tasks':[]})
        if route.intent=='research':
            if route.needs_visual or not route.needs_research or route.visual_tasks:
                raise ValueError('inconsistent research decision')
            return route
        if not route.needs_visual or route.needs_research!=(route.intent=='combined'):
            raise ValueError('inconsistent visual decision')
        if not route.visual_tasks: raise ValueError('missing visual task')
        required='count' if route.intent=='count' else 'describe' if route.intent=='describe' else None
        if required and required not in route.visual_tasks: raise ValueError('inconsistent visual task')
        if route.intent=='describe' and 'count' in route.visual_tasks: raise ValueError('inconsistent count task')
        return route

    async def route_node(state):
        """Nhiệm vụ: ghi route. Input: state. Output: partial state chứa route."""
        try:
            return {'route':await route_request(state)}
        except GuardrailViolation:
            raise
        except Exception:
            message=('Dạ, hiện chưa thể xác định cách xử lý yêu cầu. Bạn vui lòng thử lại sau.'
                if state['request'].language=='vi' else
                'I could not determine how to handle this request. Please try again shortly.')
            error=ToolError(code='ROUTER_UNAVAILABLE',component='router',message=message,retryable=True)
            return {'result':AnalysisResult(run_id=state['run_id'],status='failed',answer=message,errors=[error])}

    def next_after_route(state):
        """Nhiệm vụ: chọn nhánh. Input: state đã route. Output: tên node tiếp theo."""
        if state.get('result') is not None: return 'finalize'
        if state['route'].intent=='out_of_scope': return 'scope_notice'
        if state['route'].intent=='clarify': return 'clarify'
        if state['route'].needs_visual and not state.get('image_ref'): return 'needs_input'
        return 'visual_agent' if state['route'].needs_visual else 'research_agent'

    async def visual_node(state):
        """Nhiệm vụ: chuyển state sang Visual. Input: GraphState. Output: visual_result/issues."""
        route=state['route']
        with tool_context(state['run_id']):
            result,issues=await run_visual(VisualInput(question=state['request'].question,image_ref=state['image_ref'],tasks=route.visual_tasks,target_class=route.target_class,attribute_filter=route.attribute_filter,language=state['request'].language),state['run_id'])
        return {'visual_result':result,'issues':state.get('issues',[])+issues}

    def next_after_visual(state):
        """Nhiệm vụ: quyết định nghiên cứu tiếp. Input: state có visual. Output: tên node."""
        return 'research_agent' if state['route'].needs_research else 'synthesize'

    async def research_node(state):
        """Nhiệm vụ: chuyển state sang Research. Input: GraphState. Output: research_result/issues."""
        req=state['request']
        result,issues=await run_research(ResearchInput(question=req.question,query=state['route'].research_query or (req.question if not state['route'].needs_visual else ''),visual_context=state.get('visual_result'),sources=req.sources,language=req.language),state['run_id'])
        return {'research_result':result,'issues':state.get('issues',[])+issues}

    async def synthesize_result(state):
        """Nhiệm vụ: ghép câu trả lời và citation an toàn. Input: state kết quả. Output: AnalysisResult."""
        visual=state.get('visual_result'); research=state.get('research_result')
        vi=state['request'].language=='vi'
        sections,warnings,agents=[],[],[]
        if visual:
            agents.append('visual_agent'); warnings.extend(visual.limitations)
            if visual.detection:
                d=visual.detection
                counts={d.target_class:d.target_count} if d.target_class else d.counting
                detail=', '.join(f'{label}: {n}' for label,n in counts.items())
                sections.append(('Kết quả phát hiện' if vi else 'Detection result')+f' ({d.confidence_threshold:.2f}): '+(detail or ('không có detection đạt ngưỡng' if vi else 'no detections above threshold'))+'.')
            if visual.description: sections.append(visual.description.description)
        if research:
            agents.append('research_agent'); sections.append(research.summary); warnings.extend(research.limitations)
        issues=state.get('issues',[])
        warnings.extend(e.message for e in issues)
        useful=bool(visual and (visual.description or visual.detection) or research and research.sources)
        status='partial' if warnings and useful else 'failed' if issues and not useful else 'needs_input' if visual and visual.status=='unsupported' and not useful else 'completed'
        return AnalysisResult(run_id=state['run_id'],status=status,answer='\n\n'.join(filter(None,sections)) or ('Chưa có kết quả. Xem thông báo bên dưới để bổ sung dữ liệu hoặc cấu hình.' if vi else 'No result yet. Check the details below.'),visual=visual,research=research,warnings=list(dict.fromkeys(warnings)),errors=issues,meta=ResultMeta(duration_ms=int((time.monotonic()-state['started'])*1000),agents_used=agents))

    async def synthesize_node(state):
        """Nhiệm vụ: lưu kết quả tổng hợp. Input: state. Output: partial state result."""
        return {'result':await synthesize_result(state)}

    def needs_input_node(state):
        """Nhiệm vụ: yêu cầu ảnh còn thiếu. Input: state. Output: kết quả needs_input."""
        return {'result':AnalysisResult(run_id=state['run_id'],status='needs_input',answer='Vui lòng đính kèm ảnh để phân tích yêu cầu này.' if state['request'].language=='vi' else 'Please attach an image for this request.')}

    def clarify_node(state):
        message=state['route'].clarification.strip() or (
            'Bạn muốn tìm hiểu chủ đề nào hoặc cần phân tích điều gì trong ảnh?'
            if state['request'].language=='vi' else
            'What topic would you like to research, or what should I examine in the image?')
        return {'result':AnalysisResult(run_id=state['run_id'],status='needs_input',answer=message)}

    def scope_notice_node(state):
        """Explain the app's scope without searching or generating an unrelated answer."""
        answer=('Dạ, tôi là chatbot AI hỗ trợ hai nhiệm vụ chính:\n'
            '1. Tìm kiếm paper, tài liệu nghiên cứu và thông tin khoa học bằng các công cụ tìm kiếm.\n'
            '2. Phân tích hình ảnh: mô tả nội dung ảnh bằng mô hình AI, nhận diện và đếm các loại vật thể được hỗ trợ bằng mô hình YOLO.\n\n'
            'Hiện tôi chỉ hỗ trợ hai nhóm nhiệm vụ trên. Bạn có thể gửi chủ đề cần tìm hiểu '
            'hoặc tải ảnh lên kèm câu hỏi; tôi rất sẵn lòng hỗ trợ bạn.'
            if state['request'].language=='vi' else
            'Hello! I am an AI chatbot that supports two main tasks:\n'
            '1. Finding papers, research materials, and scientific information using search tools.\n'
            '2. Analyzing images: describing image content with an AI model, and detecting and counting supported object classes with YOLO.\n\n'
            'I currently support only these two task groups. Please share a research topic '
            'or upload an image with your question; I would be happy to help.')
        return {'result':AnalysisResult(run_id=state['run_id'],status='needs_input',answer=answer)}

    def finalize_node(state):
        """Nhiệm vụ: chốt metadata. Input: state. Output: result có thời gian xử lý."""
        result=state['result']
        result.meta.duration_ms=int((time.monotonic()-state['started'])*1000)
        check_data(result)
        return {'result':result}

    def observed_node(name,fn):
        async def execute(state):
            with telemetry.observation(name.replace('_','-'),as_type='agent' if name in {'visual_agent','research_agent'} else 'chain'):
                output=fn(state)
                return await output if inspect.isawaitable(output) else output
        return execute

    # 4. GRAPH — có điều kiện, tuần tự, không gọi lại agent vô hạn
    graph=StateGraph(GraphState)
    for name,fn in [('route',route_node),('visual_agent',visual_node),('research_agent',research_node),('synthesize',synthesize_node),('needs_input',needs_input_node),('scope_notice',scope_notice_node),('clarify',clarify_node),('finalize',finalize_node)]: graph.add_node(name,observed_node(name,fn))
    graph.add_edge(START,'route')
    graph.add_conditional_edges('route',next_after_route,['needs_input','scope_notice','clarify','visual_agent','research_agent','finalize'])
    graph.add_conditional_edges('visual_agent',next_after_visual,['research_agent','synthesize'])
    graph.add_edge('research_agent','synthesize')
    graph.add_edge('synthesize','finalize')
    graph.add_edge('needs_input','finalize')
    graph.add_edge('scope_notice','finalize')
    graph.add_edge('clarify','finalize')
    graph.add_edge('finalize',END)
    # 5. COMPILE — dùng lại cho mọi run với state riêng
    return graph.compile()
