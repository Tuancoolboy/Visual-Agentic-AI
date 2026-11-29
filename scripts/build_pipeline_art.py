"""Build the self-contained vector illustration used by the agent pipeline UI."""
from pathlib import Path
from base64 import b64encode
from html import escape

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'frontend/public/assets/pipeline'

def data(path, mime):
    return f'data:{mime};base64,' + b64encode(path.read_bytes()).decode()

def text(x, y, value, size=15, color='#756d80', weight=400, **attrs):
    extra = ' '.join(f'{k.replace("_", "-")}="{v}"' for k,v in attrs.items())
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" {extra}>{escape(value)}</text>'

def card(x,y,w,h,tint):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="24" fill="url(#card)" stroke="white" stroke-width="1.6" filter="url(#shadow)"/><rect x="{x+1}" y="{y+1}" width="{w-2}" height="{h-2}" rx="23" fill="{tint}" fill-opacity=".1"/>'

def image(x,y,w,h,href):
    return f'<image x="{x}" y="{y}" width="{w}" height="{h}" href="{href}" preserveAspectRatio="xMidYMid meet"/>'

def pill(x,y,w,label,tint='#eee7f4',color='#785d91'):
    return f'<rect x="{x}" y="{y}" width="{w}" height="24" rx="12" fill="{tint}"/>'+text(x+w/2,y+16,label,11,color,500,text_anchor='middle')

def flow(d,dashed=False):
    return f'<path d="{d}" fill="none" stroke="url(#wire)" stroke-width="2" stroke-linecap="round" marker-end="url(#arrow)"'+(' stroke-dasharray="5 6"' if dashed else '')+'/>'

gpt=data(ASSETS/'chatgpt.svg','image/svg+xml')
wiki=data(ASSETS/'wikipedia.svg','image/svg+xml')
arxiv=data(ASSETS/'arxiv.svg','image/svg+xml')
photo=data(ROOT/'two-dogs.jpg','image/jpeg')
s=['''<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="550" viewBox="0 0 1240 550" fill="none">
<title>Lens — Agent pipeline</title><desc>A question is routed by GPT to Visual or Research agents. Visual may pass context to Research or answer directly. Research searches Wikipedia and arXiv and returns a cited answer. Illustrative workflow, not an execution status.</desc>
<defs>
 <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M1 1 L7 4 L1 7" fill="none" stroke="#b49ace" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></marker>
 <linearGradient id="canvas" x1="0" y1="0" x2="1240" y2="550" gradientUnits="userSpaceOnUse"><stop stop-color="#fffaf7"/><stop offset=".5" stop-color="#f6f2fb"/><stop offset="1" stop-color="#edf4fc"/></linearGradient>
 <linearGradient id="card" x1="0" y1="0" x2="0" y2="1"><stop stop-color="white" stop-opacity=".97"/><stop offset="1" stop-color="white" stop-opacity=".78"/></linearGradient>
 <linearGradient id="wire" x1="0" y1="100" x2="1240" y2="430" gradientUnits="userSpaceOnUse"><stop stop-color="#c8a98b"/><stop offset=".5" stop-color="#b49ace"/><stop offset="1" stop-color="#9bb6cf"/></linearGradient>
 <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#f6e8cf"/><stop offset="1" stop-color="#d3b883"/></linearGradient>
 <filter id="shadow" x="-30%" y="-30%" width="170%" height="190%"><feDropShadow dx="0" dy="12" stdDeviation="15" flood-color="#514064" flood-opacity=".1"/></filter>
 <pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="#a89bb7" fill-opacity=".2"/></pattern>
 <clipPath id="photo"><rect x="49" y="283" width="152" height="80" rx="12"/></clipPath>
 <clipPath id="vision"><rect x="520" y="133" width="180" height="82" rx="12"/></clipPath>
</defs>
<rect x="1" y="1" width="1238" height="548" rx="30" fill="url(#canvas)" stroke="white" stroke-width="2"/>
<rect x="1" y="1" width="1238" height="548" rx="30" fill="url(#dots)"/>
<g font-family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">
''']
s += [text(30,34,'lens.',18,'#403748',650),text(89,34,'/  THE AGENT PIPELINE',10,'#817087',500,letter_spacing='1.7'),pill(1076,18,132,'Sơ đồ minh họa','#ffffff','#73647e')]
s += [flow('M220 308 H265'),flow('M455 260 H472 Q484 260 484 247 V184 Q484 170 500 170'),flow('M455 367 H741 Q753 367 753 380 H765',True),flow('M610 273 V300 Q610 320 630 320 H765',True),flow('M720 170 H1030',True),flow('M985 388 H1004 Q1017 388 1017 373 V329 Q1017 316 1030 316')]
s += [text(492,294,'Ngữ cảnh từ ảnh',11,'#897397'),text(594,357,'Câu hỏi kiến thức',11,'#897397'),text(807,157,'Chỉ cần phân tích ảnh',11,'#897397')]
# 01 — Input
s += [card(30,203,190,220,'#edddc2'),pill(46,183,34,'01','#f2e8d8','#9a7848'),text(49,239,'Câu hỏi của bạn',17,'#3c3442',600),text(49,261,'Văn bản + ảnh tùy chọn',12),f'<g clip-path="url(#photo)">{image(49,275,152,98,photo)}</g>',text(49,387,'“Có bao nhiêu con chó?”',12,'#5e536b'),text(49,406,'Ví dụ ảnh đính kèm',10,'#8c8294')]
# 02 — Router
s += [card(265,203,190,220,'#dac9ef'),pill(281,183,34,'02'),f'<rect x="285" y="225" width="48" height="48" rx="15" fill="#ffffff" stroke="#ede6f2"/>',image(294,234,30,30,gpt),text(285,301,'GPT Router',19,'#3c3442',600),text(285,324,'Hiểu ý định câu hỏi.',13),text(285,344,'Chọn agent phù hợp.',13),pill(285,372,148,'GPT · định tuyến')]
# 03 — Visual
s += [card(500,63,220,210,'#cfdfeb'),pill(516,43,34,'03','#e3edf5','#5c7a97'),text(520,99,'Visual Agent',18,'#3c3442',600),text(520,119,'Quan sát trước. Hiểu sâu hơn.',11),f'<g clip-path="url(#vision)">{image(520,126,180,100,photo)}</g>', '<rect x="580" y="142" width="59" height="65" rx="5" stroke="#a8f1d3" stroke-width="1.5"/>',pill(520,231,180,'GPT Vision + YOLO','#e8f0f6','#597993')]
# 04 — Research
s += [card(765,280,220,210,'#e4d8ee'),pill(781,260,34,'04'),text(785,316,'Research Agent',18,'#3c3442',600),text(785,337,'Tìm nguồn. Đối chiếu kiến thức.',11),f'<rect x="785" y="352" width="84" height="61" rx="14" fill="#fff" stroke="#eee8f3"/>',image(812,359,30,28,wiki),text(827,403,'Wikipedia',10,'#544a60',500,text_anchor='middle'),f'<rect x="881" y="352" width="84" height="61" rx="14" fill="#fff" stroke="#eee8f3"/>',image(910,360,26,26,arxiv),text(923,403,'arXiv',10,'#544a60',500,text_anchor='middle'),pill(785,435,180,'GPT tổng hợp nguồn')]
# 05 — Output
s += [card(1030,150,180,260,'#f0e6c9'),pill(1046,130,34,'05','#f2e8d8','#9a7848'),'<rect x="1050" y="174" width="44" height="44" rx="14" fill="url(#gold)"/><path d="m1062 196 7 7 13-16" stroke="#84683c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',text(1050,249,'Câu trả lời',19,'#3c3442',600),text(1050,273,'Rõ ràng, có căn cứ.',12),'<rect x="1050" y="291" width="134" height="6" rx="3" fill="#e4dce9"/><rect x="1050" y="306" width="116" height="6" rx="3" fill="#eee7f1"/><rect x="1050" y="321" width="128" height="6" rx="3" fill="#eee7f1"/>',pill(1050,346,48,'[S1]'),pill(1106,346,48,'[S2]'),text(1050,391,'Nguồn + giới hạn',11,'#8c7a95')]
s += [text(30,524,'LangGraph orchestration',11,'#8a7b94'),text(1210,524,'Tuyến nét đứt: tùy theo câu hỏi · Nhấn vào từng agent để khám phá',11,'#8a7b94',text_anchor='end'),'</g></svg>']
(ASSETS/'agents-pipeline.svg').write_text(''.join(s))
print('Built self-contained pipeline SVG:', (ASSETS/'agents-pipeline.svg').stat().st_size, 'bytes')
