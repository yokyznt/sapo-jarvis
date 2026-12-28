import io
import json
import logging
import mimetypes
import os
import sys
import threading
from pathlib import Path

MEDIA = (
    ("imageMessage", "[foto]"),
    ("videoMessage", "[video]"),
    ("ptvMessage", "[video]"),
    ("audioMessage", "[audio]"),
    ("documentMessage", "[documento]"),
    ("stickerMessage", "[sticker]"),
    ("lottieStickerMessage", "[sticker]"),
    ("contactMessage", "[contacto]"),
    ("locationMessage", "[ubicación]"),
    ("liveLocationMessage", "[ubicación]"),
    ("pollCreationMessage", "[encuesta]"),
    ("pollCreationMessageV3", "[encuesta]"),
)
WRAPPERS = ("ephemeralMessage", "viewOnceMessage", "viewOnceMessageV2", "documentWithCaptionMessage", "deviceSentMessage", "editedMessage")
SERVERS = ("s.whatsapp.net", "lid", "g.us")
MAX_MEDIA = 15 * 1024 * 1024
BATCH = 200


def body(msg, depth: int = 0) -> str:
    if depth < 4:
        for name in WRAPPERS:
            if msg.HasField(name):
                return body(getattr(msg, name).message, depth + 1)
    if msg.conversation:
        return msg.conversation
    if msg.HasField("extendedTextMessage"):
        return msg.extendedTextMessage.text
    for name, label in MEDIA:
        if msg.HasField(name):
            part = getattr(msg, name)
            extra = getattr(part, "caption", "") or getattr(part, "fileName", "")
            return f"{label} {extra}".strip()
    return ""


def bare(user: str, server: str) -> str:
    return f"{user.split(':')[0].split('.')[0]}@{server}" if user and server in SERVERS else ""


def bare_text(jid: str) -> str:
    user, _, server = str(jid or "").partition("@")
    return bare(user, server)


def bare_jid(jid) -> str:
    return bare(jid.User, jid.Server)


def seconds(value: int) -> int:
    return int(value // 1000) if value > 10**11 else int(value)


def qr_svg(data: bytes) -> str:
    import segno

    out = io.BytesIO()
    segno.make_qr(data).save(out, kind="svg", xmldecl=False, svgns=True, omitsize=True, border=2, dark="#000", light="#fff")
    return out.getvalue().decode("utf-8")


class Worker:
    def __init__(self, folder: Path, out):
        self.folder = folder
        self.out = out
        self.lock = threading.Lock()
        self.client = None

    def emit(self, ev: str, **data) -> None:
        line = json.dumps({"ev": ev, **data}, ensure_ascii=False)
        with self.lock:
            self.out.write(line + "\n")
            self.out.flush()

    def batches(self, ev: str, items: list) -> None:
        for i in range(0, len(items), BATCH):
            self.emit(ev, items=items[i : i + BATCH])

    def on_message(self, _client, m) -> None:
        src = m.Info.MessageSource
        chat, alt = bare_jid(src.Chat), ""
        if not chat:
            return
        text = body(m.Message)
        if not text:
            return
        if not src.IsGroup:
            alt = bare_jid(src.RecipientAlt if src.IsFromMe else src.SenderAlt)
        name = "" if src.IsFromMe else m.Info.Pushname
        item = {"id": m.Info.ID, "chat": chat, "alt": alt, "sender": bare_jid(src.Sender), "name": name, "mine": bool(src.IsFromMe), "ts": seconds(m.Info.Timestamp), "text": text}
        self.emit("msgs", items=[item], live=True)

    def on_history(self, _client, ev) -> None:
        data = ev.Data
        self.batches("lids", [[bare_text(x.lidJID), bare_text(x.pnJID)] for x in data.phoneNumberToLidMappings])
        self.batches("names", [[bare_text(p.ID), p.pushname] for p in data.pushnames if p.pushname])
        chats, msgs = [], []
        for conv in data.conversations:
            chat = bare_text(conv.ID)
            if not chat:
                continue
            chats.append({"jid": chat, "name": conv.name, "ts": seconds(conv.conversationTimestamp or conv.lastMsgTimestamp), "unread": int(conv.unreadCount)})
            for h in conv.messages:
                web = h.message
                text = body(web.message)
                if not text:
                    continue
                mine = bool(web.key.fromMe)
                sender = bare_text(web.participant or web.key.participant) or ("" if mine else chat)
                msgs.append({"id": web.key.ID, "chat": chat, "alt": "", "sender": sender, "name": web.pushName, "mine": mine, "ts": seconds(web.messageTimestamp), "text": text})
        self.batches("chats", chats)
        self.batches("msgs", msgs)

    def book(self) -> None:
        try:
            self.emit("me", jid=bare_jid(self.client.get_me().JID))
        except Exception as e:
            self.emit("warn", text=type(e).__name__)
        try:
            people = []
            for c in self.client.contact.get_all_contacts():
                name = c.Info.FullName or c.Info.FirstName or c.Info.BusinessName or c.Info.PushName
                if name:
                    people.append([bare_jid(c.JID), name, bool(c.Info.FullName or c.Info.FirstName)])
            self.batches("contacts", people)
        except Exception as e:
            self.emit("warn", text=type(e).__name__)
        try:
            self.batches("chats", [{"jid": bare_jid(g.JID), "name": g.GroupName.Name, "ts": 0, "unread": -1} for g in self.client.get_joined_groups()])
        except Exception as e:
            self.emit("warn", text=type(e).__name__)

    def on_connected(self, _client, _ev) -> None:
        self.emit("on", me=getattr(getattr(self.client, "me", None), "PushName", "") or "")
        threading.Thread(target=self.book, daemon=True).start()

    def send(self, op: dict) -> None:
        from neonize.utils import build_jid

        user, _, server = str(op.get("jid") or "").partition("@")
        try:
            if server not in SERVERS or not op.get("text"):
                raise ValueError("destino")
            res = self.client.send_message(build_jid(user, server), str(op["text"]))
            self.emit("sent", op=op.get("id"), ok=True, mid=res.ID, ts=seconds(res.Timestamp))
        except Exception as e:
            self.emit("sent", op=op.get("id"), ok=False, error=type(e).__name__)

    def parcel(self, path: Path):
        ext, light = path.suffix.lower(), path.stat().st_size <= MAX_MEDIA
        try:
            if light and ext in (".jpg", ".jpeg", ".png", ".webp"):
                return self.client.build_image_message(str(path))
            if light and ext == ".mp4":
                return self.client.build_video_message(str(path))
            if light and ext in (".mp3", ".m4a", ".ogg", ".opus"):
                return self.client.build_audio_message(str(path))
        except Exception as e:
            self.emit("warn", text=type(e).__name__)
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return self.client.build_document_message(str(path), title=path.name, filename=path.name, mimetype=mime)

    def send_file(self, op: dict) -> None:
        from neonize.utils import build_jid

        user, _, server = str(op.get("jid") or "").partition("@")
        path = Path(str(op.get("path") or ""))
        try:
            if server not in SERVERS or not path.is_absolute() or not path.is_file():
                raise ValueError("destino")
            res = self.client.send_message(build_jid(user, server), self.parcel(path))
            self.emit("sent", op=op.get("id"), ok=True, mid=res.ID, ts=seconds(res.Timestamp))
        except Exception as e:
            self.emit("sent", op=op.get("id"), ok=False, error=type(e).__name__)

    def leave(self, forget: bool) -> None:
        if forget:
            try:
                self.client.logout()
            except Exception as e:
                self.emit("warn", text=type(e).__name__)
        self.emit("bye", forget=forget)
        os._exit(0)

    def listen(self, stream) -> None:
        for line in stream:
            try:
                op = json.loads(line)
            except ValueError:
                continue
            kind = op.get("op") if isinstance(op, dict) else None
            if kind == "send":
                self.send(op)
            elif kind == "file":
                self.send_file(op)
            elif kind in ("stop", "logout"):
                self.leave(kind == "logout")
        self.leave(False)

    def run(self, stream) -> None:
        from neonize import events as ev
        from neonize.client import NewClient
        from neonize.proto.waCompanionReg.WAWebProtobufsCompanionReg_pb2 import DeviceProps

        self.folder.mkdir(parents=True, exist_ok=True)
        props = DeviceProps(os="Sapo", platformType=DeviceProps.DESKTOP, requireFullSync=False)
        self.client = NewClient(str(self.folder / "sesion.db"), props=props)
        on = self.client.event
        on(ev.ConnectedEv)(self.on_connected)
        on(ev.MessageEv)(self.on_message)
        on(ev.HistorySyncEv)(self.on_history)
        on(ev.DisconnectedEv)(lambda *_: self.emit("off"))
        on(ev.LoggedOutEv)(lambda *_: self.emit("out"))
        on(ev.TemporaryBanEv)(lambda *_: self.emit("ban"))
        on(ev.ClientOutdatedEv)(lambda *_: self.emit("old"))
        on.qr(lambda _c, data: self.emit("qr", svg=qr_svg(data)))
        threading.Thread(target=self.listen, args=(stream,), daemon=True).start()
        self.client.connect()


def main(folder: str) -> None:
    logging.disable(logging.CRITICAL)
    out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    sink = os.open(os.devnull, os.O_WRONLY)
    os.dup2(sink, 1)
    os.dup2(sink, 2)
    worker = Worker(Path(folder), out)
    stream = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
    try:
        worker.run(stream)
    except Exception as e:
        worker.emit("fail", error=type(e).__name__)
    os._exit(1)


if __name__ == "__main__":
    main(sys.argv[1])
