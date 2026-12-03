import {useEffect,useRef,useState} from 'react';
import {Sparkles,BookOpen,Plus,Orbit,Image,ScanEye,AlertCircle,Workflow} from 'lucide-react';
import {InputForm} from './components/InputForm';
import {AgentPipeline} from './components/AgentPipeline';
import {ChatConversation} from './components/ChatConversation';
import {ApiError,AnalysisResult,RunSnapshot,Ready,DailyUsage,getUsage,getReady,getRun,submitRun} from './lib/api';

const examples=[{icon:BookOpen,title:'Khám phá kiến thức',text:'Giải thích Rotary Positional Embeddings và tìm bài báo liên quan.'},{icon:ScanEye,title:'Đếm vật thể',text:'Có bao nhiêu con chó trong ảnh?'},{icon:Image,title:'Tìm hiểu từ ảnh',text:'Mô tả nội dung và giải thích khái niệm trong ảnh này.'}];
export default function App(){
 const [view,setView]=useState<'chat'|'pipeline'>('chat');
 const [question,setQuestion]=useState('');const [busy,setBusy]=useState(false);const [result,setResult]=useState<AnalysisResult|null>(null);const [snapshot,setSnapshot]=useState<RunSnapshot|null>(null);const [error,setError]=useState('');const [ready,setReady]=useState<Ready|null>(null);
 const [usage,setUsage]=useState<DailyUsage|null>(null);
 const [submittedQuestion,setSubmittedQuestion]=useState('');
 const [submittedHasImage,setSubmittedHasImage]=useState(false);
 const [guardrail,setGuardrail]=useState(false);
 const [formVersion,setFormVersion]=useState(0);
 const controller=useRef<AbortController|null>(null);const mounted=useRef(true);
 useEffect(()=>{mounted.current=true;getReady().then(data=>{if(mounted.current)setReady(data);}).catch(()=>{});return()=>{mounted.current=false;controller.current?.abort();};},[]);
 useEffect(()=>{
  const refresh=()=>{getUsage().then(data=>{if(mounted.current)setUsage(data);}).catch(()=>{});};
  refresh();window.addEventListener('focus',refresh);
  const visible=()=>{if(document.visibilityState==='visible')refresh();};
  document.addEventListener('visibilitychange',visible);
  return()=>{window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',visible);};
 },[]);
 useEffect(()=>{
  if(!usage)return;
  let cancelled=false;
  let retryDelay=1000;
  let timer:ReturnType<typeof setTimeout>;
  const retry=()=>{timer=setTimeout(refresh,retryDelay);retryDelay=Math.min(60000,retryDelay*2);};
  async function refresh(){
   try{
    const next=await getUsage();
    if(cancelled||!mounted.current)return;
    setUsage(next);
    const delay=Date.parse(next.resets_at)-Date.now()+250;
    if(delay<=0){retry();return;}
    retryDelay=1000;
    timer=setTimeout(refresh,Math.min(86400000,Math.max(1000,delay)));
   }catch{if(!cancelled)retry();}
  }
  timer=setTimeout(refresh,Math.min(86400000,Math.max(1000,Date.parse(usage.resets_at)-Date.now()+250)));
  return()=>{cancelled=true;clearTimeout(timer);};
 },[usage?.resets_at]);
 /** Nhiệm vụ: submit và poll đến terminal. Input: FormData. Output: cập nhật UI hoặc lỗi. */
 async function analyze(form:FormData){
  controller.current?.abort();const abort=new AbortController();controller.current=abort;
  setSubmittedQuestion(String(form.get('question')||''));
  setSubmittedHasImage(form.has('image'));setGuardrail(false);
  setBusy(true);setError('');setResult(null);setSnapshot(null);
  try{
   const accepted=await submitRun(form,abort.signal);
   if(mounted.current&&accepted.usage)setUsage(accepted.usage);
   while(!abort.signal.aborted){
    const current=await getRun(accepted.run_id,abort.signal);
    if(!mounted.current)return;
    setSnapshot(current);
    if(!['queued','running'].includes(current.status)){
     setResult(current.result);if(current.error){setError(current.error.message);setGuardrail(!!current.error.code?.startsWith('GUARDRAIL_'));}break;
    }
    await new Promise<void>((resolve,reject)=>{const timer=setTimeout(resolve,1000);abort.signal.addEventListener('abort',()=>{clearTimeout(timer);reject(new DOMException('Aborted','AbortError'));},{once:true});});
   }
  }catch(err){if(mounted.current&&!abort.signal.aborted){setError(err instanceof Error?err.message:'Không kết nối được backend.');if(err instanceof ApiError&&err.usage)setUsage(err.usage);if(err instanceof ApiError&&err.code?.startsWith('GUARDRAIL_')){setGuardrail(true);setSubmittedQuestion('Yêu cầu đã bị chặn để bảo vệ dữ liệu.');}}}
  finally{if(mounted.current)setBusy(false);}
 }
 /** Nhiệm vụ: bắt đầu câu hỏi mới. Input: click. Output: reset kết quả và focus form. */
 function reset(){if(busy)return;setView('chat');setQuestion('');setSubmittedQuestion('');setSubmittedHasImage(false);setGuardrail(false);setFormVersion(v=>v+1);setResult(null);setSnapshot(null);setError('');document.getElementById('question')?.focus();}
 function editQuestion(){const field=document.getElementById('question') as HTMLTextAreaElement|null;field?.focus();field?.select();}
 return <div className="app-frame"><div className="app-canvas">
  <nav className="sidebar" aria-label="Điều hướng chính">
   <a className="brand-mark" href="#main" onClick={()=>setView('chat')} aria-label="Lens"><Orbit size={30}/></a>
   <div className="nav-cluster"><button className="nav-btn" aria-current={view==='chat'?'page':undefined} onClick={()=>setView('chat')} aria-label="Trợ lý AI" title="Trợ lý AI"><Sparkles size={19}/></button><button className="nav-btn" onClick={()=>setView('pipeline')} aria-current={view==='pipeline'?'page':undefined} aria-label="Pipeline Agents" title="Pipeline Agents"><Workflow size={20}/></button></div>
   <span className="rail-label">lens.</span>
  </nav>
  <header className="header-actions"><a href="#main" onClick={()=>setView('chat')} className="mobile-brand" aria-label="Lens"><Orbit size={24}/>lens.</a><div className="header-view-actions"><button className="mobile-view-toggle" onClick={()=>setView(view==='chat'?'pipeline':'chat')} aria-label={view==='chat'?'Mở Pipeline Agents':'Trở về Chat'}>{view==='chat'?<Workflow size={17}/>:<Sparkles size={17}/>}<span>{view==='chat'?'Pipeline':'Chat'}</span></button><button className="wallet-btn" onClick={reset} disabled={busy}><span className="wallet-icon-badge"><Plus size={17}/></span>Câu hỏi mới</button></div></header>
  <main hidden={view!=='chat'} className={`assistant-landing ${busy||result||error?'has-conversation':''}`} id="main">
   {busy||result||error?<div className="chat-page-heading"><span>LENS ASSISTANT</span><h1>Cùng bạn tìm hiểu.</h1><p>Tìm tài liệu có nguồn. Khám phá nội dung từ hình ảnh.</p></div>:<h1 className="hero-heading"><span className="hero-break"><span className="hero-accent">Mỗi câu hỏi,</span> một khám phá.</span><span className="hero-break">Cùng AI nhìn xa hơn.</span></h1>}
   {!busy&&!result&&!error&&<div className="orb-stage" aria-hidden="true"><div className="orb-grid"/><div className="orb-wrapper"><div className="orb-sphere"><img className="orb-svg-overlay" src="/orb-highlights.svg" alt=""/><Sparkles className="orb-center" size={24}/></div></div><div className="orb-reflection-mask"><div className="orb-reflection"/></div></div>}
   {(busy||result||error)&&<ChatConversation question={submittedQuestion} hasImage={submittedHasImage} busy={busy} snapshot={snapshot} result={result} error={error} guardrail={guardrail} onEdit={editQuestion} onReset={reset}/>}
   <div className="assistant-controls">
    {!busy&&!result&&!error&&<div className="prompt-strip" aria-label="Câu hỏi gợi ý">{examples.map(({icon:Icon,title,text})=><button className="prompt-chip" key={title} onClick={()=>{setQuestion(text);document.getElementById('question')?.focus();}}><Icon size={14}/>{title}</button>)}</div>}
    <InputForm key={formVersion} usage={usage} busy={busy} onSubmit={analyze} question={question} setQuestion={setQuestion}/>
    {usage&&<div className={`quota-caption ${usage.remaining===0?'quota-exhausted':''}`} role="status" aria-live="polite" aria-atomic="true"><span>Còn {usage.remaining}/{usage.limit} câu hỏi hôm nay</span>{usage.remaining===0&&<small>Đặt lại lúc 00:00 ({usage.timezone})</small>}</div>}
    <p className="composer-caption">Wikipedia & arXiv <span>·</span> Khám phá kiến thức có nguồn</p>
    {ready&&!ready.ready&&<details className="setup-notice"><summary><AlertCircle size={14}/>Một số tính năng cần cấu hình</summary><div>{!ready.checks.openai&&<p>Thêm OPENAI_API_KEY trong backend/.env để đọc ảnh và tổng hợp bằng AI.</p>}{!ready.checks.yolo&&<p>YOLO chưa sẵn sàng để đếm vật thể. Xem hướng dẫn trong README.</p>}<p>Wikipedia và arXiv vẫn có thể trả nguồn khi chưa có OpenAI.</p></div></details>}
   </div>
  </main>
  <main hidden={view!=='pipeline'} className="assistant-landing pipeline-landing pipeline-page" id="pipeline-view">
   <div className="pipeline-page-intro"><span className="pipeline-eyebrow">THE INTELLIGENCE BEHIND LENS</span><h1 className="hero-heading"><span className="hero-accent">Một câu hỏi.</span> Nhiều chuyên gia.</h1><p>Mỗi agent một chuyên môn. Kết nối thành một câu trả lời có căn cứ.</p></div>
   <AgentPipeline/>
   <p className="pipeline-page-footer">Khám phá từng bước trong sơ đồ <span>·</span> Tải SVG để chỉnh sửa trong Figma, hoặc PNG để chia sẻ.</p>
  </main>
 </div></div>;
}
