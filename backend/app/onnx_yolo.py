"""YOLO11 CPU inference using ONNX Runtime and Pillow, without PyTorch."""
import ast
from pathlib import Path

import numpy as np
from PIL import Image

from app.schemas import Detection


class OnnxYolo:
    def __init__(self, path: Path):
        import onnxruntime as ort
        options=ort.SessionOptions()
        options.intra_op_num_threads=1
        options.inter_op_num_threads=1
        options.enable_cpu_mem_arena=False
        self.session=ort.InferenceSession(str(path),sess_options=options,providers=['CPUExecutionProvider'])
        inputs=self.session.get_inputs()
        if len(inputs)!=1 or inputs[0].type!='tensor(float)':
            raise ValueError('Expected one FP32 image input')
        shape=inputs[0].shape
        if len(shape)!=4 or shape[:2]!=[1,3] or any(type(v) is not int or v<=0 or v>1024 for v in shape[2:]):
            raise ValueError('Expected fixed batch-one NCHW image dimensions')
        self.input_name=inputs[0].name
        self.height,self.width=shape[2:]
        raw=self.session.get_modelmeta().custom_metadata_map.get('names','')
        if not raw or len(raw)>16000:
            raise ValueError('Missing class metadata')
        names=ast.literal_eval(raw)
        if not isinstance(names,dict) or not names or len(names)>1000 or set(names)!=set(range(len(names))) or any(not isinstance(v,str) or not v for v in names.values()):
            raise ValueError('Invalid class metadata')
        self.names=names

    def predict_detections(self, path: Path, *, conf: float, iou: float) -> list[Detection]:
        if not 0<=conf<=1 or not 0<=iou<=1:
            raise ValueError('Invalid confidence or IoU threshold')
        with Image.open(path) as source:
            image=source.convert('RGB')
        ratio=min(self.width/image.width,self.height/image.height)
        resized=(round(image.width*ratio),round(image.height*ratio))
        left=round((self.width-resized[0])/2-.1)
        top=round((self.height-resized[1])/2-.1)
        canvas=Image.new('RGB',(self.width,self.height),(114,114,114))
        canvas.paste(image.resize(resized,Image.Resampling.BILINEAR),(left,top))
        tensor=np.asarray(canvas,dtype=np.float32).transpose(2,0,1)[None]/255.
        output=self.session.run(None,{self.input_name:np.ascontiguousarray(tensor)})[0]
        if output.ndim!=3 or output.shape[0]!=1 or output.shape[1]!=4+len(self.names) or not np.isfinite(output).all():
            raise ValueError('Expected YOLO11 raw detection output')
        rows=output[0].T
        classes=rows[:,4:].argmax(axis=1)
        scores=rows[np.arange(len(rows)),classes+4]
        selected=np.flatnonzero(scores>=conf)
        if not len(selected):
            return []
        if (scores[selected]>1).any():
            raise ValueError('Invalid model confidence')
        selected=selected[np.argsort(-scores[selected])[:3000]]
        raw_boxes=rows[selected,:4]
        boxes=np.empty_like(raw_boxes)
        boxes[:,0]=(raw_boxes[:,0]-raw_boxes[:,2]/2-left)/ratio
        boxes[:,1]=(raw_boxes[:,1]-raw_boxes[:,3]/2-top)/ratio
        boxes[:,2]=(raw_boxes[:,0]+raw_boxes[:,2]/2-left)/ratio
        boxes[:,3]=(raw_boxes[:,1]+raw_boxes[:,3]/2-top)/ratio
        labels,confidence=classes[selected],scores[selected]
        remaining=np.flatnonzero((boxes[:,2]>boxes[:,0]) & (boxes[:,3]>boxes[:,1]))
        kept=[]
        while len(remaining) and len(kept)<300:
            current=remaining[0]
            kept.append(current)
            rest=remaining[1:]
            if not len(rest):
                break
            intersection=np.maximum(0,np.minimum(boxes[current,2:],boxes[rest,2:])-np.maximum(boxes[current,:2],boxes[rest,:2])).prod(axis=1)
            area=(boxes[current,2]-boxes[current,0])*(boxes[current,3]-boxes[current,1])
            areas=(boxes[rest,2]-boxes[rest,0])*(boxes[rest,3]-boxes[rest,1])
            overlaps=intersection/np.maximum(area+areas-intersection,1e-9)
            remaining=rest[(labels[rest]!=labels[current]) | (overlaps<=iou)]
        # Match YOLO ordering: suppress using full boxes, then clip to the image.
        boxes[:,[0,2]]=boxes[:,[0,2]].clip(0,image.width)
        boxes[:,[1,3]]=boxes[:,[1,3]].clip(0,image.height)
        return [Detection(class_name=self.names[int(labels[k])],confidence=float(confidence[k]),
            bbox_xyxy=[float(v) for v in boxes[k]]) for k in kept
            if boxes[k,2]>boxes[k,0] and boxes[k,3]>boxes[k,1]]
