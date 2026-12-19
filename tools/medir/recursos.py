import argparse
import json
import subprocess
import time

import psutil

NW = 0x08000000
CLAVES = ("godot", "sapo-brain", "sapo-voice", "sapo.exe", "sapopreferencias")


def es_sapo(p):
    try:
        txt = (p.info["name"] or "") + " " + " ".join(p.info["cmdline"] or [])
    except Exception:
        return False
    t = txt.lower()
    if "ollama" in t:
        return False
    return any(k in t for k in CLAVES)


def nvsmi(args):
    try:
        r = subprocess.run(["nvidia-smi"] + args, capture_output=True, text=True, timeout=10, creationflags=NW)
        return r.stdout
    except Exception:
        return ""


def gpu_sm(pids):
    out = nvsmi(["pmon", "-c", "1", "-s", "u"])
    res = {}
    for ln in out.splitlines():
        c = ln.split()
        if len(c) >= 5 and c[1].isdigit() and int(c[1]) in pids:
            v = c[3]
            res[int(c[1])] = float(v) if v.replace(".", "").isdigit() else 0.0
    if res:
        return res
    out = nvsmi(["--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"])
    r = {}
    for ln in out.splitlines():
        x = ln.split(",")[0].strip()
        if x.isdigit() and int(x) in pids:
            r[int(x)] = 0.0
    return r


def prom(l):
    return round(sum(l) / len(l), 2) if l else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=int, default=60)
    a = ap.parse_args()
    n = psutil.cpu_count() or 1
    procs = {}
    vivos = {}
    cpu_tot, ram_tot, gpu = [], [], []
    for i in range(a.segundos):
        t0 = time.time()
        if i % 10 == 0:
            for p in psutil.process_iter(["name", "cmdline"]):
                if p.pid not in vivos and es_sapo(p):
                    try:
                        p.cpu_percent(None)
                        vivos[p.pid] = p
                    except Exception:
                        continue
        ram = 0
        cpu = 0.0
        for pid, p in list(vivos.items()):
            try:
                c = p.cpu_percent(None) / n
                rss = p.memory_info().rss
            except Exception:
                vivos.pop(pid, None)
                continue
            d = procs.setdefault(pid, {"nombre": p.info["name"], "pid": pid, "r": [], "c": []})
            d["c"].append(c)
            d["r"].append(rss)
            cpu += c
            ram += rss
        if i:
            cpu_tot.append(cpu)
        ram_tot.append(ram / 1048576)
        if vivos and i % 5 == 0:
            gpu.append(sum(gpu_sm(set(vivos)).values()))
        time.sleep(max(0, 1 - (time.time() - t0)))
    out = {
        "cpu_prom": prom(cpu_tot), "cpu_max": round(max(cpu_tot), 2) if cpu_tot else 0,
        "ram_mb": round(max(ram_tot), 1) if ram_tot else 0, "gpu_prom": prom(gpu),
        "procesos": [{"nombre": d["nombre"], "pid": d["pid"], "ram_mb": round(prom(d["r"]) / 1048576, 1), "cpu_prom": prom(d["c"])} for d in procs.values()],
    }
    print(json.dumps(out, ensure_ascii=False))


main()
