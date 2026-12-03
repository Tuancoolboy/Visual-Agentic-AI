import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe,it,expect,vi } from 'vitest';
import App from '../src/App';
import { ResultPanel } from '../src/components/ResultPanel';

describe('analysis workflow',()=>{
 it('requires a question and has no mode selector',()=>{
  render(<App/>);
  expect(screen.getByRole('button',{name:/Gửi câu hỏi/})).toBeDisabled();
  expect(screen.queryByLabelText(/chế độ/i)).not.toBeInTheDocument();
 });
 it('submits the newest image without mode and shows partial results',async()=>{
  const result={run_id:'r',status:'partial',answer:'Kết quả hữu ích',visual:null,research:null,warnings:['arXiv tạm thời không phản hồi'],errors:[],meta:{duration_ms:5,agents_used:['research_agent']}};
  const fetcher=vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'r',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'r',status:'partial',progress:[],result,error:null})}));
  vi.stubGlobal('fetch',fetcher);
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Đếm chó và tìm thông tin liên quan'}});
  const field=screen.getByLabelText(/Chọn ảnh/);
  fireEvent.change(field,{target:{files:[new File(['first'],'first.png',{type:'image/png'})]}});
  fireEvent.change(field,{target:{files:[new File(['second'],'second.png',{type:'image/png'})]}});
  fireEvent.click(screen.getByRole('button',{name:'Pipeline Agents'}));
  expect(screen.queryByRole('button',{name:'Gửi câu hỏi'})).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Trợ lý AI'}));
  expect(screen.getByLabelText(/Câu hỏi của bạn/)).toHaveValue('Đếm chó và tìm thông tin liên quan');
  expect(screen.getByText('second.png')).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:/Gửi câu hỏi/}));
  await waitFor(()=>expect(screen.getByText('Kết quả hữu ích')).toBeInTheDocument(),{timeout:2500});
  const body=fetcher.mock.calls.find(c=>c[0]==='/api/runs')?.[1].body as FormData;
  expect((body.get('image') as File).name).toBe('second.png');
  expect(body.has('mode')).toBe(false);
  expect(screen.getByText('arXiv tạm thời không phản hồi')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Pipeline Agents'}));
  expect(screen.queryByRole('complementary',{name:'Reasoning / Hoạt động agent'})).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Trợ lý AI'}));
  expect(screen.getByText('Kết quả hữu ích')).toBeVisible();
 });
 it.each([['wikipedia','wikipedia'],['arxiv','arxiv'],['both','wikipedia,arxiv']])('submits selected agent %s',async(selection,expected)=>{
  const fetcher=vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'r',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'r',status:'completed',progress:[],result:null,error:null})}));
  vi.stubGlobal('fetch',fetcher);
  render(<App/>);
  fireEvent.change(screen.getByLabelText('Chọn agent'),{target:{value:selection}});
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Giải thích attention'}});
  fireEvent.keyDown(screen.getByLabelText(/Câu hỏi của bạn/),{key:'Enter',code:'Enter'});
  await waitFor(()=>expect(fetcher.mock.calls.some(c=>c[0]==='/api/runs')).toBe(true));
  expect((fetcher.mock.calls.find(c=>c[0]==='/api/runs')?.[1].body as FormData).get('sources')).toBe(expected);
 });
 it('does not send on Shift+Enter or while composing Vietnamese',()=>{
  render(<App/>);
  const field=screen.getByLabelText(/Câu hỏi của bạn/);
  fireEvent.change(field,{target:{value:'Xin chào'}});
  fireEvent.keyDown(field,{key:'Enter',shiftKey:true});
  fireEvent.keyDown(field,{key:'Enter',isComposing:true});
  expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeEnabled();
 });
 it('shows actual agent steps and evidence beside the answer',async()=>{
  const result={run_id:'r',status:'completed',answer:'Attention kết nối thông tin.',visual:null,research:{status:'ok',summary:'',sources:[{id:'S1',provider:'wikipedia',title:'Attention',url:'https://en.wikipedia.org/wiki/Attention',excerpt:'',retrieved_at:'2026-11-29T00:00:00Z'}],queries:['attention mechanism'],claims:[{text:'Attention dùng trọng số.',source_ids:['S1']}],limitations:[]},warnings:[],errors:[],meta:{duration_ms:2500,agents_used:['research_agent']}};
  const progress=[{stage:'route',message:'Đang xác định yêu cầu',at:'2026-11-29T00:00:00Z'},{stage:'research_agent',message:'Đã tìm tài liệu',at:'2026-11-29T00:00:02Z'}];
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'r',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'r',status:'completed',progress,result,error:null})})));
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Attention là gì?'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  const panel=await screen.findByRole('complementary',{name:'Reasoning / Hoạt động agent'});
  expect(within(panel).getByText('Research Agent')).toBeInTheDocument();
  expect(within(panel).queryByText('Visual Agent')).not.toBeInTheDocument();
  expect(within(panel).getByText('attention mechanism')).toBeInTheDocument();
  expect(within(panel).getByText('Wikipedia · 1 nguồn')).toBeInTheDocument();
  expect(within(panel).queryByText(/arXiv ·/)).not.toBeInTheDocument();
  expect(within(panel).getByText('Đã tìm tài liệu')).toBeInTheDocument();
  expect(within(panel).getByText('Attention dùng trọng số.')).toBeInTheDocument();
  expect(within(panel).getByRole('link',{name:'S1'})).toHaveAttribute('href','#S1');
  expect(screen.getByText('Attention kết nối thông tin.')).toBeInTheDocument();
 });
 it('updates the activity panel while an agent run is in progress',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'r',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'r',status:'running',progress:[{stage:'route',message:'Đã định tuyến yêu cầu nghiên cứu',at:'2026-11-29T00:00:00Z'}],result:null,error:null})})));
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Attention là gì?'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  const panel=await screen.findByRole('complementary',{name:'Reasoning / Hoạt động agent'});
  expect(await within(panel).findByText('Đã định tuyến yêu cầu nghiên cứu')).toBeInTheDocument();
  expect(within(panel).getByText('Đang xử lý')).toBeInTheDocument();
  expect(within(panel).queryByText('Hoàn tất')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Pipeline Agents'}));
  expect(screen.getByRole('region',{name:'Agent pipeline'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Trợ lý AI'}));
  expect(screen.getByText('Đang xử lý')).toBeVisible();
  expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeDisabled();
 });
 it('shows execution failure without inventing completed agent steps',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'r',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'r',status:'failed',progress:[],result:null,error:{message:'Không thể hoàn tất yêu cầu.'}})})));
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Attention là gì?'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  const panel=await screen.findByRole('complementary',{name:'Reasoning / Hoạt động agent'});
  await waitFor(()=>expect(within(panel).getByText('Chưa hoàn tất')).toBeInTheDocument());
  expect(within(panel).getByText('Chưa ghi nhận bước xử lý nào.')).toBeInTheDocument();
  expect(within(panel).queryByText('Research Agent')).not.toBeInTheDocument();
 });
 it('shows an illustrated pipeline with inspectable agents and downloads',()=>{
  render(<App/>);
  fireEvent.click(screen.getByRole('button',{name:'Pipeline Agents'}));
  expect(screen.queryByRole('button',{name:'Gửi câu hỏi'})).not.toBeInTheDocument();
  const pipeline=screen.getByRole('region',{name:'Agent pipeline'});
  expect(within(pipeline).getByRole('img',{name:/Sơ đồ pipeline/})).toBeInTheDocument();
  fireEvent.click(within(pipeline).getByRole('button',{name:'Khám phá Visual Agent'}));
  expect(within(pipeline).getByRole('button',{name:'Khám phá Visual Agent'})).toHaveAttribute('aria-pressed','true');
  expect(within(pipeline).getByText(/GPT đọc ảnh; YOLO đếm vật thể/)).toBeInTheDocument();
  const svg=within(pipeline).getByRole('link',{name:'Tải SVG'});
  const png=within(pipeline).getByRole('link',{name:'Tải PNG'});
  expect(svg).toHaveAttribute('href','/assets/pipeline/agents-pipeline.svg');
  expect(svg).toHaveAttribute('download');
  expect(png).toHaveAttribute('href','/assets/pipeline/agents-pipeline.png');
  expect(png).toHaveAttribute('download');
 });
 it('shows guardrail guidance without echoing blocked PII into the chat bubble',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:url!=='/api/runs',json:()=>Promise.resolve(url==='/api/ready'?{ready:true,checks:{}}:{detail:{code:'GUARDRAIL_INPUT_PII',message:'Vui lòng xóa dữ liệu cá nhân rồi thử lại.'}})})));
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Contact alice@example.com'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Vui lòng xóa dữ liệu cá nhân rồi thử lại.');
  expect(screen.getByText('Yêu cầu đã bị chặn để bảo vệ dữ liệu.')).toBeInTheDocument();
  expect(document.querySelector('.user-message')).not.toHaveTextContent('alice@example.com');
  expect(screen.getByLabelText(/Câu hỏi của bạn/)).toHaveValue('Contact alice@example.com');
  const reply=screen.getByRole('article',{name:'Phản hồi của trợ lý'});
  expect(within(reply).getByRole('alert')).toHaveTextContent('Vui lòng xóa dữ liệu cá nhân rồi thử lại.');
  expect(within(reply).getByText('Lens AI')).toBeInTheDocument();
  fireEvent.click(within(reply).getByRole('button',{name:'Chỉnh sửa câu hỏi'}));
  expect(screen.getByLabelText(/Câu hỏi của bạn/)).toHaveFocus();
  fireEvent.click(within(reply).getByRole('button',{name:'Bắt đầu lại'}));
  expect(screen.queryByRole('article',{name:'Phản hồi của trợ lý'})).not.toBeInTheDocument();
  expect(screen.getByLabelText(/Câu hỏi của bạn/)).toHaveValue('');
 });
 it('presents an output guardrail rejection as a chatbot reply with recovery actions',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/runs'?{run_id:'blocked',status:'queued'}:url==='/api/ready'?{ready:true,checks:{}}:{run_id:'blocked',status:'failed',progress:[],result:null,error:{code:'GUARDRAIL_OUTPUT_PII',message:'Nội dung trả về đã bị chặn để bảo vệ dữ liệu cá nhân.'}})})));
  render(<App/>);
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Đọc thông tin trong ảnh'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  const alert=await screen.findByRole('alert');
  const reply=screen.getByRole('article',{name:'Phản hồi của trợ lý'});
  expect(within(reply).getByRole('alert')).toBe(alert);
  expect(within(reply).getByRole('button',{name:'Chỉnh sửa câu hỏi'})).toBeEnabled();
 });
 it('disables sending when the persisted daily allowance is exhausted',async()=>{
  const usage={limit:10,used:10,remaining:0,resets_at:new Date(Date.now()+86400000).toISOString(),timezone:'Asia/Ho_Chi_Minh'};
  const fetcher=vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:true,json:()=>Promise.resolve(url==='/api/ready'?{ready:true,checks:{}}:usage)}));
  vi.stubGlobal('fetch',fetcher);
  render(<App/>);
  expect(await screen.findByText('Còn 0/10 câu hỏi hôm nay')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Explain attention'}});
  expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeDisabled();
  fireEvent.keyDown(screen.getByLabelText(/Câu hỏi của bạn/),{key:'Enter'});
  expect(fetcher.mock.calls.some(call=>call[0]==='/api/runs')).toBe(false);
 });
 it('updates the quota after a server rejection from another tab',async()=>{
  const usage={limit:10,used:10,remaining:0,resets_at:new Date(Date.now()+86400000).toISOString(),timezone:'Asia/Ho_Chi_Minh'};
  vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>Promise.resolve({ok:url!=='/api/runs',json:()=>Promise.resolve(url==='/api/ready'?{ready:true,checks:{}}:url==='/api/usage'?{...usage,used:9,remaining:1}:{detail:{code:'DAILY_PROMPT_LIMIT',message:'Bạn đã dùng hết 10 câu hỏi hôm nay.',usage}})})));
  render(<App/>);
  expect(await screen.findByText('Còn 1/10 câu hỏi hôm nay')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Explain attention'}});
  fireEvent.click(screen.getByRole('button',{name:'Gửi câu hỏi'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Bạn đã dùng hết 10 câu hỏi hôm nay.');
  expect(screen.getByText('Còn 0/10 câu hỏi hôm nay')).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeDisabled();
 });
 it('retries a failed midnight quota refresh and restores sending',async()=>{
  vi.useFakeTimers();
  vi.setSystemTime(new Date('2026-11-29T16:59:59Z'));
  try{
   let reads=0;
   const oldUsage={limit:10,used:10,remaining:0,resets_at:'2026-11-30T00:00:00+07:00',timezone:'Asia/Ho_Chi_Minh'};
   vi.stubGlobal('fetch',vi.fn().mockImplementation((url:string)=>{
    if(url==='/api/usage'){
     reads++;
     if(reads===2)return Promise.reject(new Error('Temporary network failure'));
     return Promise.resolve({ok:true,json:()=>Promise.resolve(reads===1?oldUsage:{...oldUsage,used:0,remaining:10,resets_at:'2026-12-01T00:00:00+07:00'})});
    }
    return Promise.resolve({ok:true,json:()=>Promise.resolve({ready:true,checks:{}})});
   }));
   await act(async()=>{render(<App/>);});
   fireEvent.change(screen.getByLabelText(/Câu hỏi của bạn/),{target:{value:'Explain attention'}});
   expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeDisabled();
   await act(async()=>{await vi.advanceTimersByTimeAsync(1300);});
   expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeDisabled();
   await act(async()=>{await vi.advanceTimersByTimeAsync(1100);});
   expect(screen.getByText('Còn 10/10 câu hỏi hôm nay')).toBeInTheDocument();
   expect(screen.getByRole('button',{name:'Gửi câu hỏi'})).toBeEnabled();
  }finally{vi.useRealTimers();}
 });
 it('does not create executable links from model text',()=>{
  render(<ResultPanel result={{run_id:'r',status:'completed',answer:'[bad](javascript:alert%281%29)',visual:null,research:null,warnings:[],errors:[],meta:{duration_ms:1,agents_used:[]}}}/>);
  expect(document.querySelector('a[href^="javascript:"]')).toBeNull();
 });
});
