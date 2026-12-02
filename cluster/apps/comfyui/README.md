# ComfyUI

ComfyUI en la **RTX 3070 (8 GB, Ampere)** de `k3s-node-1`, con la GPU compartida por time-slicing (Plex y
Ollama también la usan). Todo el estado vive en el volumen NFS `homelab-storage/comfyui` (Proxmox,
`02-pv-pvc.yaml`): código, entorno de Python, extensiones, modelos, workflows y salidas. Rehecho el
2026-10-03 tras recrear el pool (ver `docs/PENDIENTES.md`).

| Archivo | Qué hace |
|---|---|
| `00-deployment.yaml` | Solo arranca `main.py` con `--use-sage-attention --cache-ram 6 --enable-assets` (imagen pública `nvidia/cuda`, que trae gcc/nvcc para Triton). No instala nada. |
| `custom-nodes/homelab_asset_subfolder/` | Parche propio montado por ConfigMap (`kustomization.yaml`): agrega el subfolder a `/api/assets` para que «Insert as node» desde Media Assets apunte a la imagen correcta. Lo aplica Flux al mergear (el hash del ConfigMap reinicia el deployment). |
| `06-job-build-env.yaml` | Construye/actualiza el entorno: ComfyUI a la última release `v*`, Python 3.12 (uv, en `/app/.python`), PyTorch 2.14 + CUDA 13.0, SageAttention 2.2 compilado para sm_86, extensiones usadas por los workflows (las demás a `custom_nodes/.disabled`). Lock en `venv/requirements.lock`. |
| `07-job-download-models.yaml` | Descarga los modelos con verificación SHA256 (Civitai con el token de `secret-civitai.sops.yaml`). Idempotente. |
| `05-job-prepare-workspace.yaml` | Estructura de carpetas (solo si hay `Permission denied`). |
| `08-smartgallery.yaml` | Galería de las salidas (SmartGallery) en `galeria.danielriquelme.cl`. Ver [Galería](#galería). |
| `secret-smartgallery.sops.yaml` | `ADMIN_PASSWORD` (login de la galería) y `SECRET_KEY` (sesiones). Lo descifra y aplica Flux (`solo-flux/`), igual que `secret-civitai.sops.yaml`. |

## Actualizar

El deployment tiene `replicas: 1` en git: sin suspender la Kustomization, Flux lo vuelve a levantar en ≤10 min,
a mitad de la reconstrucción del entorno.

```bash
F=~/.cache/flux-plan/bin/flux
$F suspend ks comfyui
kubectl -n comfyui scale deploy/comfyui --replicas=0
kubectl delete job -n comfyui comfyui-build-env --ignore-not-found
kubectl apply -f cluster/apps/comfyui/06-job-build-env.yaml && kubectl -n comfyui logs -f job/comfyui-build-env
$F resume ks comfyui          # reaplica git: vuelve a 1 réplica
```

El Job no está en `kustomization.yaml` (Flux no lo gestiona), por eso se aplica a mano. Versiones fijadas en el Job:
`TORCH_VERSION` (2.14.1, rueda `cu130`: el driver 580 del nodo soporta CUDA 13 y con `cu128` ComfyUI apaga los
kernels de comfy-kitchen), `SAGEATTENTION_REF`. Las extensiones se instalan desde git en su última versión (`CUSTOM_NODES`); para
agregar una que use un workflow nuevo, sumarla a esa lista (o instalarla con el Manager y luego a la lista).

## Modelos

Inventario y decisiones en `models/MODELOS-COMFYUI.md` (en el volumen). Base única: **CyberRealistic
Z-Image Turbo v9.0 en INT8 ConvRot** con su codificador de texto INT8. En la serie 30 (sin fp8 por
hardware) INT8 ConvRot, nativo desde ComfyUI 0.27, rinde 1,5–2× más que fp8. Evitar nvfp4/mxfp8 (solo
Blackwell/Ada) y modelos que no caben en 8 GB (Krea 2, FLUX.2 dev).

Crear LoRAs de personaje a partir de imágenes del propio Z-Image Turbo: [`LORAS-PERSONAJES.md`](LORAS-PERSONAJES.md).

### LoRAs y trigger words

ComfyUI no lee las trigger words: si el LoRA tiene una, hay que escribirla en el prompt positivo; si
no, el LoRA se aplica más débil o no se nota. Al agregar un LoRA al Job, sacar la palabra de
`trainedWords` en `https://civitai.com/api/v1/model-versions/<modelVersionId>` y anotarla aquí. Dentro
de ComfyUI, el clic derecho → «Show info» del Power Lora Loader (rgthree) también la muestra.

| Archivo (`loras/`) | Trigger | Fuerza | Notas |
|---|---|---|---|
| `woman037-zimage.safetensors` | `woman037` | 1.0 | personaje |
| `woman992-ZIT.safetensors` | `woman992` | 1.0 | personaje |
| `Purple_grainy_zit.safetensors` | — | 1.0 | grano, desenfoque de bordes, color apagado; el autor usa euler/simple |
| `grainscape_zimage.safetensors` | — | 0.85–0.9 | película B/N tipo Tri-X, grano fuerte |
| `AnalogRedmond_zit.safetensors` | `AnalogRedmAF` | 1.0 | foto analógica; `detailed`, `minimalist`, `colorful` o `black and white` orientan el resultado |

El workflow `z-image-turbo---upscaling` nunca funcionó (requiere SeedVR2, Florence2, UltimateSDUpscale y
controlnet_aux, no instalados). Los originales de los workflows previos al cambio de modelos están en
`user/default/workflows-originales-20261003/`.

## Acceso

`comfyui.danielriquelme.cl` está detrás de **Cloudflare Access** (app «Homelab admin», política
`BlockAllbyMe`): login con código enviado al correo, sesión de 24 h.

Desde la casa o el tailnet conviene entrar directo, sin pasar por Cloudflare: cada imagen (PNG de ~4 MB)
sale a internet y vuelve por el túnel. `04-service-nodeport.yaml` expone el puerto 30188 (sin login):

- **LAN:** `http://192.168.1.131:30188` (k3s-node-1, donde corre el pod)
- **LAN por nombre:** `http://comfyui.lan` (Ingress; requiere la línea de `/etc/hosts` de la sección Galería)
- **Tailscale:** `http://k3s-node-1-k3s:30188`

El navegador trata cada URL como un sitio distinto: los ajustes del frontend guardados en `localStorage`
no se comparten (los workflows sí, viven en el servidor).

## Galería

[SmartGallery](https://github.com/biagiomaf/smart-comfyui-gallery) (`08-smartgallery.yaml`) muestra `output/`
con el prompt, modelo, LoRA y workflow de cada imagen; permite favoritos, estrellas, colecciones y mover o
borrar en lote. Funciona aunque ComfyUI esté apagado. Detalles:

- **Acceso:** `galeria.danielriquelme.cl`, login con usuario `admin` y la contraseña de
  `sops -d cluster/apps/comfyui/secret-smartgallery.sops.yaml`. Debe estar además en la app «Homelab admin»
  de Cloudflare Access (el túnel tiene comodín: sin Access, el Ingress queda público).
- **LAN:** `http://galeria.lan` (Ingress; requiere `192.168.1.131 galeria.lan comfyui.lan` en `/etc/hosts`).
- **LAN/tailnet:** `http://192.168.1.131:30189` o `http://k3s-node-1-k3s:30189` (NodePort, sin pasar por
  Cloudflare; pide el mismo login de SmartGallery).
- **Estado:** base SQLite, miniaturas y zips en `smartgallery/` del mismo volumen.
- **Workflows del remix:** el sidecar `sync-workflows` copia cada minuto `user/default/workflows/` de ComfyUI
  a la biblioteca del remix como `comfyui_<nombre>.json` (editarlos en ComfyUI, no en la galería).
- **Arranque:** indexa todo antes de abrir el puerto (~7 archivos/s); el startup probe da 30 min.
- **Nodo:** solo `k3s-node-1`: NumPy de la imagen exige x86-64-v2 y `k3s-node-2`/`-3` son VMs con CPU
  genérica de KVM.
- **Borrado:** definitivo (sin `DELETE_TO`); se recupera desde los snapshots diarios de sanoid.

**Carpetas por fecha:** los `SaveImage` de los workflows guardados usan `filename_prefix` =
`%date:yyyy-MM-dd%/<nombre>`; el frontend lo reemplaza con la fecha local del navegador al encolar. En
workflows nuevos, usar el mismo patrón. Los prefijos anteriores quedaron en
`user/default/workflows-antes-fecha-20261005/`.

## GPU compartida

Time-slicing no reparte VRAM: si Plex transcodifica o Ollama tiene un modelo cargado mientras ComfyUI
genera, ComfyUI descarga parte del modelo a RAM (más lento) o puede quedarse sin memoria. Ver uso con
`kubectl -n ollama-stack exec deploy/ollama -- nvidia-smi`.

## gpu-unlock (tensor cores a velocidad completa)

NVIDIA limita a la mitad los tensor cores de las GeForce en FP16/BF16/TF32 con acumulación FP32.
[gpu-unlock](https://github.com/Zagitta/gpu-unlock) quita ese límite al arrancar node-1, antes de que cargue el driver
stock (580). Lo instala el rol Ansible `nvidia_gpu` (tag `gpu_unlock`); se comprueba con
`sudo journalctl -k -b | grep gpu_unlock` en node-1 (debe decir `unlocked`). Medido el 2026-12-02 en la RTX 3070:

| Prueba | Antes | Después |
|---|---:|---:|
| GEMM BF16 (acum. FP32) | 42.4 TFLOPS | 73.6 TFLOPS (+74 %) |
| GEMM FP16 (acum. FP32) | 37.7 TFLOPS | 72.7 TFLOPS (+93 %) |
| GEMM TF32 | 20.9 TFLOPS | 35.6 TFLOPS (+70 %) |
| GEMM FP16 con acum. FP16 (`--fast fp16_accumulation`) | 65.2 TFLOPS | 65.6 TFLOPS |
| SDPA BF16 (2×24×4096×128) | 10.27 ms | 6.20 ms (−40 %) |
| MOSSImage INT8, 896×576, 25 pasos (8 trabajos reales ×2) | 0.563 s/paso | 0.513 s/paso (−9 %) |

MOSS gana poco porque sus pesos son INT8 y la atención va con SageAttention (int8), que no tenían el límite. Los
modelos bf16/fp16 sin cuantizar (Z-Image, SDXL, Flux bf16) son los que más ganan. Con el desbloqueo, la acumulación
FP32 ya es más rápida que `--fast fp16_accumulation`, que además pierde precisión: se quitó del deployment el 2026-12-02.

**Qué cabe en 8 GB:** un modelo que no cabe entero corre con offload y pierde más de lo que gana el desbloqueo
(Dirty-MossV2 bf16 de 10 GB: 0.95 s/paso contra 0.505 en INT8). MOSS y Krea 2 en bf16 no caben (9.9 y 25 GB); de
lo nuevo, en bf16 solo caben los Anima (2B/2.9B, 4–5.7 GB) y los SDXL/Illustrious (6.8 GB).

**Acelerar INT8 (MOSS), medido el 2026-12-02:** muestrea al 100 % de SM y topado en 220 W, así que manda la
energía. EasyCache (`reuse_threshold` 0.2) baja de 0.505 a 0.39 s/paso (−23 %, revisar calidad); subir el límite a
242 W (`nvidia-smi -pl 242`) solo da −3 % con +10 % de consumo y 83 °C, no vale la pena; `TorchCompileModel` falla
con el offload asíncrono (`'torch.Stream' object has no attribute 'cuda_stream'`).

Para desactivarlo: borrar `/etc/default/grub.d/90-gpu-unlock.cfg` en node-1, `sudo update-grub` y reiniciar la VM
(drain + `qm shutdown 102` / `qm start 102`), y poner `gpu_unlock_enabled: false` en el rol.

## Video (Wan 2.2 TI2V-5B)

Texto o imagen → video a 24 fps con `Wan2.2-TI2V-5B-Q8_0.gguf` (UnetLoaderGGUF), `umt5_xxl_int8_convrot` (CLIPLoader
tipo `wan`) y `wan2.2_vae`; descarga en `07-job-download-models.yaml`. El fp16 de 10 GB no cabe. Plantilla probada:
`.claude/skills/comfyui/wan_clip.py` (ModelSamplingSD3 shift 8, KSampler uni_pc/simple, 20 pasos, CFG 5).

- **`ModelComputeDtype` = bf16 después del loader:** corre más rápido con gpu-unlock que en fp16. Con
  `--fast fp16_accumulation` (ya quitado) el kernel fp16 de comfy_kitchen fallaba en Wan (`cutlass_fp16_linear: K mismatch`).
- Medido el 2026-12-02 (Ollama sin modelo cargado; VRAM ~7.2 GB, 86 °C): 832×480 · 49 frames (2 s) = 82 s en
  total (2.1 s/paso); 1280×704 · 121 frames (5 s) = 7 min 45 s (17.6 s/paso).

## Problemas comunes

- **Pod en Init `check-env`:** falta el entorno → ejecutar `06-job-build-env.yaml`.
- **"no available server" tras el login:** pod no listo (`kubectl -n comfyui logs deploy/comfyui`) o WebSocket
  `/ws` bloqueado.
