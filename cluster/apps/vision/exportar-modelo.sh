#!/bin/sh
# Genera YOLOv9-s 320 en ONNX si no existe (receta de docs.frigate.video, con commit y pesos fijados).
# Pesos y código de WongKinYiu/yolov9: GPL-3.0.
set -eu
DESTINO=/config/model_cache/yolov9-s-320.onnx
COMMIT=5b1ea9a8b3f0ffe4fe0e203ec6232d788bb3fcff
SHA_PESOS=09bf9ca4adef37944f4406455b5b81b451c1e67307916e4702da68cda4d3e46d
[ -f "$DESTINO" ] && { echo "modelo ya presente"; exit 0; }

mkdir -p /tmp/yolov9 /config/model_cache
cd /tmp/yolov9
python - "$COMMIT" <<'EOF'
import sys, urllib.request
urllib.request.urlretrieve(f"https://github.com/WongKinYiu/yolov9/archive/{sys.argv[1]}.tar.gz", "src.tgz")
urllib.request.urlretrieve(
    "https://github.com/WongKinYiu/yolov9/releases/download/v0.1/yolov9-s-converted.pt", "pesos.pt")
EOF
echo "$SHA_PESOS  pesos.pt" | sha256sum -c -
tar xzf src.tgz --strip-components=1

pip install --quiet --no-cache-dir torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
# requirements.txt de upstream sin torch (ya instalado) y con OpenCV sin interfaz gráfica
grep -v -E '^(torch|torchvision)\b' requirements.txt | sed 's/^opencv-python\b/opencv-python-headless/' > req.txt
pip install --quiet --no-cache-dir -r req.txt "numpy<2" "setuptools<81" onnx==1.18.0 onnxruntime==1.22.1 \
  onnx-simplifier==0.4.36 onnxscript

sed -i "s/ckpt = torch.load(attempt_download(w), map_location='cpu')/ckpt = torch.load(attempt_download(w), map_location='cpu', weights_only=False)/g" models/experimental.py
mv pesos.pt yolov9-s.pt
python export.py --weights yolov9-s.pt --imgsz 320 --simplify --include onnx
# export.py no sale con error si falla el export: exigir el archivo
test -s yolov9-s.onnx
cp yolov9-s.onnx "$DESTINO.tmp"
mv "$DESTINO.tmp" "$DESTINO"
echo "modelo generado en $DESTINO"
