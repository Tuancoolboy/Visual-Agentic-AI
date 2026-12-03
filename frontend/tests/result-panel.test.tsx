import {render,screen} from '@testing-library/react';
import {describe,expect,it} from 'vitest';
import {ResultPanel} from '../src/components/ResultPanel';
import type {AnalysisResult} from '../src/lib/api';

function imageResult():AnalysisResult{
 return {run_id:'r',status:'completed',answer:'Dạ, trong ảnh có một nhóm chó đang ngồi trên cỏ.',
  visual:{status:'ok',description:{description:'Dạ, trong ảnh có một nhóm chó đang ngồi trên cỏ.',visible_text:'',topics:[],uncertainties:[]},detection:null,image_width:640,image_height:480,tools_used:['describe_image'],limitations:[]},
  research:null,warnings:[],errors:[],meta:{duration_ms:4600,agents_used:['visual_agent']}};
}

describe('image answers',()=>{
 it('shows an image description once instead of repeating it in a second card',()=>{
  render(<ResultPanel result={imageResult()} conversational/>);
  expect(screen.getAllByText('Dạ, trong ảnh có một nhóm chó đang ngồi trên cỏ.')).toHaveLength(1);
  expect(screen.queryByRole('heading',{name:'Quan sát từ hình ảnh'})).not.toBeInTheDocument();
 });
 it('retains OCR and detection details when the description already appears in the answer',()=>{
  const result=imageResult();
  result.visual!.description!.visible_text='DOG PARK';
  result.visual!.detection={counting:{dog:4},target_class:'dog',target_count:4,detections:[],annotated_image_id:'boxes',model:'YOLO11n',confidence_threshold:.25,iou_threshold:.45};
  render(<ResultPanel result={result} conversational/>);
  expect(screen.getAllByText(result.answer)).toHaveLength(1);
  expect(screen.getByText('DOG PARK')).toBeInTheDocument();
  expect(screen.getByText('4',{exact:true})).toBeInTheDocument();
  expect(screen.getByRole('img',{name:'Ảnh kết quả phát hiện vật thể với bounding box'})).toHaveAttribute('src',expect.stringContaining('/api/runs/r/images/boxes'));
 });
});
