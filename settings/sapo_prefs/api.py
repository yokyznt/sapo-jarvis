import os
import tempfile
import threading
from pathlib import Path

from . import __version__, autostart, cable, carpetas, contesta, gemini, ia, lectura, mic, modelos, phone, redes, secrets, store, system, voicetest, whatsapp

ALLOWED_URLS = ("https://aistudio.google.com/", "https://github.com/yokyznt/sapo-jarvis", "https://ai.google.dev/")
LISTEN = {"siempre": True, "palabra": False, "apagado": False, "ptt": False}


class Api:
    def __init__(self, run_key: str = autostart.RUN_KEY, run_name: str = autostart.NAME, meter: mic.Meter | None = None, voice_test: voicetest.VoiceTest | None = None):
        self._meter = meter or mic.Meter()
        self._voice_test = voice_test or voicetest.VoiceTest()
        self._run_key = run_key
        self._run_name = run_name
        self._lock = threading.Lock()
        self._login = ia.Login()
        self._models = modelos.Models()
        self._frame = None

    def state(self) -> dict:
        try:
            store.drop_legacy()
        except OSError:
            pass
        cfg = {**store.effective(), **store.lists()}
        return {
            "config": cfg,
            "accessories": system.accessories(),
            "notch_widgets": system.notch_widgets(),
            "ia": ia.state(),
            "clip_folders": self._clip_folders(),
            "monitors": system.monitors(),
            "devices": system.audio_devices(),
            "voices": {"local": system.LOCAL_VOICES, "gemini": system.STEADY_VOICES},
            "has_key": secrets.has_key(),
            "env_key": bool(os.environ.get("GEMINI_API_KEY")),
            "startup": self._startup(cfg),
            "models": self._models.state(),
            "phone": phone.state(),
            "notice_apps": store.notice_apps(),
            "whatsapp": whatsapp.state(),
            "reading": lectura.state(),
            "answers": contesta.state(),
            "voice_off": (store.home() / "oido_apagado").is_file(),
            "maximized": bool(self._frame and self._frame.maximized()),
            "about": {"version": __version__, "home": str(store.home()), "config": str(store.config_path())},
        }

    def _startup(self, cfg: dict | None = None) -> dict:
        cfg = cfg or store.effective()
        reg = autostart.get(self._run_key, self._run_name)
        command = cfg["startup"]["command"] or reg or autostart.default_command()
        return {"enabled": reg is not None and not autostart.blocked(self._run_key, self._run_name), "command": command, "available": autostart.command_ok(command), "found": autostart.found()}

    def set(self, section: str, key: str, value) -> dict:
        try:
            with self._lock:
                return {"ok": True, "value": store.update(section, key, value)}
        except (KeyError, ValueError) as e:
            return {"ok": False, "error": str(e).strip("'")}
        except OSError:
            return {"ok": False, "error": "No pude guardar el archivo de configuración."}

    def set_list(self, name: str, value) -> dict:
        try:
            with self._lock:
                return {"ok": True, "value": store.update_list(name, value)}
        except (KeyError, ValueError) as e:
            return {"ok": False, "error": str(e).strip("'")}
        except OSError:
            return {"ok": False, "error": "No pude guardar el archivo de configuración."}

    def ia_add(self, code: str) -> dict:
        try:
            with self._lock:
                ia.add(code or "")
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError:
            return {"ok": False, "error": "Windows no pudo cifrar o guardar la cuenta."}
        return {"ok": True, "ia": ia.state()}

    def ia_remove(self, account_id: str) -> dict:
        try:
            with self._lock:
                ia.remove(account_id or "")
        except OSError:
            return {"ok": False, "error": "No pude quitar la cuenta."}
        return {"ok": True, "ia": ia.state()}

    def ia_state(self) -> dict:
        return {"ok": True, "ia": ia.state()}

    def ia_login(self, name: str) -> dict:
        try:
            self._login.start(name)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError:
            return {"ok": False, "error": "No pude crear la carpeta de la cuenta."}
        return {"ok": True, "login": self._login.view()}

    def ia_login_state(self) -> dict:
        return {"ok": True, "login": self._login.view(), "ia": ia.state()}

    def ia_login_code(self, code: str) -> dict:
        try:
            self._login.code(code)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True}

    def ia_login_cancel(self) -> dict:
        self._login.stop()
        return {"ok": True}

    def ia_command(self, provider: str) -> dict:
        try:
            return {"ok": True, "command": ia.command(provider)}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def set_listen(self, mode: str) -> dict:
        if mode not in LISTEN:
            return {"ok": False, "error": "modo de escucha inválido"}
        try:
            with self._lock:
                store.update_many([("voice", "listen", mode), ("brain", "ambient", LISTEN[mode])])
        except OSError:
            return {"ok": False, "error": "No pude guardar el archivo de configuración."}
        return {"ok": True, "value": mode, "ambient": LISTEN[mode]}

    def win(self, action: str) -> dict:
        if self._frame is None or action not in ("min", "max", "close"):
            return {"ok": False}
        return {"ok": True, "maximized": self._frame.act(action)}

    def win_state(self) -> dict:
        return {"maximized": bool(self._frame and self._frame.maximized())}

    def win_drag(self, edge: str = "caption") -> bool:
        return bool(self._frame and self._frame.drag(edge))

    def save_key(self, key: str) -> dict:
        try:
            secrets.save_key(key or "")
        except ValueError:
            return {"ok": False, "error": "Eso no parece una llave. Cópiala completa desde AI Studio."}
        except OSError:
            return {"ok": False, "error": "Windows no pudo cifrar o guardar la llave."}
        return {"ok": True, "has_key": True}

    def models_state(self) -> dict:
        return self._models.state()

    def models_start(self) -> dict:
        with self._lock:
            return self._models.start()

    def setup_key(self, key: str) -> dict:
        try:
            key = secrets.clean_key(key or "")
        except ValueError:
            return {"ok": False, "status": "bad", "error": "Eso no parece una llave. Cópiala completa desde AI Studio."}
        status, message = gemini.probe(key)
        if status not in ("ok", "limit"):
            return {"ok": False, "status": status, "error": message.replace(key, "•••")}
        saved = self.save_key(key)
        return {**saved, "status": status, "message": message.replace(key, "•••")}

    def delete_key(self) -> dict:
        try:
            secrets.delete_key()
        except OSError:
            return {"ok": False, "error": "No pude borrar la llave."}
        return {"ok": True, "has_key": False}

    def test_key(self) -> dict:
        key = secrets.load_key() or os.environ.get("GEMINI_API_KEY")
        if not key:
            return {"ok": False, "message": "Primero pega una llave."}
        ok, message = gemini.test_key(key)
        return {"ok": ok, "message": message.replace(key, "•••")}

    def check_command(self, command: str) -> bool:
        return isinstance(command, str) and autostart.command_ok(command)

    def set_autostart(self, enabled: bool, command: str) -> dict:
        try:
            command = store.validate("startup", "command", command)
        except ValueError as e:
            return {"ok": False, "error": str(e), "startup": self._startup()}
        try:
            with self._lock:
                store.update("startup", "command", command)
                if enabled:
                    if not autostart.command_ok(command):
                        store.update("startup", "autostart", False)
                        autostart.remove(self._run_key, self._run_name)
                        return {"ok": False, "error": "No encuentro ese programa. Revisa la ruta.", "startup": self._startup()}
                    autostart.set(command, self._run_key, self._run_name)
                else:
                    autostart.remove(self._run_key, self._run_name)
                store.update("startup", "autostart", bool(enabled))
        except OSError:
            return {"ok": False, "error": "Windows no me dejó cambiar el inicio automático.", "startup": self._startup()}
        return {"ok": True, "startup": self._startup()}

    def reading_set(self, key: str, value) -> dict:
        try:
            with self._lock:
                return {"ok": True, "reading": lectura.update(key, value)}
        except (OSError, ValueError, TypeError):
            return {"ok": False, "error": "No pude guardar ese cambio.", "reading": lectura.state()}

    def answers_state(self) -> dict:
        return contesta.state()

    def answers_set(self, key: str, value) -> dict:
        try:
            with self._lock:
                return {"ok": True, "answers": contesta.update(key, value)}
        except (OSError, ValueError, TypeError):
            return {"ok": False, "error": "No pude guardar ese cambio.", "answers": contesta.state()}

    def whatsapp_state(self) -> dict:
        return whatsapp.state()

    def whatsapp_order(self, op: str) -> dict:
        try:
            whatsapp.order(op)
        except (OSError, ValueError):
            return {"ok": False, "error": "No pude avisarle al Sapo."}
        return {"ok": True}

    def network_open(self, name: str) -> dict:
        try:
            redes.enter(name)
        except (KeyError, TypeError, OSError):
            return {"ok": False, "error": "No pude abrirla."}
        return {"ok": True}

    def phone_state(self) -> dict:
        return phone.state()

    def phone_pair(self) -> dict:
        try:
            with self._lock:
                code = phone.new_code()
        except OSError:
            return {"ok": False, "error": "Windows no pudo cifrar o guardar el código."}
        return {"ok": True, **code, "ips": phone.local_ips(), "port": phone.PORT}

    def phone_cancel(self) -> dict:
        try:
            with self._lock:
                phone.cancel_code()
        except OSError:
            return {"ok": False, "error": "No pude cancelar el código."}
        return {"ok": True}

    def phone_revoke(self, tid: str) -> dict:
        try:
            with self._lock:
                found = phone.revoke(tid)
        except OSError:
            return {"ok": False, "error": "No pude revocar ese celular."}
        if not found:
            return {"ok": False, "error": "Ese celular ya no estaba vinculado.", "phone": phone.state()}
        return {"ok": True, "phone": phone.state()}

    def mic_level(self, name: str | None = None) -> dict:
        if name is None:
            name = store.effective()["voice"]["mic"]
        return self._meter.level(name if isinstance(name, str) else "")

    def mic_stop(self) -> dict:
        self._meter.stop()
        return {"ok": True}

    def test_voice(self) -> dict:
        return self._voice_test.start()

    def test_voice_stop(self) -> dict:
        return self._voice_test.stop()

    def test_voice_state(self) -> dict:
        return self._voice_test.state()

    def try_notice(self, source: str) -> dict:
        line = cable.reach()
        if line is None:
            return {"ok": False, "error": "Abre el sapo para probar el aviso."}
        try:
            line.send({"type": "try_notice", "source": str(source)})
            line.read(0.4)
        except OSError:
            return {"ok": False, "error": "El sapo no contestó."}
        finally:
            line.close()
        return {"ok": True}

    def devices(self) -> dict:
        return system.audio_devices()

    def notch_place(self) -> dict:
        pc = store.effective()["pc"]
        return {k: pc[k] for k in ("notch", "notch_pos")}

    def _clip_folders(self) -> dict:
        found = {m: carpetas.default(m) for m in ("obs", "native", "medal", "gamebar")}
        return {m: str(p) if p else "" for m, p in found.items()}

    def _clip_folder(self) -> Path | None:
        clips = store.effective()["clips"]
        if clips["folder"]:
            return Path(os.path.expandvars(clips["folder"])).expanduser()
        return carpetas.default(clips["method"])

    def pick_clip_folder(self) -> dict:
        if self._frame is None:
            return {"ok": False, "error": "No pude abrir el selector de carpetas."}
        start = self._clip_folder()
        while start and not start.is_dir() and start != start.parent:
            start = start.parent
        chosen = self._frame.pick_folder(str(start) if start and start.is_dir() else "")
        if not chosen:
            return {"ok": True, "value": None}
        try:
            with tempfile.TemporaryFile(dir=chosen):
                pass
        except OSError:
            return {"ok": False, "error": "Windows no deja guardar en esa carpeta. Elige otra."}
        return self.set("clips", "folder", chosen)

    def open_clip_folder(self) -> dict:
        folder = self._clip_folder()
        if folder is None or not folder.is_dir():
            return {"ok": False, "error": "Esa carpeta todavía no existe. Se crea con el primer clip."}
        os.startfile(str(folder))
        return {"ok": True}

    def open_url(self, url: str) -> bool:
        if isinstance(url, str) and url.startswith(ALLOWED_URLS):
            os.startfile(url)
            return True
        return False

    def open_folder(self) -> bool:
        home = store.home()
        home.mkdir(parents=True, exist_ok=True)
        os.startfile(str(home))
        return True
