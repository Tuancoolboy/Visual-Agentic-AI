import { useRef, useState } from 'react';
import { ArrowUpRight, Download, Workflow, ScanEye, Search, MessageSquare, Sparkles } from 'lucide-react';

const stages = [
 { id: 'input', title: 'Đầu vào', label: 'Câu hỏi', icon: MessageSquare, detail: 'Bắt đầu bằng câu hỏi tiếng Việt hoặc tiếng Anh. Đính kèm ảnh khi bạn muốn mô tả, đếm vật thể hoặc tìm hiểu khái niệm trong ảnh.' },
 { id: 'router', title: 'GPT Router', label: 'GPT Router', icon: Workflow, detail: 'GPT xác định ý định và chuyển yêu cầu tới Visual Agent hoặc Research Agent. Nếu model chưa sẵn sàng, bộ định tuyến dự phòng vẫn xử lý yêu cầu.' },
 { id: 'visual', title: 'Visual Agent', label: 'Visual', icon: ScanEye, detail: 'GPT đọc ảnh; YOLO đếm vật thể được hỗ trợ. Khi cần nghiên cứu thêm, agent chuyển ngữ cảnh từ ảnh cho Research Agent.' },
 { id: 'research', title: 'Research Agent', label: 'Research', icon: Search, detail: 'Tìm kiến thức tổng quan trên Wikipedia và bài báo trên arXiv theo nguồn bạn chọn. GPT tổng hợp các nguồn tìm được và gắn mã trích dẫn cho từng nhận định.' },
 { id: 'answer', title: 'Câu trả lời', label: 'Kết quả', icon: Sparkles, detail: 'Kết quả xuất hiện trong chat cùng nguồn tham khảo, ảnh phân tích và giới hạn nếu có. Bảng Reasoning bên cạnh hiển thị các bước thực thi thực tế.' },
];

export function AgentPipeline() {
 const [selected, setSelected] = useState('router');
 const illustration = useRef<HTMLDivElement>(null);
 const bounds = [[30,203,190,220],[265,203,190,220],[500,63,220,210],[765,280,220,210],[1030,150,180,260]];
 function selectStage(id: string, index: number) {
  setSelected(id);
  const viewport = illustration.current;
  if (viewport && viewport.scrollWidth > viewport.clientWidth && viewport.scrollTo) {
   const center = (bounds[index][0] + bounds[index][2] / 2) / 1240 * viewport.scrollWidth;
   viewport.scrollTo({ left: center - viewport.clientWidth / 2, behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }
 }
 const stage = stages.find(item => item.id === selected)!;
 const Icon = stage.icon;
 return <section className="pipeline-section" id="agent-pipeline" aria-label="Agent pipeline">
  <div className="pipeline-topline"><span><Workflow size={14} aria-hidden="true"/> Agent pipeline <span className="pipeline-topline-divider">/</span><span className="pipeline-topline-note">Một hệ thống, nhiều góc nhìn</span></span><div className="pipeline-downloads"><a href="/assets/pipeline/agents-pipeline.svg" download="lens-agent-pipeline.svg" aria-label="Tải SVG" title="SVG vector để nhập vào Figma"><Download size={13} aria-hidden="true"/>SVG</a><a href="/assets/pipeline/agents-pipeline.png" download="lens-agent-pipeline.png" aria-label="Tải PNG"><Download size={13} aria-hidden="true"/>PNG</a></div></div>
  <div className="pipeline-illustration" ref={illustration}><div className="pipeline-canvas"><img src="/assets/pipeline/agents-pipeline.svg" width="1240" height="550" alt="Sơ đồ pipeline: câu hỏi và ảnh → GPT Router → Visual Agent khi cần → Research Agent với Wikipedia và arXiv → câu trả lời có trích dẫn. Yêu cầu chỉ phân tích ảnh có thể trả kết quả trực tiếp."/>{stages.map((item,index)=><button type="button" className="pipeline-hotspot" key={item.id} aria-label={`Chi tiết ${item.title}`} aria-pressed={selected===item.id} style={{left:`${bounds[index][0]/1240*100}%`,top:`${bounds[index][1]/550*100}%`,width:`${bounds[index][2]/1240*100}%`,height:`${bounds[index][3]/550*100}%`}} onClick={()=>selectStage(item.id,index)}/>)}</div></div>
  <div className="pipeline-stage-tabs" aria-label="Khám phá từng bước">{stages.map((item,index) => <button type="button" key={item.id} aria-label={`Khám phá ${item.title}`} aria-pressed={selected === item.id} onClick={() => selectStage(item.id,index)}><span>{String(index+1).padStart(2,'0')}</span>{item.label}<ArrowUpRight size={12} aria-hidden="true"/></button>)}</div>
  <div className="pipeline-detail" role="status" aria-live="polite" aria-atomic="true"><span className="pipeline-detail-icon"><Icon size={19} aria-hidden="true"/></span><div><strong>{stage.title}</strong><p>{stage.detail}</p></div></div>
 </section>;
}
