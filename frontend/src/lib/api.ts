const API_BASE=(import.meta.env.VITE_API_BASE_URL||'').replace(/\/+$/,'');
const apiUrl=(path:string)=>`${API_BASE}${path}`;
export type ToolError = {code:string;component:string;message:string;retryable:boolean};
export type RunStatus = 'queued'|'running'|'completed'|'partial'|'needs_input'|'failed';
export type Source = {id:string;provider:'arxiv'|'wikipedia';title:string;url:string;excerpt:string;retrieved_at:string;authors:string[]|null;published_at:string|null;updated_at:string|null;pdf_url:string|null;page_id:number|null;language:string|null};
export type Detection = {class_name:string;confidence:number;bbox_xyxy:number[]};
export type VisualResult = {status:string;description:{description:string;visible_text:string;topics:string[];uncertainties:string[]}|null;detection:{counting:Record<string,number>;target_class:string|null;target_count:number|null;detections:Detection[];annotated_image_id:string|null;model:string;confidence_threshold:number;iou_threshold:number}|null;image_width:number;image_height:number;tools_used:string[];limitations:string[]};
export type ResearchResult = {status:string;summary:string;sources:Source[];claims:{text:string;source_ids:string[]}[];queries:string[];limitations:string[]};
export type AnalysisResult = {run_id:string;status:RunStatus;answer:string;visual:VisualResult|null;research:ResearchResult|null;warnings:string[];errors:ToolError[];meta:{duration_ms:number;agents_used:string[]}};
export type DailyUsage = {limit:number;used:number;remaining:number;resets_at:string;timezone:string};
export type RunAccepted = {run_id:string;status:RunStatus;poll_url:string;usage?:DailyUsage};
export type RunSnapshot = {run_id:string;status:RunStatus;progress:{stage:string;message:string;at:string}[];result:AnalysisResult|null;error:ToolError|null;created_at:string;updated_at:string};
export type Ready = {ready:boolean;checks:{openai:boolean;yolo:boolean};details?:{openai:string|null;yolo:string|null}};

export class ApiError extends Error {
 constructor(message:string, public code?:string, public usage?:DailyUsage){super(message);this.name='ApiError';}
}

/** Proxies may return an empty body or HTML instead of the backend's JSON. */
async function readJson(response:Response):Promise<Record<string,unknown>>{
 let data:unknown;
 try{data=await response.json();}
 catch(error){
  if(error&&typeof error==='object'&&'name' in error&&error.name==='AbortError')throw error;
  throw new ApiError('Máy chủ chưa trả về dữ liệu hợp lệ. Bạn vui lòng thử lại sau ít giây.','INVALID_API_RESPONSE');
 }
 if(!data||typeof data!=='object'||Array.isArray(data))throw new ApiError('Máy chủ chưa trả về dữ liệu hợp lệ. Bạn vui lòng thử lại sau ít giây.','INVALID_API_RESPONSE');
 return data as Record<string,unknown>;
}

/** Read safe backend errors, including structured guardrail rejections. */
async function read<T>(response:Response):Promise<T>{
 const data=await readJson(response);
 if(!response.ok){
  const detail=data.detail&&typeof data.detail==='object'?data.detail as Record<string,unknown>:undefined;
  throw new ApiError(typeof data.detail==='string'?data.detail:typeof detail?.message==='string'?detail.message:'Dữ liệu chưa hợp lệ hoặc backend không phản hồi.',typeof detail?.code==='string'?detail.code:undefined,isDailyUsage(detail?.usage)?detail.usage:undefined);
 }
 return data as T;
}
/** Nhiệm vụ: tạo run. Input: form không mode. Output: run ID. */
export async function submitRun(form:FormData,signal?:AbortSignal):Promise<RunAccepted>{return read(await fetch(apiUrl('/api/runs'),{method:'POST',body:form,signal}));}
/** Nhiệm vụ: poll tiến trình. Input: run ID. Output: snapshot. */
export async function getRun(id:string,signal?:AbortSignal):Promise<RunSnapshot>{return read(await fetch(apiUrl(`/api/runs/${encodeURIComponent(id)}`),{signal}));}
/** Nhiệm vụ: đọc readiness từng tính năng. Input: không. Output: trạng thái cấu hình, kể cả 503. */
export async function getReady():Promise<Ready>{const response=await fetch(apiUrl('/api/ready'));return await readJson(response) as unknown as Ready;}
function isDailyUsage(value:unknown):value is DailyUsage{
 if(!value||typeof value!=='object')return false;
 const data=value as DailyUsage;
 return Number.isInteger(data.limit)&&Number.isInteger(data.used)&&Number.isInteger(data.remaining)&&typeof data.resets_at==='string'&&Number.isFinite(Date.parse(data.resets_at))&&typeof data.timezone==='string';
}
export async function getUsage():Promise<DailyUsage>{
 const usage=await read<unknown>(await fetch(apiUrl('/api/usage'),{cache:'no-store'}));
 if(!isDailyUsage(usage))throw new Error('Không đọc được hạn mức câu hỏi.');
 return usage;
}
/** Nhiệm vụ: chặn URL nguy hiểm. Input: URL từ kết quả. Output: HTTP(S) hoặc undefined. */
export function safeUrl(value:string):string|undefined{try{const url=new URL(value);return ['https:','http:'].includes(url.protocol)?url.href:undefined;}catch{return undefined;}}
/** Nhiệm vụ: dựng đường dẫn ảnh. Input: run ID, image ID. Output: API URL cùng origin. */
export function imageUrl(run:string,image:string){return apiUrl(`/api/runs/${encodeURIComponent(run)}/images/${encodeURIComponent(image)}`);}
