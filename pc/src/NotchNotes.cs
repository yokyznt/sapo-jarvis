using System;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    const int NoteRows = 4, NoteMax = 2000;

    TextEdit _pad;
    Rect2 _padBox;
    bool _noting, _padFocus, _padHeld;
    string _noteId = "", _noteWas = "", _noteDone = "";
    int _noteAt;
    float _noteDoneAt = -9f;
    IntPtr _padPrev;

    float NotesTall() => _noting ? 178f : NotchData.Notes.Count == 0 ? 116f : Mathf.Min(NoteRows, NotchData.Notes.Count) * 38f + 28f;

    void PageNotes(float x0, float top, float w, float h, float a)
    {
        if (_noting)
        {
            _padBox = new Rect2(x0, top, w, h - 34f);
            Round(_padBox, 12, new Color(Tile, Tile.A * a));
            float by = top + h - 26f;
            Mid(x0 + 2f, by + 13f, "Ctrl + Enter guarda, Esc cancela", new Color(Soft, a), 12, true);
            Chip(new Rect2(x0 + w - 86f, by, 86f, 26f), "Guardar", true, a, () => EndNote(true));
            Chip(new Rect2(x0 + w - 178f, by, 86f, 26f), "Cancelar", false, a, () => EndNote(false));
            return;
        }
        var all = NotchData.Notes;
        if (all.Count == 0)
        {
            Empty(x0, top, w, a, "sticky-note", "Sin notas", "Escribe una aquí o díctasela al sapo.");
            Chip(new Rect2(x0 + w - 96f, top + 90f, 96f, 26f), "Nueva nota", true, a, () => BeginNote("", "", true));
            return;
        }
        int rows = Mathf.Clamp((int)((h - 27f) / 38f), 1, Mathf.Min(NoteRows, all.Count));
        _noteAt = Mathf.Clamp(_noteAt, 0, (all.Count - 1) / rows * rows);
        float y = top;
        for (int i = _noteAt; i < Mathf.Min(all.Count, _noteAt + rows); i++)
        {
            var n = all[i];
            var r = new Rect2(x0, y, w, 33f);
            float cy = r.GetCenter().Y;
            Card(r, a);
            Hit(new Rect2(x0, y, w - 62f, 33f), () =>
            {
                if (n.Long) Tell("note_open", n.Id);
                else BeginNote(n.Id, n.Text, true);
            }, a, 12);
            bool done = _noteDone == n.Id && _time - _noteDoneAt < 1.6f;
            var tail = done ? "Copiada" : Since(n.At);
            Ico("sticky-note", new Vector2(x0 + 19f, cy), 14f, new Color(Amber, a));
            Mid(x0 + 36f, cy, Fit(n.Text.Replace('\n', ' '), w - 36f - 80f - Width(tail, 11, true), 13), new Color(Colors.White, a), 13);
            Right(r.End.X - 66f, cy, tail, new Color(done ? Tummy : Soft, a), 11, true);
            IconButton(new Rect2(r.End.X - 60f, y + 4f, 25f, 25f), done ? "check" : "copy", 14f, done ? Tummy : Soft, a, () =>
            {
                Tell("note_copy", n.Id);
                (_noteDone, _noteDoneAt) = (n.Id, _time);
            });
            IconButton(new Rect2(r.End.X - 32f, y + 4f, 25f, 25f), "trash-2", 14f, Soft, a, () => Tell("note_del", n.Id));
            y += 38f;
        }
        y = top + rows * 38f + 2f;
        Mid(x0 + 2f, y + 13f, "Clic para abrirla", new Color(Soft, a), 12, true);
        Chip(new Rect2(x0 + w - 96f, y, 96f, 26f), "Nueva nota", true, a, () => BeginNote("", "", true));
        if (all.Count <= rows) return;
        IconButton(new Rect2(x0 + w - 162f, y, 26f, 26f), "chevron-left", 16f, _noteAt > 0 ? Colors.White : Dim, a, () => _noteAt = Math.Max(0, _noteAt - rows));
        IconButton(new Rect2(x0 + w - 132f, y, 26f, 26f), "chevron-right", 16f, _noteAt + rows < all.Count ? Colors.White : Dim, a, () => { if (_noteAt + rows < NotchData.Notes.Count) _noteAt += rows; });
    }

    void BeginNote(string id, string text, bool focus)
    {
        if (_noting || _editing) return;
        if (_pad == null)
        {
            _pad = new TextEdit { ContextMenuEnabled = false, WrapMode = TextEdit.LineWrappingMode.Boundary, CaretBlink = true, Visible = false, PlaceholderText = "Escribe tu nota" };
            _pad.AddThemeColorOverride("font_placeholder_color", Soft);
            _pad.GuiInput += PadKey;
            _pad.TextChanged += PadTrim;
            _w.AddChild(_pad);
        }
        (_noteId, _noteWas, _noting, _padFocus, _padHeld, _padBox) = (id, text, true, focus, false, default);
        StyleEdit(_pad);
        _pad.Text = text;
        _pad.ClearUndoHistory();
        int last = _pad.GetLineCount() - 1;
        _pad.SetCaretLine(last);
        _pad.SetCaretColumn(_pad.GetLine(last).Length);
        _paintKey = 0;
        if (!focus) return;
        _padPrev = Win32.GetForegroundWindow();
        Focusable(true);
        WinNative.Front(_hwnd);
    }

    void EndNote(bool save)
    {
        if (!_noting) return;
        _noting = false;
        var text = _pad.Text.Trim();
        _pad.ReleaseFocus();
        _pad.Visible = false;
        _paintKey = 0;
        if (save && text.Length > 0 && text != _noteWas.Trim())
        {
            if (_in.Connected) Tell(_noteId.Length == 0 ? "note_add" : "note_save", _noteId, 0, text);
            else DisplayServer.ClipboardSet(text);
        }
        if (!_padFocus) return;
        bool front = Win32.GetForegroundWindow() == _hwnd;
        Focusable(false);
        if (front && _padPrev != IntPtr.Zero && _padPrev != _hwnd && Win32.IsWindow(_padPrev)) WinNative.SetForegroundWindow(_padPrev);
        _padPrev = IntPtr.Zero;
    }

    void StepNote(ref NotchInput input)
    {
        if (!_noting) return;
        bool front = !_padFocus || Win32.GetForegroundWindow() == _hwnd;
        _padHeld |= front;
        if (input.Kind is NotchKind.Ask or NotchKind.File or NotchKind.Drop or NotchKind.Dock or NotchKind.Images || !Has(_page, "lista_notas") || _padHeld && !front)
        {
            EndNote(true);
            return;
        }
        input.Kind = NotchKind.Detail;
        _detail = true;
        if (!_padBox.HasArea()) return;
        _pad.Position = ((_padBox.Position + new Vector2(0f, _oy)) * _scale).Round();
        _pad.Size = (_padBox.Size * _scale).Round();
        bool ready = _kind == NotchKind.Detail && _open > 0.9f && _pageT >= 1f && (_size - _target).Length() < 6f;
        if (!ready || _pad.Visible) return;
        _pad.Visible = true;
        if (_padFocus) _pad.GrabFocus();
    }

    void PadTrim()
    {
        if (_pad.Text.Length <= NoteMax) return;
        int line = _pad.GetCaretLine(), col = _pad.GetCaretColumn();
        _pad.Text = _pad.Text[..NoteMax];
        line = Math.Min(line, _pad.GetLineCount() - 1);
        _pad.SetCaretLine(line);
        _pad.SetCaretColumn(Math.Min(col, _pad.GetLine(line).Length));
    }

    void PadKey(InputEvent e)
    {
        if (e is not InputEventKey { Pressed: true } k) return;
        bool done = k.CtrlPressed && k.Keycode is Key.Enter or Key.KpEnter && k.CtrlPressed;
        if (k.Keycode != Key.Escape && !done) return;
        _pad.AcceptEvent();
        EndNote(done);
    }

    bool OnPad(Vector2 local) => _noting && _pad.Visible && _padBox.HasPoint(local);
}
