import csv
import json
import random
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SINT = AQUI.parent.parent / "brain" / "tests" / "audio" / "sint"
VOZ_FUERA = "es_ES-davefx-medium"
FRAC = 0.2


def voces(csv_ruta):
    d = {}
    with open(csv_ruta, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            d[r["archivo"]] = r["voz"]
    return d


def elegir(archivos, vz, rng):
    n = round(len(archivos) * FRAC)
    fuera = [a for a in archivos if vz.get(a) == VOZ_FUERA]
    resto = [a for a in archivos if vz.get(a) != VOZ_FUERA]
    rng.shuffle(resto)
    extra = max(0, n - len(fuera))
    return sorted(fuera + resto[:extra]), sorted(fuera)


def main():
    rng = random.Random(2024)
    vp = voces(SINT / "manifest.csv")
    vd2 = voces(SINT / "manifest_dificiles2.csv")
    sal = {"voz_fuera": VOZ_FUERA, "test": {}, "test_voz_fuera": {}}
    for carpeta, vz in (("positivos", vp), ("negativos", {}), ("dificiles", {}), ("dificiles2", vd2)):
        archivos = sorted(p.name for p in (SINT / carpeta).glob("*.wav"))
        t, tv = elegir(archivos, vz, rng)
        sal["test"][carpeta] = t
        sal["test_voz_fuera"][carpeta] = tv
        print(carpeta, len(archivos), "test", len(t), "voz_fuera", len(tv))
    (AQUI / "salida" / "split.json").write_text(json.dumps(sal, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
