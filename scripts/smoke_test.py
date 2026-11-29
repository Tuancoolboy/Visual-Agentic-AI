"""Smoke test thật qua API local; không dùng key và không giả lập detector/nguồn."""
import argparse
import json
from pathlib import Path
import time
import httpx


def main():
    """Nhiệm vụ: kiểm tra API thật. Input: --url và --research tùy chọn. Output: báo cáo JSON trong .runtime."""
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8000')
    parser.add_argument('--research',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    reports=[]
    with httpx.Client(base_url=args.url,timeout=30) as client:
        print('Readiness:',client.get('/api/ready').json())
        cases=[('two-dogs.jpg','Có bao nhiêu con chó trong ảnh?'),('multi-dogs.jpg','How many dogs are in this image?')]
        if args.research: cases.append((None,'Explain Rotary Positional Embeddings'))
        for name,question in cases:
            files={'image':(name,(root/name).read_bytes(),'image/jpeg')} if name else None
            accepted=client.post('/api/runs',data={'question':question,'language':'en' if not name else 'vi','sources':'wikipedia,arxiv'},files=files)
            accepted.raise_for_status()
            rid=accepted.json()['run_id']
            deadline=time.monotonic()+150
            while time.monotonic()<deadline:
                response=client.get(f'/api/runs/{rid}')
                response.raise_for_status()
                snapshot=response.json()
                if snapshot['status'] not in {'queued','running'}: break
                time.sleep(.5)
            else: raise TimeoutError('Run did not finish')
            result=snapshot.get('result') or {}
            visual=result.get('visual') or {}
            detection=visual.get('detection') or {}
            research=result.get('research') or {}
            report={'sample':name,'run_id':rid,'status':snapshot['status'],'count':detection.get('target_count'),'model':detection.get('model'),'sources':[{'title':s['title'],'url':s['url']} for s in research.get('sources',[])],'warnings':result.get('warnings',[]),'error':snapshot.get('error')}
            annotation=detection.get('annotated_image_id')
            if annotation:
                image=client.get(f'/api/runs/{rid}/images/{annotation}')
                image.raise_for_status()
                report['annotation_bytes']=len(image.content)
            reports.append(report)
            print(json.dumps(report,ensure_ascii=False))
    output=root/'.runtime'/'smoke-results.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(reports,ensure_ascii=False,indent=2))


if __name__=='__main__': main()
