"""Recrea trabajos de ComfyUI y mide el muestreo. Corre dentro del pod (localhost:8188).

extract N   -> guarda los últimos N trabajos completados en /tmp/bench/jobs.json
run TAG [REPS] -> re-encola cada trabajo idéntico (salida en output/bench/TAG/), mide tiempos
"""
import asyncio
import json
import os
import sys
import time
import uuid

import aiohttp

URL = "http://127.0.0.1:8188"
DIR = "/tmp/bench"


async def extract(n):
    async with aiohttp.ClientSession() as s:
        jobs = (await (await s.get(f"{URL}/api/jobs?limit={n * 3}")).json())["jobs"]
        out = []
        for j in jobs:
            if j["status"] != "completed" or len(out) >= n:
                continue
            h = (await (await s.get(f"{URL}/api/history/{j['id']}")).json())[j["id"]]
            out.append({
                "id": j["id"],
                "prompt": h["prompt"][2],
                "outputs": h["prompt"][4],
                "orig_s": (j["execution_end_time"] - j["execution_start_time"]) / 1000,
                "file": f"{j['preview_output']['subfolder']}/{j['preview_output']['filename']}",
            })
    os.makedirs(DIR, exist_ok=True)
    json.dump(out, open(f"{DIR}/jobs.json", "w"))
    for o in out:
        types = sorted({n["class_type"] for n in o["prompt"].values()})
        print(o["id"][:8], f"{o['orig_s']:.1f}s", o["file"], " ".join(t for t in types if "Sampler" in t or "Loader" in t))


async def run_one(s, job, tag, rep):
    prompt = json.loads(json.dumps(job["prompt"]))
    # PATCH=easycache:0.2 | compile: inserta un nodo entre el UNETLoader y quien use su MODEL
    patch = os.environ.get("PATCH")
    if patch:
        uid = next(k for k, n in prompt.items() if n["class_type"] == "UNETLoader")
        for n in prompt.values():
            for k, v in n["inputs"].items():
                if v == [uid, 0]:
                    n["inputs"][k] = ["9001", 0]
        if patch.startswith("easycache"):
            prompt["9001"] = {"class_type": "EasyCache", "inputs": {
                "model": [uid, 0], "reuse_threshold": float(patch.split(":")[1]),
                "start_percent": 0.15, "end_percent": 0.95, "verbose": False}}
        else:
            prompt["9001"] = {"class_type": "TorchCompileModel", "inputs": {"model": [uid, 0], "backend": "inductor"}}
    unet = os.environ.get("UNET")
    for n in prompt.values():
        if unet and n["class_type"] == "UNETLoader":
            n["inputs"]["unet_name"] = unet
        if "filename_prefix" in n["inputs"]:
            base = os.path.basename(str(n["inputs"]["filename_prefix"]))
            n["inputs"]["filename_prefix"] = f"bench/{tag}/{job['id'][:8]}-r{rep}-{base}"
    # Vacía la caché de nodos (sin descargar modelos) para que el muestreo corra de nuevo.
    await s.post(f"{URL}/api/free", json={"free_memory": True, "unload_models": False})
    cid = str(uuid.uuid4())
    ws = await s.ws_connect(f"{URL}/ws?clientId={cid}")
    r = await (await s.post(f"{URL}/api/prompt", json={"prompt": prompt, "client_id": cid,
                                                         "partial_execution_targets": job["outputs"]})).json()
    pid = r.get("prompt_id")
    if not pid:
        print("ERROR", r)
        return None
    t0 = None
    prog = {}
    while True:
        msg = await ws.receive(timeout=1800)
        if msg.type != aiohttp.WSMsgType.TEXT:
            continue
        m = json.loads(msg.data)
        d = m.get("data", {})
        if d.get("prompt_id") not in (pid, None):
            continue
        now = time.perf_counter()
        if m["type"] == "execution_start":
            t0 = now
        elif m["type"] == "progress":
            p = prog.setdefault(d["node"], {"max": d["max"], "first": None, "last": None})
            if d["value"] == 1:
                p["first"] = now
            if d["value"] == d["max"]:
                p["last"] = now
        elif m["type"] == "execution_error":
            print("ERROR", d.get("exception_message"))
            await ws.close()
            return None
        elif m["type"] == "execution_success" or (m["type"] == "executing" and d.get("node") is None):
            total = now - t0
            break
    await ws.close()
    sit = [(p["last"] - p["first"]) / (p["max"] - 1) for p in prog.values()
           if p["first"] and p["last"] and p["max"] > 1]
    return total, sit


async def run(tag, reps):
    jobs = json.load(open(f"{DIR}/jobs.json"))
    res = []
    async with aiohttp.ClientSession() as s:
        for rep in range(reps):
            for job in jobs:
                r = await run_one(s, job, tag, rep)
                if r is None:
                    continue
                total, sit = r
                res.append({"id": job["id"], "rep": rep, "total": total, "s_it": sit})
                print(f"{tag} r{rep} {job['id'][:8]} total {total:6.2f}s  s/it {' '.join(f'{x:.3f}' for x in sit)}",
                      flush=True)
    json.dump(res, open(f"{DIR}/res-{tag}.json", "w"))


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        asyncio.run(extract(int(sys.argv[2])))
    else:
        asyncio.run(run(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2))
