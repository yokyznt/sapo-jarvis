import json
from pathlib import Path

import soundfile as sf

DESTINO = Path(__file__).resolve().parent.parent.parent / "brain" / "tests" / "audio" / "sint"


def main():
    salida = {}
    for sub in ("positivos", "negativos", "dificiles"):
        archivos = sorted((DESTINO / sub).glob("*.wav"))
        total = 0.0
        malos = []
        for a in archivos:
            i = sf.info(str(a))
            total += i.duration
            if i.samplerate != 16000 or i.channels != 1 or i.subtype != "PCM_16":
                malos.append(a.name)
        salida[sub] = {
            "wavs": len(archivos),
            "duracion_s": round(total, 1),
            "duracion_min": round(total / 60, 2),
            "todos_16k_mono_16bit": not malos,
            "incorrectos": malos,
        }
    salida["ok"] = all(v["todos_16k_mono_16bit"] and v["wavs"] > 0 for v in salida.values())
    print(json.dumps(salida, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
