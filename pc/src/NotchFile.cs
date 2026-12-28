using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    sealed record Held(string Id, string Name, string Kind, string About, string State, string Note, bool Private, List<string> Formats, List<(string Id, string Name)> Chats);
    sealed record Pill(Rect2 R, string Label, string Icon, Action Act);

    const float FilePad = 14f, FileW = 540f, FileHead = 58f, ChipH = 32f, Swallowed = 0.62f;
    static readonly (string Id, string Name)[] Nets = { ("discord", "Discord"), ("telegram", "Telegram"), ("instagram", "Instagram"), ("messenger", "Messenger"), ("x", "X") };

    Held _file, _nextFile;
    string _fileView = "";
    float _fileAge, _fileLeft;
    int _fileRev;

    public bool Filed => _file != null;
    bool Swallowing => _file != null && _file.State == "opening";

    static string KindIcon(string kind) => kind switch
    {
        "image" => "image", "video" => "film", "audio" => "music", "archive" => "archive", "folder" => "folder", "pdf" or "word" or "text" or "book" => "file-text", _ => "file",
    };

    public void Swallow()
    {
        _file = new Held("", "", "other", "", "opening", "", false, new(), new());
        _nextFile = null;
        _fileView = "";
        _fileAge = 0f;
        _fileLeft = 12f;
        _fileRev++;
    }

    public void ShowFile(JsonElement root)
    {
        static string S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        var state = S(root, "state");
        if (state == "closed")
        {
            DropFile();
            return;
        }
        var formats = new List<string>();
        if (root.TryGetProperty("formats", out var fs) && fs.ValueKind == JsonValueKind.Array)
            foreach (var f in fs.EnumerateArray()) if (f.ValueKind == JsonValueKind.String && formats.Count < 14) formats.Add(f.GetString());
        var chats = new List<(string, string)>();
        if (root.TryGetProperty("chats", out var cs) && cs.ValueKind == JsonValueKind.Array)
            foreach (var c in cs.EnumerateArray()) if (c.ValueKind == JsonValueKind.Object && chats.Count < 8) chats.Add((S(c, "id"), S(c, "name")));
        var next = new Held(S(root, "id"), S(root, "name"), S(root, "kind"), S(root, "about"), state, S(root, "note"), root.TryGetProperty("private", out var p) && p.ValueKind == JsonValueKind.True, formats, chats);
        if (Swallowing && _fileAge < Swallowed) _nextFile = next;
        else PutFile(next);
    }

    void PutFile(Held next)
    {
        _file = next;
        _nextFile = null;
        _fileView = next.State == "chats" ? "send" : "";
        _fileAge = 0f;
        _fileLeft = next.State == "busy" ? 3600f : 40f;
        _fileRev++;
    }

    void DropFile()
    {
        if (_file == null) return;
        _file = _nextFile = null;
        _fileRev++;
    }

    void StepFile(float dt)
    {
        if (_file == null) return;
        _fileAge += dt;
        if (Swallowing && _nextFile != null && _fileAge >= Swallowed) PutFile(_nextFile);
        if (_kind == NotchKind.File && !_hover && _in.Under == NotchKind.Idle) _fileLeft -= dt;
        if (_fileLeft <= 0f) DropFile();
    }

    void Order(string act, string to = "", string net = "") => Out?.Invoke(new Dictionary<string, object> { ["type"] = "file", ["do"] = act, ["id"] = _file?.Id ?? "", ["to"] = to, ["net"] = net });

    void Look(string view)
    {
        _fileView = view;
        _fileLeft = 40f;
        _fileRev++;
    }

    float Flow(List<Pill> into, IEnumerable<(string Label, string Icon, Action Act)> items, float y)
    {
        float x0 = (W - FileW) * _ax + FilePad, x = x0, end = x0 + FileW - FilePad * 2f;
        foreach (var (label, icon, act) in items)
        {
            var said = Fit(label, 190f, 14);
            float w = Width(said, 14) + 24f + (icon.Length > 0 ? 21f : 0f);
            if (x > x0 && x + w > end)
            {
                x = x0;
                y += ChipH + 8f;
            }
            into.Add(new Pill(new Rect2(x, y, w, ChipH), said, icon, act));
            x += w + 8f;
        }
        return y + ChipH;
    }

    IEnumerable<(string, string, Action)> FormatChips()
    {
        foreach (var f in _file.Formats)
        {
            var to = f;
            yield return (f == "carpeta" ? "Descomprimir" : f == "zip" ? "Comprimir en ZIP" : f.ToUpperInvariant(), f is "carpeta" or "zip" ? "archive" : "", () => Order("convert", to));
        }
    }

    IEnumerable<(string, string, Action)> ChatChips()
    {
        if (_file.Chats.Count == 0) yield return ("Conectar WhatsApp", "message-square", () => Order("send", "", "whatsapp"));
        foreach (var (id, name) in _file.Chats)
        {
            var to = id;
            yield return (name, "message-square", () => Order("send", to, "whatsapp"));
        }
    }

    static IEnumerable<(string, string, Action)> NetChips(Action<string> pick)
    {
        foreach (var (id, name) in Nets)
        {
            var net = id;
            yield return (name, "send", () => pick(net));
        }
    }

    float FileBody(List<Pill> chips, out float second)
    {
        float y = Row + FileHead;
        second = 0f;
        if (_file.State == "busy") return y + 14f;
        if (_fileView == "convert") return Flow(chips, FormatChips(), y + 22f) + FilePad;
        if (_fileView == "send")
        {
            second = Flow(chips, ChatChips(), y + 22f) + 10f;
            return Flow(chips, NetChips(n => Order("share", "", n)), second + 22f) + FilePad;
        }
        return y + AskBtn + FilePad;
    }

    Vector2 FileLayout() => _file == null ? _size : Swallowing ? DropSize : new Vector2(FileW, FileBody(new List<Pill>(), out _));

    void PaintFile(Rect2 r, Vector2 c, float a)
    {
        if (_file == null) return;
        if (Swallowing)
        {
            PaintCrate(r, a, Mathf.Clamp(_fileAge / Swallowed, 0f, 1f));
            return;
        }
        var close = new Rect2(r.End.X - 34f, 6f, 28f, Row - 12f);
        var head = new Rect2(r.Position, new Vector2(r.Size.X - 34f, Row));
        bool busy = _file.State == "busy";
        switch (_in.Under)
        {
            case NotchKind.Listening: PaintListening(head, c, a); break;
            case NotchKind.Thinking when !busy: PaintThinking(head, c, a); break;
            case NotchKind.Speaking or NotchKind.Say: PaintText(head, c, a); break;
            default:
                Ico(_file.State == "done" ? "check" : _file.State == "error" ? "x" : _fileView == "convert" ? "rotate-ccw" : _fileView == "send" ? "send" : "archive", c, 17f, new Color(_file.State == "done" ? Tummy : _file.State == "error" ? Warn : Red, a));
                Mid(c.X + 20f, Row * 0.5f, _file.State == "done" ? "Listo" : _file.State == "error" ? "No se pudo" : _fileView == "convert" ? "¿A qué lo paso?" : _fileView == "send" ? "¿A dónde lo mando?" : busy ? "Voy" : "¿Qué hago con esto?", new Color(Colors.White, a), 15);
                break;
        }
        Hit(close, () => { Order("close"); DropFile(); }, a, 8);
        Ico("x", close.GetCenter(), 15f, new Color(Soft, a));
        float x0 = r.Position.X + FilePad, w = r.Size.X - FilePad * 2f;
        var card = new Rect2(x0, Row, w, FileHead - 10f);
        Round(card, 12, new Color(Tile, Tile.A * a));
        Ico(_file.Private ? "lock" : KindIcon(_file.Kind), new Vector2(x0 + 23f, card.GetCenter().Y), 20f, new Color(_file.Private ? Amber : Colors.White, a));
        float tx = x0 + 45f, tw = w - 58f;
        Mid(tx, card.Position.Y + 16f, Fit(_file.Name, tw, 14), new Color(Colors.White, a), 14);
        var under = _file.Note.Length > 0 ? _file.Note : _file.Private ? "Parece privado: no se lo paso a la IA" : _file.About;
        Mid(tx, card.Position.Y + 34f, Fit(under, tw, 12), new Color(_file.State switch { "done" => Tummy, "error" => Warn, _ => Soft }, a), 12, true);
        if (busy)
        {
            var rail = new Rect2(x0, card.End.Y + 8f, w, 4f);
            Round(rail, 2, new Color(Tile, Tile.A * a));
            float run = w * 0.28f, t = 0.5f - 0.5f * Mathf.Cos(_time * 2.6f);
            Round(new Rect2(x0 + (w - run) * t, rail.Position.Y, run, 4f), 2, new Color(Red, a));
            return;
        }
        var chips = new List<Pill>();
        FileBody(chips, out float second);
        float top = Row + FileHead;
        if (_fileView.Length == 0)
        {
            float unit = (w - 24f) / 10f;
            AskButton(new Rect2(x0, top, unit * 3.4f, AskBtn), "sparkles", "¿Qué hay dentro?", _file.Private ? () => { } : () => Order("ask"), a, !_file.Private);
            AskButton(new Rect2(x0 + unit * 3.4f + 8f, top, unit * 2.4f, AskBtn), "rotate-ccw", "Convertir", () => Look("convert"), a);
            AskButton(new Rect2(x0 + unit * 5.8f + 16f, top, unit * 2.1f, AskBtn), "send", "Mandar", () => Look("send"), a);
            AskButton(new Rect2(x0 + unit * 7.9f + 24f, top, unit * 2.1f, AskBtn), "folder", "Verlo", () => Order("show"), a);
            return;
        }
        Mid(x0 + 2f, top + 8f, _fileView == "convert" ? "El original no se toca" : _file.Chats.Count > 0 ? "WhatsApp, te pregunto antes de mandarlo" : "WhatsApp", new Color(Soft, a), 12, true);
        var back = new Rect2(r.End.X - FilePad - 66f, top - 3f, 66f, 22f);
        Hit(back, () => Look(""), a, 8);
        Mid(back.Position.X + 14f, back.GetCenter().Y, "Volver", new Color(Soft, a), 12, true);
        if (second > 0f) Mid(x0 + 2f, second + 8f, "Otra app: la abro y tú pegas con Ctrl+V", new Color(Soft, a), 12, true);
        for (int i = 0; i < chips.Count; i++)
        {
            var chip = chips[i];
            Round(chip.R, 10, new Color(1f, 1f, 1f, 0.09f * a));
            Hit(chip.R, chip.Act, a, 10);
            float x = chip.R.Position.X + 12f;
            if (chip.Icon.Length > 0)
            {
                Ico(chip.Icon, new Vector2(x + 7f, chip.R.GetCenter().Y), 14f, new Color(Red, a));
                x += 21f;
            }
            Mid(x, chip.R.GetCenter().Y, chip.Label, new Color(Colors.White, a), 14);
        }
    }

    static readonly Vector2 DropSize = new(340f, 176f);

    void PaintDrop(Rect2 r, float a) => PaintCrate(r, a, -1f);

    void PaintCrate(Rect2 r, float a, float gulp)
    {
        bool eating = gulp >= 0f;
        var red = new Color(Red, a);
        var white = new Color(Colors.White, a);
        float cx = r.GetCenter().X, top = 84f, wide = 36f, deep = 30f;
        float open = eating ? 1f - Ease(Mathf.Clamp((gulp - 0.5f) / 0.4f, 0f, 1f)) : Back(Mathf.Clamp((_since - 0.06f) / 0.38f, 0f, 1f));
        float squash = eating ? Mathf.Sin(Mathf.Clamp((gulp - 0.45f) / 0.5f, 0f, 1f) * Mathf.Pi) * 4f : 0f;
        wide += squash;
        top += squash;
        var frame = r.Grow(-10f);
        float march = eating ? 0f : _time * 22f;
        Dashes(frame, 14f, march, new Color(Red, a * (eating ? 0.25f : 0.75f)));
        float fall = eating ? Mathf.Clamp(gulp / 0.45f, 0f, 1f) : 0f;
        if (fall < 1f)
        {
            float y = eating ? Mathf.Lerp(top - 38f, top + 16f, fall * fall) : top - 38f + Mathf.Sin(_time * 5f) * 4f;
            float k = eating ? 1f - 0.45f * fall : Mathf.Lerp(0.6f, 1f, Mathf.Clamp(open, 0f, 1f));
            var page = new Rect2(cx - 13f * k, y - 17f * k, 26f * k, 34f * k);
            Round(page, 4, white);
            for (int i = 0; i < 3; i++) Round(new Rect2(page.Position.X + 5f * k, page.Position.Y + (9f + i * 7f) * k, (i == 2 ? 10f : 16f) * k, 2.4f * k), 1, new Color(Red, a * 0.85f));
        }
        var box = new Rect2(cx - wide, top, wide * 2f, deep - squash);
        Round(box, 6, Fill(a));
        _c.DrawPolyline(new[] { box.Position, new Vector2(box.Position.X, box.End.Y), box.End, new Vector2(box.End.X, box.Position.Y) }, red, 2.5f, true);
        _c.DrawLine(new Vector2(cx - 9f, top + 12f), new Vector2(cx + 9f, top + 12f), red, 2.5f, true);
        float turn = Mathf.DegToRad(128f) * open;
        for (int side = -1; side <= 1; side += 2)
        {
            var hinge = new Vector2(cx + side * wide, top);
            var arm = new Vector2(-side * Mathf.Cos(turn), -Mathf.Sin(turn)) * wide;
            _c.DrawLine(hinge, hinge + arm, red, 2.5f, true);
        }
        var title = eating ? "Ya lo tengo" : "Suéltalo aquí";
        Mid(cx - Width(title, 15) * 0.5f, r.End.Y - 43f, title, white, 15);
        var hint = eating ? "Un segundo…" : "Lo leo, lo convierto o lo mando";
        Mid(cx - Width(hint, 12, true) * 0.5f, r.End.Y - 24f, hint, new Color(Soft, a), 12, true);
    }

    static float Back(float t)
    {
        float u = t - 1f;
        return 1f + 2.4f * u * u * u + 1.4f * u * u;
    }

    void Dashes(Rect2 r, float round, float shift, Color col)
    {
        var path = new List<Vector2>();
        for (int k = 0; k < 4; k++)
        {
            var mid = new Vector2(k is 0 or 3 ? r.Position.X + round : r.End.X - round, k < 2 ? r.Position.Y + round : r.End.Y - round);
            for (int i = 0; i < 6; i++)
            {
                float ang = Mathf.Pi * (1f + k * 0.5f) + Mathf.Pi * 0.5f * i / 5f;
                path.Add(mid + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * round);
            }
        }
        path.Add(path[0]);
        const float on = 8f, step = 14f;
        float at = -Mathf.PosMod(-shift, step);
        for (int i = 1; i < path.Count; i++)
        {
            float len = path[i - 1].DistanceTo(path[i]);
            var dir = len > 0f ? (path[i] - path[i - 1]) / len : Vector2.Zero;
            for (float s = at; s < len; s += step)
            {
                float from = Mathf.Max(0f, s), to = Mathf.Min(len, s + on);
                if (to > from) _c.DrawLine(path[i - 1] + dir * from, path[i - 1] + dir * to, col, 1.6f, true);
            }
            at = Mathf.PosMod(at - len, step) - step;
        }
    }

    public Action<string[]> Dropped;
    float _dragT;
    bool _dragOver;

    bool FileZone(Vector2 screen)
    {
        if (!_shown) return false;
        var l = ToLocal(screen);
        float more = _dragOver ? 40f : 0f, deep = 200f + more;
        return l.Y >= (_bottom ? -deep : 0f) && l.Y < (_bottom ? 84f + more : deep) && Mathf.Abs(l.X - W * _ax) < 320f + more;
    }

    public bool FileOver(Vector2 screen, float dt)
    {
        _dragT -= dt;
        if (!Win32.KeyDown(0x01) || !FileZone(screen)) return _dragOver = false;
        if (_dragT <= 0f)
        {
            _dragT = 0.1f;
            _dragOver = Win32.FileDrag();
        }
        return _dragOver;
    }

    public void FileDemo(string id)
    {
        DropFile();
        if (!id.StartsWith("File")) return;
        var formats = new List<string> { "docx", "txt", "png", "jpg", "zip" };
        var chats = new List<(string, string)> { ("1", "Ana"), ("2", "Los Compas"), ("3", "Luis Prepa"), ("4", "Familia"), ("5", "Equipo de mate") };
        var state = id.EndsWith("ocupado") ? "busy" : id.EndsWith("listo") ? "done" : id.EndsWith("chats") ? "chats" : "ready";
        var note = state == "busy" ? "Convirtiendo a DOCX" : state == "done" ? "Quedó junto al original" : "";
        if (id.EndsWith("traga")) Swallow();
        else PutFile(new Held("demo", "Tarea de historia, versión final.pdf", "pdf", "PDF · 18.4 MB", state, note, false, formats, chats));
        if (id.EndsWith("formatos")) Look("convert");
    }
}
