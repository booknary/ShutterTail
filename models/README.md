# YOLOX-S

Official COCO model from Megvii YOLOX release `0.1.1rc0`:
https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx

SHA256: `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`
Size: 35,858,002 bytes. License: Apache-2.0, included in `licenses/YOLOX-LICENSE.txt`.

CPU input: float32 BGR NCHW, 640×640, top-left resize/pad with 114, no normalization.
Bird category: COCO index 14. Output boxes require grid/stride decoding.
Preprocessing/postprocessing follows the official ONNX example, implemented with Pillow and NumPy.
Detection scans the whole frame and four overlapping 60% quadrants, score 0.20.
Duplicate suppression keeps the largest area first (confidence breaks equal-area ties):
IoU >= 0.45 or intersection / smaller box area >= 0.85. Slight overlaps remain separate.
This general object detector may miss small/distant birds or produce false detections; all boxes are editable.
