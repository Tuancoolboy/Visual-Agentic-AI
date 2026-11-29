import { BrainCircuit, ChevronDown, Clock3, Network, Search, Check, LoaderCircle, AlertCircle } from 'lucide-react';
import type { AnalysisResult, RunSnapshot } from '../lib/api';

type Props = { busy: boolean; snapshot: RunSnapshot | null; result: AnalysisResult | null; error: string };
const agentNames: Record<string, string> = { visual_agent: 'Visual Agent', research_agent: 'Research Agent' };
const stageNames: Record<string, string> = { route: 'Định tuyến yêu cầu', visual_agent: 'Phân tích hình ảnh', research_agent: 'Tìm kiếm tài liệu', synthesize: 'Tổng hợp câu trả lời', needs_input: 'Yêu cầu bổ sung' };

/** Summarizes observable execution and cited evidence from the current run. */
export function AgentActivity({ busy, snapshot, result, error }: Props) {
 const progress = snapshot?.progress ?? [];
 const agents = [...new Set([...(result?.meta.agents_used ?? []), ...progress.map(event => event.stage).filter(stage => stage in agentNames)])];
 const research = result?.research;
 const providers = [...new Set(research?.sources.map(source => source.provider) ?? [])];
 const status = busy ? 'Đang xử lý' : error || result?.status === 'failed' || snapshot?.status === 'failed' ? 'Chưa hoàn tất' : result?.status === 'partial' ? 'Kết quả một phần' : result?.status === 'needs_input' ? 'Cần bổ sung' : result ? 'Hoàn tất' : 'Chưa có kết quả';
 const StatusIcon = busy ? LoaderCircle : status === 'Hoàn tất' ? Check : AlertCircle;
 return <aside className="agent-activity" aria-label="Reasoning / Hoạt động agent">
  <details open>
   <summary><span className="activity-heading"><BrainCircuit size={18} aria-hidden="true"/><span>Reasoning<small>Hoạt động agent</small></span></span><ChevronDown size={16} className="activity-chevron" aria-hidden="true"/></summary>
   <div className="activity-body">
    <div className="activity-status" role="status"><StatusIcon size={14} className={busy ? 'spin' : undefined} aria-hidden="true"/>{status}{result && <span><Clock3 size={12} aria-hidden="true"/>{(result.meta.duration_ms / 1000).toFixed(1)}s</span>}</div>
    {agents.length > 0 && <div className="activity-agents">{agents.map(agent => <span key={agent}><Network size={12} aria-hidden="true"/>{agentNames[agent] ?? agent}</span>)}</div>}
    <h3>Các bước xử lý</h3>
    {progress.length > 0 ? <ol className="activity-timeline">{progress.map((event, index) => <li key={`${event.stage}-${index}`}><span className="activity-step">{index + 1}</span><div><strong>{stageNames[event.stage] ?? event.stage}</strong><p>{event.message}</p></div></li>)}</ol> : <p className="activity-empty">{busy ? 'Đang chờ cập nhật từ agent…' : 'Chưa ghi nhận bước xử lý nào.'}</p>}
    {result?.visual && result.visual.tools_used.length > 0 && <div className="activity-section"><h3>Công cụ đã gọi</h3><div className="activity-agents">{result.visual.tools_used.map(tool => <code key={tool}>{tool}</code>)}</div></div>}
    {research && research.queries.length > 0 && <div className="activity-section"><h3><Search size={13} aria-hidden="true"/>Truy vấn tìm kiếm</h3>{research.queries.map((query, index) => <p className="activity-query" key={index}>{query}</p>)}</div>}
    {providers.length > 0 && <div className="activity-section"><h3>Nguồn tìm được</h3>{providers.map(provider => <p className="activity-source-count" key={provider}>{provider === 'wikipedia' ? 'Wikipedia' : 'arXiv'} · {research!.sources.filter(source => source.provider === provider).length} nguồn</p>)}</div>}
    {research && research.claims.length > 0 && <details className="activity-evidence"><summary>Cơ sở câu trả lời <span>{research.claims.length}</span></summary><ul>{research.claims.map((claim, index) => <li key={index}><p>{claim.text}</p><div>{claim.source_ids.filter(id => research.sources.some(source => source.id === id)).map(id => <a key={id} href={`#${id}`}>{id}</a>)}</div></li>)}</ul></details>}
   </div>
  </details>
 </aside>;
}
