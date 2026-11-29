import {afterEach,describe,expect,it,vi} from 'vitest';

afterEach(()=>{vi.unstubAllEnvs();vi.unstubAllGlobals();vi.resetModules();});

describe('Vercel frontend API base',()=>{
 it('keeps local development requests on the Vite proxy',async()=>{
  vi.stubEnv('VITE_API_BASE_URL','');
  vi.resetModules();
  const api=await import('../src/lib/api');
  expect(api.imageUrl('run','image')).toBe('/api/runs/run/images/image');
 });
 it('sends API calls and image requests to the configured external backend',async()=>{
  vi.stubEnv('VITE_API_BASE_URL','https://backend.example.com/');
  vi.resetModules();
  const fetcher=vi.fn().mockImplementation(()=>Promise.resolve({ok:true,json:()=>Promise.resolve({limit:10,used:0,remaining:10,resets_at:'2030-01-01T00:00:00Z',timezone:'Asia/Ho_Chi_Minh'})}));
  vi.stubGlobal('fetch',fetcher);
  const api=await import('../src/lib/api');
  await api.getReady();await api.getUsage();await api.getRun('a/b');await api.submitRun(new FormData());
  expect(fetcher.mock.calls.map(call=>call[0])).toEqual(['https://backend.example.com/api/ready','https://backend.example.com/api/usage','https://backend.example.com/api/runs/a%2Fb','https://backend.example.com/api/runs']);
  expect(api.imageUrl('a/b','image')).toBe('https://backend.example.com/api/runs/a%2Fb/images/image');
 });
});
