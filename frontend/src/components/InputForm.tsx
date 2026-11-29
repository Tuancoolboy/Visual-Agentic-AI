import { useEffect, useRef, useState } from 'react';
import type { DailyUsage } from '../lib/api';
import { Paperclip, X, Network, ChevronDown, Send, LoaderCircle } from 'lucide-react';

type Props = { usage?: DailyUsage | null; busy: boolean; onSubmit: (form: FormData) => void; question: string; setQuestion: (value: string) => void };

export function InputForm({ usage, busy, onSubmit, question, setQuestion }: Props) {
 const exhausted = usage?.remaining === 0;
 const [image, setImage] = useState<File | null>(null);
 const [preview, setPreview] = useState('');
 const [language, setLanguage] = useState('vi');
 const [agent, setAgent] = useState('both');
 const [error, setError] = useState('');
 const fileRef = useRef<HTMLInputElement>(null);
 const textareaRef = useRef<HTMLTextAreaElement>(null);
 useEffect(() => { textareaRef.current?.focus(); }, []);
 useEffect(() => {
  if (!image) { setPreview(''); return; }
  const url = URL.createObjectURL(image);
  setPreview(url);
  return () => URL.revokeObjectURL(url);
 }, [image]);
 useEffect(() => {
  const field = textareaRef.current;
  if (field) { field.style.height = 'auto'; field.style.height = `${Math.min(field.scrollHeight || 44, 160)}px`; }
 }, [question]);
 function selectImage(file?: File) {
  if (!file) return;
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) { setError('Chọn ảnh JPEG, PNG hoặc WebP.'); return; }
  if (file.size > 10 * 1024 * 1024) { setError('Ảnh phải nhỏ hơn hoặc bằng 10 MiB.'); return; }
  setImage(file); setError('');
 }
 return <form className="composer-shell" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (!busy) selectImage(e.dataTransfer.files[0]); }} onSubmit={e => {
  e.preventDefault();
  if (!question.trim() || busy || exhausted) return;
  const form = new FormData();
  form.set('question', question.trim());
  form.set('language', language);
  form.set('sources', agent === 'both' ? 'wikipedia,arxiv' : agent);
  if (image) form.set('image', image);
  setError(''); onSubmit(form);
 }}>
  <div className="composer-inner">
   <input id="image-upload" ref={fileRef} aria-label="Chọn ảnh" type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" disabled={busy} onChange={e => selectImage(e.target.files?.[0])}/>
   {image && <div className="selected-image"><img src={preview || undefined} alt="Ảnh đã chọn"/><span>{image.name}</span><button type="button" aria-label="Xóa ảnh" disabled={busy} onClick={() => { setImage(null); if (fileRef.current) fileRef.current.value = ''; }}><X size={15}/></button></div>}
   <label htmlFor="question" className="sr-only">Câu hỏi của bạn</label>
   <textarea ref={textareaRef} id="question" className="composer-textarea" value={question} onChange={e => setQuestion(e.target.value)} disabled={busy} maxLength={4000} placeholder="Bạn muốn tìm hiểu điều gì?" rows={2} onKeyDown={e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && e.keyCode !== 229) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); }
   }}/>
   <div className="composer-toolbar">
    <div className="toolbar-group">
     <button type="button" className="tool-btn" disabled={busy} onClick={() => fileRef.current?.click()} title="Đính kèm ảnh JPEG, PNG hoặc WebP · tối đa 10 MiB"><Paperclip size={14}/><span>Đính kèm</span></button>
     <div className="agent-select tool-btn tool-btn--tinted"><Network size={14} aria-hidden="true"/><select aria-label="Chọn agent" value={agent} disabled={busy} onChange={e => setAgent(e.target.value)}><option value="wikipedia">Wiki</option><option value="arxiv">arXiv</option><option value="both">Cả hai</option></select><ChevronDown size={12} aria-hidden="true"/></div>
    </div>
    <div className="toolbar-group">
     <select className="language-select" aria-label="Ngôn ngữ trả lời" value={language} disabled={busy} onChange={e => setLanguage(e.target.value)}><option value="vi">Tiếng Việt</option><option value="en">English</option></select>
     <button className="send-btn" aria-label="Gửi câu hỏi" disabled={!question.trim() || busy || exhausted} type="submit">{busy ? <LoaderCircle size={14} className="spin"/> : <Send size={14}/>}<span>{busy ? 'Đang gửi' : 'Gửi'}</span></button>
    </div>
   </div>
   {error && <p className="field-error" role="alert">{error}</p>}
  </div>
 </form>;
}
