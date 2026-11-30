from PIL import Image
import pytest

np=pytest.importorskip('numpy')
onnx=pytest.importorskip('onnx')
pytest.importorskip('onnxruntime')

from app.onnx_yolo import OnnxYolo


def model_fixture(tmp_path):
    # 64x64 letterboxed input from a 100x50 image: scale .64, top padding 16.
    # Two overlapping dog boxes and one cat box must yield one dog + one cat.
    output=np.array([[[32,33,32],[32,32,32],[32,32,32],[16,16,16],
                      [.1,.1,.85],[.9,.8,.1]]],dtype=np.float32)
    graph=onnx.helper.make_graph([
        onnx.helper.make_node('Constant',[],['output0'],value=onnx.numpy_helper.from_array(output))],
        'fixture',[onnx.helper.make_tensor_value_info('images',onnx.TensorProto.FLOAT,[1,3,64,64])],
        [onnx.helper.make_tensor_value_info('output0',onnx.TensorProto.FLOAT,[1,6,3])])
    model=onnx.helper.make_model(graph,opset_imports=[onnx.helper.make_opsetid('',17)])
    model.ir_version=9
    model.metadata_props.add(key='names',value="{0: 'cat', 1: 'dog'}")
    path=tmp_path/'fixture.onnx'
    onnx.save(model,path)
    image=tmp_path/'image.png'
    Image.new('RGB',(100,50),'white').save(image)
    return path,image


def test_onnx_decodes_boxes_and_removes_same_class_overlap(tmp_path):
    model,image=model_fixture(tmp_path)
    detector=OnnxYolo(model)
    found=detector.predict_detections(image,conf=.6,iou=.45)
    assert [d.class_name for d in found]==['dog','cat']
    assert found[0].confidence==pytest.approx(.9)
    assert found[0].bbox_xyxy==pytest.approx([25,12.5,75,37.5])
    assert detector.names=={0:'cat',1:'dog'}


def test_onnx_empty_detection_is_valid_and_threshold_applies(tmp_path):
    model,image=model_fixture(tmp_path)
    assert OnnxYolo(model).predict_detections(image,conf=.99,iou=.45)==[]


def test_onnx_rejects_missing_class_metadata(tmp_path):
    model,_=model_fixture(tmp_path)
    graph=onnx.load(model)
    del graph.metadata_props[:]
    onnx.save(graph,model)
    with pytest.raises(ValueError):
        OnnxYolo(model)


def test_nms_uses_unclipped_boxes_at_image_boundary(tmp_path):
    path,image=model_fixture(tmp_path)
    # Source boxes [-100,10,20,30] and [0,10,20,30] overlap at IoU 1/6.
    # Clipping before NMS incorrectly makes both [0,10,20,30], suppressing one.
    output=np.array([[[-25.6,6.4],[28.8,28.8],[76.8,12.8],[12.8,12.8],
                      [.1,.1],[.9,.8]]],dtype=np.float32)
    model=onnx.load(path)
    model.graph.node[0].attribute[0].t.CopyFrom(onnx.numpy_helper.from_array(output))
    model.graph.output[0].type.tensor_type.shape.dim[2].dim_value=2
    onnx.save(model,path)
    result=OnnxYolo(path).predict_detections(image,conf=.6,iou=.45)
    assert len(result)==2
    assert result[0].bbox_xyxy==pytest.approx([0,10,20,30])
