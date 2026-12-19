import json
from pathlib import Path

S = Path(__file__).resolve().parent / "salida"
nombres = {"v1": "metricas_v1", "cand16": "metricas_c16", "cand16d": "metricas_c16d", "cand24": "metricas_c24"}
sal = {"decision": "se mantiene v1 como oye_sapo.onnx: ningun candidato supera la meta ni a v1 con claridad", "modelos": {}}
for k, f in nombres.items():
    sal["modelos"][k] = json.loads((S / (f + ".json")).read_text(encoding="utf-8"))
(S / "metricas.json").write_text(json.dumps(sal, ensure_ascii=False, indent=1), encoding="utf-8")
