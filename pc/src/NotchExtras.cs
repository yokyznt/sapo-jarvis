using System;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    const int ClipRows = 5, AppRows = 5;

    void PageClips(float x0, float top, float w, float h, float a)
    {
        var all = NotchData.Clips;
        if (all.Count == 0)
        {
            if (NotchData.ClipsOff) Empty(x0, top, w, a, "clipboard", "Historial apagado", "Enciéndelo en Preferencias para ver lo que copias.");
            else Empty(x0, top, w, a, "clipboard", "Nada copiado", "Lo que copies en la última hora sale aquí.");
            return;
        }
        int rows = Mathf.Clamp((int)((h - 27f) / 38f), 1, Mathf.Min(ClipRows, all.Count));
        _clipAt = Mathf.Clamp(_clipAt, 0, (all.Count - 1) / rows * rows);
        float y = top;
        for (int i = _clipAt; i < Mathf.Min(all.Count, _clipAt + rows); i++)
        {
            var c = all[i];
            var r = new Rect2(x0, y, w, 33f);
            Card(r, a);
            Hit(new Rect2(x0, y, w - 34f, 33f), () => { Tell("clip_copy", c.Id); _clipDone = c.Id; _clipDoneAt = _time; }, a, 12);
            bool done = _clipDone == c.Id && _time - _clipDoneAt < 1.6f;
            var tail = done ? "Copiado" : Since(c.At);
            Ico(done ? "check" : "clipboard", new Vector2(x0 + 19f, r.GetCenter().Y), 14f, new Color(done ? Tummy : Soft, a));
            Mid(x0 + 36f, r.GetCenter().Y, Fit(c.Text, w - 36f - 52f - Width(tail, 11, true), 13), new Color(Colors.White, a), 13);
            Right(r.End.X - 38f, r.GetCenter().Y, tail, new Color(Soft, a), 11, true);
            IconButton(new Rect2(r.End.X - 32f, y + 4f, 25f, 25f), "x", 14f, Soft, a, () => Tell("clip_drop", c.Id));
            y += 38f;
        }
        y = top + rows * 38f + 2f;
        Mid(x0 + 2f, y + 13f, "Clic para volver a copiar", new Color(Soft, a), 12, true);
        Chip(new Rect2(x0 + w - 96f, y, 96f, 26f), "Borrar todo", false, a, () => Tell("clip_clear"));
        if (all.Count <= rows) return;
        IconButton(new Rect2(x0 + w - 162f, y, 26f, 26f), "chevron-left", 16f, _clipAt > 0 ? Colors.White : Dim, a, () => _clipAt = Math.Max(0, _clipAt - rows));
        IconButton(new Rect2(x0 + w - 132f, y, 26f, 26f), "chevron-right", 16f, _clipAt + rows < all.Count ? Colors.White : Dim, a, () => { if (_clipAt + rows < NotchData.Clips.Count) _clipAt += rows; });
    }

    string _clipDone = "";
    float _clipDoneAt = -9f;

    const float AppH = 44f, OutH = 38f;
    string _outFor = "";

    static int OutRows => Mathf.Max(1, (NotchData.Outs.Count + 3) / 4);

    NotchApp Choosing => _outFor.Length == 0 ? null : NotchData.Apps.Find(p => p.Id == _outFor);

    float AppsTall()
    {
        if (!NotchData.HasAudio || NotchData.Outs.Count == 0) return 84f;
        if (Choosing != null) return AppH + (NotchData.Outs.Count + 2) / 2 * OutH - Pad;
        int n = NotchData.Apps.Count;
        return Mathf.Max(1, Mathf.Min(AppRows, n)) * AppH - Pad + (n > AppRows ? 32f : 0f);
    }

    void PageVolume(float x0, float y, float w, float h, float a)
    {
        var outs = NotchData.Outs;
        if (!NotchData.HasAudio || outs.Count == 0)
        {
            Empty(x0, y, w, a, "volume-x", "Sin audio", _in.Connected ? "No encuentro ninguna salida de sonido." : "El cerebro del sapo no está conectado.");
            return;
        }
        var all = NotchData.Apps;
        if (all.Count == 0)
        {
            Card(new Rect2(x0, y, w, 38f), a);
            Mid(x0 + 14f, y + 19f, "Ninguna app está sonando", new Color(Soft, a), 12, true);
            return;
        }
        if (Choosing is { } one)
        {
            AppRow(one, x0, y, w, a);
            PaintChoices(one, x0, y + AppH, w, h - AppH, a);
            return;
        }
        int fit = Mathf.Max(1, (int)((h + Pad + 0.5f) / AppH)), rows = Mathf.Min(AppRows, all.Count);
        bool more = all.Count > Mathf.Min(fit, AppRows);
        if (more) rows = Mathf.Clamp((int)((h - 26f + 0.5f) / AppH), 1, rows);
        _appAt = Mathf.Clamp(_appAt, 0, (all.Count - 1) / rows * rows);
        for (int i = _appAt; i < Mathf.Min(all.Count, _appAt + rows); i++) AppRow(all[i], x0, y + (i - _appAt) * AppH, w, a);
        if (!more) return;
        y += rows * AppH;
        Mid(x0 + 2f, y + 13f, $"{_appAt + 1} a {Mathf.Min(all.Count, _appAt + rows)} de {all.Count} programas", new Color(Soft, a), 12, true);
        IconButton(new Rect2(x0 + w - 62f, y, 26f, 26f), "chevron-left", 16f, _appAt > 0 ? Colors.White : Dim, a, () => _appAt = Math.Max(0, _appAt - rows));
        IconButton(new Rect2(x0 + w - 32f, y, 26f, 26f), "chevron-right", 16f, _appAt + rows < all.Count ? Colors.White : Dim, a, () => { if (_appAt + rows < NotchData.Apps.Count) _appAt += rows; });
    }

    void AppRow(NotchApp p, float x0, float y, float w, float a)
    {
        float cy = y + 19f;
        Card(new Rect2(x0, y, w, 38f), a);
        IconButton(new Rect2(x0 + 6f, y + 5f, 28f, 28f), p.Muted ? "volume-x" : "volume-2", 16f, p.Muted ? Warn : Colors.White, a, () => Tell("app_mute", p.Id, p.Muted ? 0 : 1));
        Mid(x0 + 42f, cy, Fit(p.Name, 104f, 13), new Color(p.Active ? Colors.White : Soft, a), 13);
        const float ow = 152f;
        float bx = x0 + 154f, bw = w - 154f - 48f - ow - 10f;
        Rail(new Rect2(bx, cy - 2f, bw, 4f), p.Volume / 100f, p.Muted ? Dim : Red, a);
        const int steps = 20;
        for (int s = 0; s <= steps; s++)
        {
            int to = s * 100 / steps;
            _hits.Add(new HitBox(new Rect2(bx + bw * (s - 0.5f) / steps, y + 6f, bw / steps, 26f), () => Tell("app_volume", p.Id, to)));
        }
        Right(bx + bw + 40f, cy, p.Volume + "%", new Color(p.Muted ? Soft : Colors.White, a), 12);
        bool open = _outFor == p.Id;
        var r = new Rect2(x0 + w - ow - 6f, y + 6f, ow, 26f);
        Chip(r, "", open, a, () => _outFor = open ? "" : p.Id);
        var col = open ? OnAccent : Colors.White;
        Mid(r.Position.X + 10f, cy, Fit(NotchData.Outs.Find(o => o.Id == p.Output)?.Short ?? "Elegir salida", ow - 36f, 12), new Color(col, a), 12);
        Ico(open ? "x" : "chevron-right", new Vector2(r.End.X - 13f, cy), 13f, new Color(col, a));
    }

    void PaintChoices(NotchApp p, float x0, float y, float w, float h, float a)
    {
        var outs = NotchData.Outs;
        float cw = (w - Pad) / 2f, step = Mathf.Min(OutH, (h + Pad) / ((outs.Count + 2) / 2));
        for (int i = 0; i <= outs.Count; i++)
        {
            var o = i == 0 ? outs.Find(q => q.Default) ?? outs[0] : outs[i - 1];
            bool auto = i == 0, on = auto ? !p.Pinned && !p.Own : p.Output == o.Id && (p.Pinned || p.Own);
            var r = new Rect2(x0 + i % 2 * (cw + Pad), y + i / 2 * step, cw, step - Pad);
            Card(r, a);
            Hit(r, () => Route(p, auto ? "" : o.Id, o.Id), a, 12);
            float cy = r.GetCenter().Y;
            Ico(on ? "check" : auto ? "rotate-ccw" : "volume-2", new Vector2(r.Position.X + 19f, cy), 14f, new Color(on ? Tummy : Soft, a));
            Mid(r.Position.X + 36f, cy, Fit(auto ? "La de Windows: " + o.Short : o.Name, cw - 48f, 12), new Color(on ? Colors.White : Soft, a), 12);
        }
    }

    void Route(NotchApp p, string to, string shown)
    {
        Tell("app_output", p.Id, 0, to);
        int at = NotchData.Apps.FindIndex(q => q.Id == p.Id);
        if (at >= 0) NotchData.Apps[at] = NotchData.Apps[at] with { Output = shown, Pinned = to.Length > 0, Own = false };
        _outFor = "";
    }

    void PaintOuts(float x0, float y, float w, float a)
    {
        var outs = NotchData.Outs;
        int per = Mathf.CeilToInt(outs.Count / (float)OutRows);
        float cw = (w - Pad * (per - 1)) / per;
        for (int i = 0; i < outs.Count; i++)
        {
            var o = outs[i];
            Chip(new Rect2(x0 + i % per * (cw + Pad), y + i / per * 34f, cw, 28f), Fit(o.Short, cw - 16f, 12), o.Default, a, () => { if (!o.Default) Tell("output", o.Id); });
        }
    }

    void PaintBatteries(float x0, float y, float w, float a)
    {
        int n = Mathf.Min(w < 400f ? 2 : 4, NotchData.Batteries.Count);
        if (n == 0) return;
        float cw = (w - Pad * (n - 1)) / n;
        for (int i = 0; i < n; i++)
        {
            var b = NotchData.Batteries[i];
            float x = x0 + i * (cw + Pad);
            var val = b.Level + "%";
            Card(new Rect2(x, y, cw, 40f), a);
            Ico("battery", new Vector2(x + 20f, y + 20f), 15f, new Color(b.Level <= 20 ? Warn : Tummy, a));
            Mid(x + 36f, y + 20f, Fit(b.Name, cw - 56f - Width(val, 12), 12), new Color(Soft, a), 12, true);
            Right(x + cw - 12f, y + 20f, val, new Color(b.Level <= 20 ? Warn : Colors.White, a), 12);
        }
    }

    void PaintDrop(Vector2 c, float a)
    {
        Ico("folder", c + new Vector2(0f, Mathf.Sin(_time * 6f) * 2f), 18f, new Color(Red, a));
        Mid(c.X + 20f, Row * 0.5f, "Suelta el archivo y lo leo", new Color(Colors.White, a), 13);
    }

    public Action<string[]> Dropped;
    float _dragT;
    bool _dragOver;

    public bool FileOver(Vector2 screen, float dt)
    {
        _dragT -= dt;
        if (!Win32.KeyDown(0x01)) return _dragOver = false;
        if (!DockZone(screen)) return _dragOver = false;
        if (_dragT <= 0f)
        {
            _dragT = 0.1f;
            _dragOver = Win32.FileDrag();
        }
        return _dragOver;
    }
}
