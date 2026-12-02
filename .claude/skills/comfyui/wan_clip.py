"""Genera un clip de prueba con Wan 2.2 TI2V-5B (GGUF Q8) y mide. Corre dentro del pod de ComfyUI.

uso: python wan_clip.py <ancho> <alto> <frames> <pasos> [validar]
"""
import asyncio
import json
import sys
import time
import uuid

import aiohttp

URL = "http://127.0.0.1:8188"
W, H, F, STEPS = (int(x) for x in sys.argv[1:5])
SOLO_VALIDAR = len(sys.argv) > 5

POS = ("A golden retriever runs along a sunny beach at sunset, waves crashing, slow motion, "
       "cinematic tracking shot, shallow depth of field, warm light")
NEG = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，"
       "JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，"
       "手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")

prompt = {
    "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "Wan2.2-TI2V-5B-Q8_0.gguf"}},
    "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_int8_convrot.safetensors",
                                                  "type": "wan", "device": "default"}},
    "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
    "4": {"class_type": "CLIPTextEncode", "inputs": {"text": POS, "clip": ["2", 0]}},
    "5": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["2", 0]}},
    "11": {"class_type": "ModelComputeDtype", "inputs": {"model": ["1", 0], "dtype": "bf16"}},
    "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["11", 0], "shift": 8.0}},
    "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["3", 0], "width": W, "height": H,
                                                              "length": F, "batch_size": 1}},
    "8": {"class_type": "KSampler", "inputs": {"model": ["6", 0], "seed": 42, "steps": STEPS, "cfg": 5.0,
                                               "sampler_name": "uni_pc", "scheduler": "simple",
                                               "positive": ["4", 0], "negative": ["5", 0],
                                               "latent_image": ["7", 0], "denoise": 1.0}},
    "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
    "10": {"class_type": "SaveWEBM", "inputs": {"images": ["9", 0], "filename_prefix": f"bench/wan22/q8-{W}x{H}-{F}f",
                                                "codec": "vp9", "fps": 24.0, "crf": 24.0}},
}


async def main():
    cid = str(uuid.uuid4())
    async with aiohttp.ClientSession() as s:
        ws = await s.ws_connect(f"{URL}/ws?clientId={cid}")
        r = await (await s.post(f"{URL}/api/prompt", json={"prompt": prompt, "client_id": cid})).json()
        pid = r.get("prompt_id")
        if not pid or SOLO_VALIDAR:
            print(json.dumps(r)[:1500])
            return
        t0, first, last, mx = time.perf_counter(), None, None, 0
        while True:
            m = json.loads((await ws.receive(timeout=7200)).data)
            d = m.get("data", {})
            if d.get("prompt_id") not in (pid, None):
                continue
            now = time.perf_counter()
            if m["type"] == "progress" and d.get("node") == "8":
                mx = d["max"]
                first = now if d["value"] == 1 else first
                last = now if d["value"] == d["max"] else last
            elif m["type"] == "execution_error":
                print("ERROR", d.get("exception_message"))
                return
            elif m["type"] == "execution_success":
                break
        sit = (last - first) / (mx - 1) if first and last and mx > 1 else 0
        print(f"wan22 q8 {W}x{H} {F}f {STEPS} pasos: total {now - t0:.0f}s, muestreo {sit * mx:.0f}s ({sit:.2f} s/paso)")


asyncio.run(main())
