using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public sealed record Asking(string Id, string Question, string To, string Net, string Text, bool Note, bool Open, int Max, float Secs)
{
    public static Asking Read(JsonElement root)
    {
        static string S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        var id = S(root, "id");
        var question = S(root, "text");
        if (!root.TryGetProperty("note", out var n) || n.ValueKind != JsonValueKind.Object) return new Asking(id, question, "", "", question, false, false, 0, 30f);
        int max = n.TryGetProperty("max", out var m) && m.TryGetInt32(out int mi) ? mi : 2000;
        float secs = n.TryGetProperty("secs", out var s) && s.ValueKind == JsonValueKind.Number ? s.GetSingle() : 60f;
        return new Asking(id, question, S(n, "to"), S(n, "net"), S(n, "text"), true, n.TryGetProperty("open", out var o) && o.ValueKind == JsonValueKind.True, max, secs);
    }

    public string Plain => Note ? $"¿Le mando a {To} por {Net}: «{Text}»?" : Question;
}

public sealed partial class Notch
{
    const float AskPad = 14f, AskIn = 12f, AskBtn = 36f, AskTo = 26f;
    const int AskSize = 15, AskMax = 11;
    const TextServer.LineBreakFlag AskBreak = TextServer.LineBreakFlag.Mandatory | TextServer.LineBreakFlag.WordBound | TextServer.LineBreakFlag.Adaptive;

    public Action<bool, string> Answered;
    Asking _ask;
    TextEdit _edit;
    bool _editing, _editFocus;
    float _askAge, _askLeft;
    int _askRev, _askLines;
    float _askWide;
    IntPtr _editPrev;

    public bool Asked => _ask != null;
    public bool Editing => _editing;

    public void ShowAsk(Asking ask)
    {
        if (_editing && ask.Id == _ask?.Id) return;
        EndEdit(true);
        _ask = ask;
        _askAge = 0f;
        _askLeft = ask.Secs;
        _askRev++;
        MeasureAsk();
    }

    public void DropAsk()
    {
        if (_ask == null) return;
        EndEdit(true);
        _ask = null;
        _askRev++;
    }

    float AskLine => _label.GetHeight(AskSize);

    void MeasureAsk()
    {
        float natural = _label.GetMultilineStringSize(_ask.Text, HorizontalAlignment.Left, -1, AskSize).X;
        float head = _ask.Note ? Width("Para ", 13, true) + Width(_ask.To, 14) + AskPad * 2f : 0f;
        _askWide = _editing ? 560f : Mathf.Clamp(Mathf.Max(natural + (AskPad + AskIn) * 2f + 2f, head + 4f), 420f, 620f);
        float tall = _label.GetMultilineStringSize(_ask.Text, HorizontalAlignment.Left, _askWide - (AskPad + AskIn) * 2f, AskSize, -1, AskBreak).Y;
        _askLines = Mathf.Max(1, Mathf.RoundToInt(tall / AskLine));
    }

    bool AskCut => _askLines > AskMax;
    float AskBody => _editing ? 132f : Mathf.Min(_askLines, AskMax) * AskLine + AskIn * 2f - 4f + (AskCut ? 20f : 0f);
    float AskTop => Row + (_ask.Note ? AskTo : 0f);

    Vector2 AskLayout() => _ask == null ? _size : new Vector2(_askWide, AskTop + AskBody + 10f + AskBtn + 12f);

    Rect2 AskBox(Rect2 r) => new(r.Position.X + AskPad, AskTop, r.Size.X - AskPad * 2f, AskBody);

    void StepAsk(float dt)
    {
        if (_ask == null) return;
        if (_kind == NotchKind.Ask) _askAge += dt;
        if (!_editing) _askLeft = Mathf.Max(0f, _askLeft - dt);
        else PlaceEdit();
    }

    void PaintAsk(Rect2 r, Vector2 c, float a)
    {
        if (_ask == null) return;
        var right = _through || _editing || _askLeft > 15f ? _ask.Net : $"lo cancelo en {Mathf.CeilToInt(_askLeft)} s";
        float rw = Width(right, 12, true);
        var head = new Rect2(r.Position, new Vector2(r.Size.X - rw - AskPad - 10f, Row));
        if (right.Length > 0) Mid(r.End.X - AskPad - rw, Row * 0.5f, right, new Color(Soft, a), 12, true);
        switch (_in.Under)
        {
            case NotchKind.Listening when !_editing: PaintListening(head, c, a); break;
            case NotchKind.Speaking or NotchKind.Say when !_editing: PaintText(head, c, a); break;
            default:
                Ico(_editing || _ask.Open ? "pencil" : _ask.Note ? "message-square" : "bell", c, 17f, new Color(Red, a));
                Mid(c.X + 20f, Row * 0.5f, _editing ? "Modifica el mensaje" : _ask.Open ? "¿Cómo lo pongo?" : _ask.Note ? "¿Lo mando?" : "Confírmame", new Color(Colors.White, a), 15);
                break;
        }
        if (_ask.Note)
        {
            float x = r.Position.X + AskPad + 2f, cy = Row + AskTo * 0.5f - 4f;
            Mid(x, cy, "Para", new Color(Soft, a), 13, true);
            x += Width("Para ", 13, true) + 2f;
            Mid(x, cy, Fit(_ask.To, r.End.X - AskPad - x, 14), new Color(Colors.White, a), 14);
        }
        var box = AskBox(r);
        Round(box, 12, new Color(Tile, Tile.A * a));
        if (!_editing)
        {
            var at = box.Position + new Vector2(AskIn, AskIn - 2f + _label.GetAscent(AskSize));
            _c.DrawMultilineString(_label, at, _ask.Text, HorizontalAlignment.Left, box.Size.X - AskIn * 2f, AskSize, AskMax, new Color(Colors.White, a), AskBreak);
            if (AskCut) Mid(box.Position.X + AskIn, box.End.Y - 15f, "Es más largo; con Modificar lo ves completo", new Color(Amber, a), 12, true);
        }
        float y = box.End.Y + 10f, x0 = box.Position.X, w = box.Size.X;
        if (_through)
        {
            Mid(x0 + 2f, y + AskBtn * 0.5f, _ask.Note ? "Dime sí, no, o qué le cambio" : "Dime sí o no", new Color(Soft, a), 13, true);
            return;
        }
        if (_editing)
        {
            int over = _edit.Text.Length - _ask.Max;
            bool ready = over <= 0 && _edit.Text.Trim().Length > 0;
            float half = (w - 8f) * 0.62f;
            AskButton(new Rect2(x0, y, half, AskBtn), "check", over > 0 ? $"Le sobran {over} letras" : "Mandar así", ready ? SendEdit : null, a, ready);
            AskButton(new Rect2(x0 + half + 8f, y, w - half - 8f, AskBtn), "rotate-ccw", "Volver", () => EndEdit(false), a);
            return;
        }
        if (!_ask.Note)
        {
            float half = (w - 8f) * 0.5f;
            AskButton(new Rect2(x0, y, half, AskBtn), "check", "Sí", () => Answer(true), a, true);
            AskButton(new Rect2(x0 + half + 8f, y, half, AskBtn), "x", "No", () => Answer(false), a);
            return;
        }
        float unit = (w - 16f) / 10f;
        AskButton(new Rect2(x0, y, unit * 4f, AskBtn), "check", "Sí, mándalo", () => Answer(true), a, true);
        AskButton(new Rect2(x0 + unit * 4f + 8f, y, unit * 3.6f, AskBtn), "pencil", "Modificar", () => BeginEdit(true), a);
        AskButton(new Rect2(x0 + unit * 7.6f + 16f, y, unit * 2.4f, AskBtn), "x", "No", () => Answer(false), a);
    }

    void AskButton(Rect2 r, string icon, string label, Action act, float a, bool main = false)
    {
        bool hot = act != null && _hot == _hits.Count;
        if (act != null) _hits.Add(new HitBox(r, act));
        var fill = main ? hot ? Red.Lightened(0.14f) : Red : new Color(1f, 1f, 1f, hot ? 0.17f : 0.09f);
        var ink = main ? OnAccent : act == null ? Soft : Colors.White;
        Round(r, 12, new Color(fill, fill.A * a));
        float tw = Width(label, 14), x = r.GetCenter().X - (tw + 22f) * 0.5f;
        Ico(icon, new Vector2(x + 7.5f, r.GetCenter().Y), 15f, new Color(ink, a));
        Mid(x + 22f, r.GetCenter().Y, label, new Color(ink, a), 14);
    }

    void Answer(bool ok)
    {
        if (_ask == null) return;
        var text = ok && _ask.Note ? _ask.Text : null;
        DropAsk();
        Answered?.Invoke(ok, text);
    }

    void Hold(bool on) => Out?.Invoke(new Dictionary<string, object> { ["type"] = "confirm_edit", ["id"] = _ask.Id, ["on"] = on });

    public void BeginEdit(bool focus)
    {
        if (_ask is not { Note: true } || _editing) return;
        if (_edit == null)
        {
            _edit = new TextEdit { ContextMenuEnabled = false, WrapMode = TextEdit.LineWrappingMode.Boundary, CaretBlink = true, Visible = false };
            _edit.GuiInput += EditKey;
            _edit.TextChanged += () => _paintKey = 0;
            _w.AddChild(_edit);
        }
        _editing = true;
        _editFocus = focus;
        _askRev++;
        MeasureAsk();
        StyleEdit(_edit);
        _edit.Text = _ask.Text;
        _edit.ClearUndoHistory();
        int last = _edit.GetLineCount() - 1;
        _edit.SetCaretLine(last);
        _edit.SetCaretColumn(_edit.GetLine(last).Length);
        if (!focus) return;
        Hold(true);
        _editPrev = Win32.GetForegroundWindow();
        Focusable(true);
        WinNative.Front(_hwnd);
    }

    void EndEdit(bool silent)
    {
        if (!_editing) return;
        _editing = false;
        _askAge = 0f;
        _askLeft = _ask.Secs;
        _askRev++;
        MeasureAsk();
        _edit.ReleaseFocus();
        _edit.Visible = false;
        if (!_editFocus) return;
        if (!silent) Hold(false);
        bool front = Win32.GetForegroundWindow() == _hwnd;
        Focusable(false);
        if (front && _editPrev != IntPtr.Zero && _editPrev != _hwnd && Win32.IsWindow(_editPrev)) WinNative.SetForegroundWindow(_editPrev);
        _editPrev = IntPtr.Zero;
    }

    void SendEdit()
    {
        if (!_editing) return;
        var text = _edit.Text.Trim();
        if (text.Length == 0 || text.Length > _ask.Max) return;
        DropAsk();
        Answered?.Invoke(true, text);
    }

    void EditKey(InputEvent e)
    {
        if (e is not InputEventKey { Pressed: true } k) return;
        if (k.Keycode == Key.Escape)
        {
            _edit.AcceptEvent();
            EndEdit(false);
        }
        else if (k.Keycode is Key.Enter or Key.KpEnter)
        {
            _edit.AcceptEvent();
            if (k.ShiftPressed) _edit.InsertTextAtCaret("\n");
            else if (!k.Echo) SendEdit();
        }
    }

    void Focusable(bool on)
    {
        _w.Unfocusable = !on;
        long ex = (long)Win32.GetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE);
        ex = (ex | Win32.WS_EX_TOOLWINDOW) & ~Win32.WS_EX_APPWINDOW;
        ex = on ? ex & ~Win32.WS_EX_NOACTIVATE : ex | Win32.WS_EX_NOACTIVATE;
        Win32.SetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE, (IntPtr)ex);
        Win32.Layer(_hwnd);
        Win32.NoFrame(_hwnd);
        Win32.Raise(_hwnd, Win32.SWP_FRAMECHANGED);
        MoveWindow();
    }

    void StyleEdit(TextEdit edit)
    {
        var sb = new StyleBoxFlat { BgColor = new Color(0f, 0f, 0f, 0f), BorderColor = new Color(Red, 0.9f), AntiAliasing = true };
        sb.SetBorderWidthAll(Mathf.Max(1, Mathf.RoundToInt(1.5f * _scale)));
        sb.SetCornerRadiusAll(Mathf.RoundToInt(12f * _scale));
        sb.ContentMarginLeft = sb.ContentMarginRight = AskIn * _scale;
        sb.ContentMarginTop = sb.ContentMarginBottom = (AskIn - 2f) * _scale;
        edit.AddThemeStyleboxOverride("normal", sb);
        edit.AddThemeStyleboxOverride("focus", new StyleBoxEmpty());
        edit.AddThemeFontOverride("font", _label);
        edit.AddThemeFontSizeOverride("font_size", Mathf.RoundToInt(AskSize * _scale));
        edit.AddThemeColorOverride("font_color", Colors.White);
        edit.AddThemeColorOverride("caret_color", Colors.White);
        edit.AddThemeColorOverride("selection_color", new Color(Red, 0.45f));
    }

    void PlaceEdit()
    {
        var box = AskBox(Open(_target));
        _edit.Position = ((box.Position + new Vector2(0f, _oy)) * _scale).Round();
        _edit.Size = (box.Size * _scale).Round();
        bool ready = _kind == NotchKind.Ask && _open > 0.9f && (_size - _target).Length() < 6f;
        if (!ready || _edit.Visible) return;
        _edit.Visible = true;
        if (_editFocus) _edit.GrabFocus();
    }

    bool OnEdit(Vector2 local) => _editing && _ask != null && AskBox(Open(_target)).HasPoint(local);

    public void AskDemo(string id)
    {
        DropAsk();
        var text = id.EndsWith("larga") ? string.Join(" ", System.Linq.Enumerable.Repeat("Les cuento cómo quedó lo de mañana, porque ya cambió varias veces y no quiero que nadie llegue tarde.", 14)) : "Llego a las 6, espérenme afuera 🐸";
        ShowAsk(id.EndsWith("simple") ? new Asking("demo", "¿Apago la compu?", "", "", "¿Apago la compu?", false, false, 0, 30f) : new Asking("demo", "", "Los Compas", "WhatsApp", text, true, false, 2000, id.EndsWith("larga") ? 12f : 60f));
        if (id.EndsWith("editar")) BeginEdit(false);
    }
}
