import base64
import json
import urllib.error
import urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"


def probe(key: str, timeout: float = 12) -> tuple[str, str]:
    req = urllib.request.Request(URL, headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return "wait", "Google todavía no reconoce la llave. Si es nueva, puede tardar un minuto en activarse."
        if e.code in (400, 403):
            return "bad", "Google dice que la llave no es válida o no tiene permiso."
        if e.code == 429:
            return "limit", "La llave funciona pero llegó al límite gratis; espera un rato."
        return "net", f"Google respondió con un error ({e.code})."
    except (urllib.error.URLError, TimeoutError, OSError):
        return "net", "No pude conectar con Google. Revisa tu internet."
    except ValueError:
        return "net", "Respuesta rara de Google."
    models = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]
    flash = any("flash" in m for m in models)
    return "ok", f"Funciona. {len(models)} modelos disponibles" + ("." if flash else ", pero no veo Gemini Flash.")


def test_key(key: str, timeout: float = 12) -> tuple[bool, str]:
    status, message = probe(key, timeout)
    return status == "ok", message


TTS_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TTS_MODELS = ("gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-lite-tts")
RATE = 24000


class VoiceError(Exception):
    pass


def _rate(mime: str) -> int:
    for part in mime.split(";"):
        part = part.strip()
        if part.startswith("rate="):
            try:
                return int(part[5:])
            except ValueError:
                break
    return RATE


def wav_bytes(pcm: bytes, rate: int = RATE) -> bytes:
    pcm = pcm[: len(pcm) // 2 * 2]
    head = b"RIFF" + (36 + len(pcm)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little")
    head += (1).to_bytes(2, "little") + (1).to_bytes(2, "little") + rate.to_bytes(4, "little") + (rate * 2).to_bytes(4, "little")
    head += (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" + len(pcm).to_bytes(4, "little")
    return head + pcm


def synth_wav(key: str, voice: str, text: str, timeout: float = 25, models: tuple[str, ...] = TTS_MODELS) -> bytes:
    body = json.dumps({
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}},
    }).encode("utf-8")
    last = "Google no devolvió audio."
    for model in models:
        req = urllib.request.Request(TTS_URL.format(model=model), data=body, method="POST", headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise VoiceError("Google dice que la llave no es válida o no tiene permiso.") from None
            last = "Llegaste al límite gratis; espera un rato." if e.code == 429 else f"Google respondió con un error ({e.code})."
            continue
        except (urllib.error.URLError, TimeoutError, OSError):
            raise VoiceError("No pude conectar con Google. Revisa tu internet.") from None
        except ValueError:
            last = "Respuesta rara de Google."
            continue
        try:
            part = next(p for p in data["candidates"][0]["content"]["parts"] if "inlineData" in p)
            raw = base64.b64decode(part["inlineData"]["data"])
            mime = part["inlineData"].get("mimeType", "")
        except (KeyError, IndexError, StopIteration, TypeError, ValueError):
            last = "Google no devolvió audio."
            continue
        if raw[:4] == b"RIFF":
            return raw
        if len(raw) < 480:
            continue
        return wav_bytes(raw, _rate(mime))
    raise VoiceError(last)
