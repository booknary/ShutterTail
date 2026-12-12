# YOLOX-S

Official COCO model from Megvii YOLOX release `0.1.1rc0`:
https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx

SHA256: `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`
Size: 35,858,002 bytes. ShutterTail does not redistribute these weights. The [YOLOX repository license](../licenses/YOLOX-LICENSE.txt) is Apache-2.0. We found no explicit confirmation for redistribution of the pretrained weights in [issue 1865](https://github.com/Megvii-BaseDetection/YOLOX/issues/1865) or [issue 1915](https://github.com/Megvii-BaseDetection/YOLOX/issues/1915). Check upstream terms for your use.

After confirmation, the app fetches this file directly from the official release, checks the size and SHA-256 and stores it under `%LOCALAPPDATA%\ShutterTail\models`. For offline use, place the verified file in `models` next to the executable. Do not include that folder when sharing the app.

CPU input: float32 BGR NCHW, 640×640, top-left resize/pad with 114, no normalization.
Bird category: COCO index 14. Output boxes require grid/stride decoding.
Preprocessing/postprocessing follows the official ONNX example, implemented with Pillow and NumPy.
Detection scans the whole frame and four overlapping 60% quadrants, score 0.20.
Duplicate suppression keeps the largest area first (confidence breaks equal-area ties):
IoU >= 0.45 or intersection / smaller box area >= 0.85. Slight overlaps remain separate.
This general object detector may miss small/distant birds or produce false detections; all boxes are editable.
