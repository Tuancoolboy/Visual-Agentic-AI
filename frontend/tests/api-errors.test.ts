import {afterEach,describe,expect,it,vi} from 'vitest';
import {ApiError,getReady,getRun,submitRun} from '../src/lib/api';

afterEach(()=>vi.unstubAllGlobals());

describe('API response failures',()=>{
 it.each([
  [500,''],[502,'<html>Bad gateway</html>'],[200,''],[200,'null'],[200,'not JSON'],
 ])('returns a readable error for HTTP %s with an unusable body',async(status,body)=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(body,{status})));
  await expect(submitRun(new FormData())).rejects.toMatchObject({
   name:'ApiError',code:'INVALID_API_RESPONSE',message:'Máy chủ chưa trả về dữ liệu hợp lệ. Bạn vui lòng thử lại sau ít giây.',
  });
 });
 it('handles an empty polling response as a service error',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('',{status:503})));
  await expect(getRun('r')).rejects.toBeInstanceOf(ApiError);
 });
 it('preserves structured guardrail messages',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:{code:'GUARDRAIL_INPUT_PII',message:'Vui lòng xóa thông tin cá nhân.'}}),{status:400})));
  await expect(submitRun(new FormData())).rejects.toMatchObject({code:'GUARDRAIL_INPUT_PII',message:'Vui lòng xóa thông tin cá nhân.'});
 });
 it('still reads a valid not-ready response with HTTP 503',async()=>{
  const ready={ready:false,checks:{openai:true,yolo:false}};
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify(ready),{status:503})));
  await expect(getReady()).resolves.toEqual(ready);
 });
 it('does not turn cancelled reads into retry suggestions',async()=>{
  const aborted=new DOMException('Aborted','AbortError');
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:()=>Promise.reject(aborted)}));
  await expect(submitRun(new FormData())).rejects.toBe(aborted);
 });
});
