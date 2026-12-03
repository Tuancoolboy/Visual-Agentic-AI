import {Image, LoaderCircle, PencilLine, RotateCcw, ShieldCheck, UserRound} from 'lucide-react';
import type {AnalysisResult, RunSnapshot} from '../lib/api';
import {AgentActivity} from './AgentActivity';
import {ResultPanel} from './ResultPanel';

type Props = {
 question: string;
 hasImage: boolean;
 busy: boolean;
 snapshot: RunSnapshot | null;
 result: AnalysisResult | null;
 error: string;
 guardrail: boolean;
 onEdit: () => void;
 onReset: () => void;
};

/** Present backend responses as assistant messages; never repeat rejected input. */
export function ChatConversation({question,hasImage,busy,snapshot,result,error,guardrail,onEdit,onReset}:Props){
 const showActivity=(!guardrail||!!snapshot);
 return <section className={`conversation chat-conversation ${showActivity?'':'chat-conversation--focused'}`} aria-label="Hội thoại">
  <article className="chat-user-turn" aria-label="Tin nhắn của bạn">
   <div className="chat-user-content"><span className="chat-speaker">Bạn</span>
    <div className="user-message">{question}{hasImage&&<span className="chat-attachment"><Image size={14} aria-hidden="true"/>Ảnh đính kèm</span>}</div>
   </div><span className="chat-avatar chat-avatar--user" aria-hidden="true"><UserRound size={18}/></span>
  </article>
  <article className="conversation-answer chat-assistant-turn" aria-label="Phản hồi của trợ lý">
   <div className="chat-assistant-heading"><span className="chat-avatar chat-avatar--assistant" aria-hidden="true"><img src="/assets/brand/openai-blossom.svg" width="22" height="22" alt=""/></span><div><strong>Lens AI</strong><span>Trợ lý nghiên cứu & hình ảnh</span></div></div>
   <div className="chat-assistant-content">
    {busy&&<div className="chat-thinking" role="status" aria-live="polite"><LoaderCircle size={18} className="spin" aria-hidden="true"/><div><strong>Mình đang tìm hiểu yêu cầu của bạn…</strong><p>{snapshot?.progress.at(-1)?.message||'Đang chuẩn bị phân tích'}</p></div></div>}
    {error&&<div className={`chat-response-card ${guardrail?'chat-response-card--guardrail':'chat-response-card--error'}`}>
     {guardrail&&<span className="chat-safety-label"><ShieldCheck size={15} aria-hidden="true"/>Bảo vệ thông tin</span>}
     <div className="chat-response-text" role="alert"><p>{error}</p></div>
     {guardrail&&<p className="chat-response-hint">Bạn có thể chỉnh sửa nội dung hoặc chọn một ảnh khác rồi gửi lại.</p>}
     <div className="chat-recovery-actions"><button type="button" onClick={onEdit}><PencilLine size={14} aria-hidden="true"/>Chỉnh sửa câu hỏi</button><button type="button" onClick={onReset}><RotateCcw size={14} aria-hidden="true"/>Bắt đầu lại</button></div>
    </div>}
    {result&&<ResultPanel result={result} conversational/>}
   </div>
  </article>
  {showActivity&&<AgentActivity busy={busy} snapshot={snapshot} result={result} error={error}/>}
 </section>;
}
