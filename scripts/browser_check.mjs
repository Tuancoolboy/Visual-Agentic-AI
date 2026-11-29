import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const output=path.join(root,'.runtime');
await mkdir(output,{recursive:true});
const browser=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless','--disable-gpu','--remote-debugging-port=9223',`--user-data-dir=${path.join(output,'browser-check-profile')}`,'about:blank'],{stdio:'ignore'});
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let socket;
try{
 let tabs;
 for(let n=0;n<100;n++){try{tabs=await (await fetch('http://127.0.0.1:9223/json/list')).json();break;}catch{await pause(100);}}
 if(!tabs)throw new Error('Chrome CDP unavailable');
 socket=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
 let next=0;const pending=new Map();
 socket.onmessage=event=>{const msg=JSON.parse(event.data);if(msg.id){const p=pending.get(msg.id);pending.delete(msg.id);if(msg.error)p.reject(new Error(JSON.stringify(msg.error)));else p.resolve(msg.result);}};
 const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++next;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>(await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})).result.value;
 await call('Page.enable');
 if(process.argv.includes('--activity')) {
  // Browser-only fixtures exercise the activity layout without external API calls.
  const result={run_id:'activity-check',status:'completed',answer:'Attention giúp mô hình tập trung vào những phần thông tin có liên quan. [S1]',visual:null,research:{status:'ok',summary:'',queries:['attention mechanism'],claims:[{text:'Attention kết hợp thông tin theo trọng số liên quan.',source_ids:['S1']}],sources:[{id:'S1',provider:'wikipedia',title:'Attention (machine learning)',url:'https://en.wikipedia.org/wiki/Attention_(machine_learning)',excerpt:'A mechanism for weighting relevant information.',retrieved_at:'2026-11-29T00:00:00Z'}],limitations:[]},warnings:[],errors:[],meta:{duration_ms:2400,agents_used:['research_agent']}};
  const progress=[{stage:'route',message:'Đã xác định yêu cầu nghiên cứu',at:'2026-11-29T00:00:00Z'},{stage:'research_agent',message:'Đã tìm tài liệu',at:'2026-11-29T00:00:01Z'},{stage:'synthesize',message:'Đã tổng hợp kết quả',at:'2026-11-29T00:00:02Z'}];
  await call('Page.addScriptToEvaluateOnNewDocument',{source:`(()=>{const original=window.fetch;window.fetch=async (url,options)=>{if(url==='/api/ready')return Response.json({ready:true,checks:{openai:true,yolo:true}});if(url==='/api/runs')return Response.json({run_id:'activity-check',status:'queued'});if(url==='/api/runs/activity-check')return Response.json(${JSON.stringify({run_id:'activity-check',status:'completed',progress,result,error:null})});return original(url,options);};})()`});
 }
 for(const [name,width,height,mobile] of [['desktop',1440,1100,false],['wide-desktop',1920,1080,false],['laptop',1366,768,false],['mobile',390,1000,true],['small-mobile',320,740,true],['landscape',740,390,true]]){
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile});
  await call('Page.navigate',{url:'http://127.0.0.1:5173'});
  for(let i=0;i<100;i++){if(await evaluate('!!document.querySelector("textarea")'))break;await pause(100);}
  await pause(200);
  if(process.argv.includes('--pipeline')) {
   await evaluate(`(()=>{const nav=document.querySelector('[aria-label="Pipeline Agents"]');const mobile=document.querySelector('[aria-label="Mở Pipeline Agents"]');(nav.getClientRects().length?nav:mobile).click();})()`);
   if(!await evaluate(`document.querySelector('#main').hidden && !document.querySelector('#pipeline-view').hidden && !document.querySelector('textarea').getClientRects().length`))throw new Error('Pipeline is not independent from chat');
   await evaluate(`document.querySelector('.pipeline-illustration img').decode()`);
   if(name==='desktop') {
    const png=await evaluate(`(()=>{const image=document.querySelector('.pipeline-illustration img');const canvas=document.createElement('canvas');canvas.width=2480;canvas.height=1100;canvas.getContext('2d').drawImage(image,0,0,2480,1100);return canvas.toDataURL('image/png').split(',')[1];})()`);
    if(!png)throw new Error('Pipeline PNG export failed');
    await writeFile(path.join(root,'frontend/public/assets/pipeline/agents-pipeline.png'),Buffer.from(png,'base64'));
   }
   await evaluate(`document.querySelector('[aria-label="Khám phá Visual Agent"]').click()`);
   if(!await evaluate(`document.querySelector('.pipeline-detail').textContent.includes('GPT đọc ảnh; YOLO đếm vật thể')`))throw new Error('Pipeline stage inspection failed');
  }
  if(process.argv.includes('--activity')) {
   await evaluate(`(()=>{const field=document.querySelector('textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(field,'Attention là gì?');field.dispatchEvent(new Event('input',{bubbles:true}));})()`);
   await pause(50);
   await evaluate('document.querySelector("button[type=submit]").click()');
   let found=false;
   for(let i=0;i<50;i++){found=await evaluate('!!document.querySelector(".result-section")');if(found)break;await pause(100);}
   if(!found)throw new Error(`${name}: agent result did not render`);
   const layout=await evaluate(`(()=>{const answer=document.querySelector('.conversation-answer').getBoundingClientRect();const panel=document.querySelector('.agent-activity').getBoundingClientRect();return {sideBySide:panel.left>=answer.right,stacked:panel.top>=answer.bottom};})()`);
   if(width>1050?!layout.sideBySide:!layout.stacked)throw new Error(`${name}: activity panel misplaced`);
   await evaluate('window.scrollTo(0,0)');
  }
  if(process.argv.includes('--pipeline'))await evaluate('window.scrollTo(0,0)');
  const metrics=await evaluate(`(()=>{const frame=document.querySelector('.app-frame').getBoundingClientRect();return {viewport:innerWidth,viewportHeight:innerHeight,scroll:document.documentElement.scrollWidth,frame:{x:frame.x+scrollX,y:frame.y+scrollY,width:frame.width,height:frame.height}}})()`);
  console.log(name,metrics);
  if(metrics.scroll>metrics.viewport)throw new Error(`${name}: horizontal overflow`);
  if(Math.abs(metrics.frame.x)>1 || Math.abs(metrics.frame.y)>1 || Math.abs(metrics.frame.width-metrics.viewport)>1 || metrics.frame.height<metrics.viewportHeight-1)throw new Error(`${name}: app does not fill viewport`);
  const screenshot=await call('Page.captureScreenshot',{format:'png'});
  await writeFile(path.join(output,`lens-${process.argv.includes('--activity')?'activity-':process.argv.includes('--pipeline')?'pipeline-':''}${name}.png`),Buffer.from(screenshot.data,'base64'));
 }
 if(process.argv.includes('--visual') || process.argv.includes('--activity') || process.argv.includes('--pipeline')) { console.log('Responsive visual checks: PASS'); } else {
 // Nhiệm vụ: kiểm tra UI thật. Input: câu hỏi + ảnh mẫu. Output: bounding box và số đếm một chó.
 await evaluate(`(()=>{const el=document.querySelector('textarea');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(el,'Có bao nhiêu con chó trong ảnh?');el.dispatchEvent(new Event('input',{bubbles:true}));})()`);
 const doc=await call('DOM.getDocument');
 const file=await call('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'#image-upload'});
 await call('DOM.setFileInputFiles',{nodeId:file.nodeId,files:[path.join(root,'two-dogs.jpg')]});
 await pause(100);
 await evaluate('document.querySelector("button[type=submit]").click()');
 let done=false;
 for(let i=0;i<100;i++){done=await evaluate('!!document.querySelector(".count-box")');if(done)break;await pause(300);}
 if(!done)throw new Error('No count result from UI');
 const count=await evaluate('document.querySelector(".count-box strong").textContent');
 if(count!=='1')throw new Error(`Expected one dog, got ${count}`);
 console.log('UI upload → auto routing → YOLO → result: PASS, count=1');
 }
}catch(error){console.error(error.message);process.exitCode=1;}finally{socket?.close();browser.kill('SIGTERM');}
