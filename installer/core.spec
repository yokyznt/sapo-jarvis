import filecmp
import os

from PyInstaller.utils.hooks import collect_all, collect_submodules

brain = os.path.abspath(os.path.join(SPECPATH, "..", "brain"))

FUERA = [
    "tkinter", "pytest", "_pytest", "IPython", "matplotlib", "setuptools", "pkg_resources", "pip",
    "faster_whisper", "ctranslate2", "av", "tokenizers", "huggingface_hub", "hf_xet", "fsspec", "onnxruntime",
    "cryptography", "PIL._avif", "PIL.AvifImagePlugin", "PIL._imagingtk", "PIL._imagingcms",
]
SOLO_CEREBRO = ["neonize", "phonenumbers", "pypdf", "segno", "winrt", "soundcard", "uiautomation", "pycaw", "google", "magic", "Crypto", "bs4", "PIL"]
SOLO_VOZ = ["sherpa_onnx"]
SOBRAN = ("arm64", "32bit")


def junta(*paquetes):
    datas, binaries, hidden = [], [], []
    for pkg in paquetes:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hidden += h
    return datas, binaries, hidden


def program(name, script, paquetes, hidden, fuera):
    datas, binaries, extra = junta(*paquetes)
    a = Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[brain],
        binaries=binaries,
        datas=datas + [(os.path.join(brain, "sapo", "prompts"), os.path.join("sapo", "prompts"))],
        hiddenimports=hidden + extra + collect_submodules("websockets"),
        excludes=FUERA + fuera,
        runtime_hooks=[os.path.join(SPECPATH, "ligero.py")],
        noarchive=False,
    )
    exe = EXE(
        PYZ(a.pure),
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        console=True,
        icon=os.path.join(SPECPATH, "..", "pc", "icon.ico"),
        upx=False,
    )
    return a, exe


def limpia(entradas):
    hondas = {}
    for dest, src, _ in entradas:
        if os.path.dirname(dest):
            hondas.setdefault(os.path.basename(dest).lower(), []).append(src)
    out = []
    for dest, src, kind in entradas:
        base = os.path.basename(dest).lower()
        if base.startswith("libportaudio") and any(s in base for s in SOBRAN):
            continue
        if base.endswith((".lib", ".h", ".pyi")):
            continue
        if not os.path.dirname(dest) and base.endswith(".dll") and any(filecmp.cmp(src, otra, shallow=False) for otra in hondas.get(base, ())):
            continue
        out.append((dest, src, kind))
    return out


modulos = collect_submodules("sapo")
brain_a, brain_exe = program(
    "sapo-brain",
    "entry_brain.py",
    ("soundcard", "sounddevice", "_sounddevice_data", "winrt", "neonize", "segno"),
    [m for m in modulos if not m.startswith("sapo.voice")] + ["pycaw.pycaw", "comtypes.stream", "_cffi_backend"],
    SOLO_VOZ,
)
voice_a, voice_exe = program(
    "sapo-voice",
    "entry_voice.py",
    ("sherpa_onnx", "sounddevice", "_sounddevice_data"),
    [m for m in modulos if m.startswith("sapo.voice")] + ["_cffi_backend"],
    SOLO_CEREBRO,
)

coll = COLLECT(
    brain_exe,
    limpia(brain_a.binaries),
    limpia(brain_a.datas),
    voice_exe,
    limpia(voice_a.binaries),
    limpia(voice_a.datas),
    upx=False,
    name="core",
)
