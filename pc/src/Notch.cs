using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public enum NotchKind { Idle, Listening, Thinking, Speaking, Say, Hermes, Detail }

public struct NotchInput
{
    public NotchKind Kind;
    public string Text;
    public float Level;
    public bool Connected;
    public float Energy, Mood, Hunger;
    public bool Asleep;
}

public sealed class Notch
{
    const int W = 400, H = 136, Top = 8;
    static readonly Color Red = new("d71921");
    static readonly Color Ear = new("38d9ff");
    static readonly Color Grey = new("8c8c8c");
    static readonly Color Dim = new("3a3a3a");

    readonly Window _w;
    readonly Control _c;
    readonly IntPtr _hwnd;
    readonly Font _font, _label;
    Vector2 _size = new(220, 36);
    Vector2 _target = new(220, 36);
    NotchKind _kind = NotchKind.Idle;
    NotchInput _in;
    string _text = "", _fit = "";
    float _fitW, _alpha = 1f, _time, _since, _topT, _detailT;
    bool _shown, _prevLmb, _under;
    int _low = -1;
    Rect2I _mon;
    Vector2 _regionSize = new(-1, -1);
    string _mode = "";

    public bool Visible => _shown;

    public Notch(Node parent)
    {
        parent.GetTree().Root.GuiEmbedSubwindows = false;
        _w = new Window
        {
            Title = "Sapo notch",
            Borderless = true,
            Transparent = true,
            TransparentBg = true,
            AlwaysOnTop = true,
            Unfocusable = true,
            Unresizable = true,
            Size = new Vector2I(W, H),
            Visible = false,
        };
        _c = new Control { Size = new Vector2(W, H), MouseFilter = Control.MouseFilterEnum.Ignore };
        _c.Draw += Paint;
        _w.AddChild(_c);
        parent.AddChild(_w);
        _w.Visible = true;
        _hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, _w.GetWindowId());
        long ex = (long)Win32.GetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE);
        ex = (ex | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE) & ~Win32.WS_EX_APPWINDOW;
        Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
        Win32.SetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE, (IntPtr)ex);
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, 0, 0, W, H, Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED);
        var sys = new SystemFont { FontNames = new[] { "Space Mono", "Doto", "Consolas", "Courier New" }, FontWeight = 400, Antialiasing = TextServer.FontAntialiasing.Gray };
        _font = sys;
        _label = new FontVariation { BaseFont = sys, SpacingGlyph = 2 };
        SetRegion(_size);
    }

    static Rect2I PickMonitor(List<MonitorArea> areas, string mode)
    {
        if (areas.Count == 0) return new Rect2I();
        var best = areas.Find(m => m.Primary);
        if (best.Monitor.Size.X == 0) best = areas[0];
        if (mode == "arriba")
            foreach (var a in areas)
                if (a.Monitor.Position.Y < best.Monitor.Position.Y) best = a;
        return best.Monitor;
    }

    public void Update(float dt, NotchInput input, Desktop desk, bool hide, bool lowered)
    {
        _time += dt;
        var mode = Config.GetString("notch", "principal").Trim().ToLowerInvariant();
        var mon = PickMonitor(desk.Areas, mode);
        bool off = mode is "apagado" or "off" or "no" || hide || desk.FullscreenOn(mon) || desk.GameRunning && desk.GameMonitor == mon;
        if (off)
        {
            if (_shown) Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
            _shown = false;
            _low = -1;
            _prevLmb = Win32.KeyDown(0x01);
            return;
        }
        if (mon != _mon || mode != _mode || !_shown)
        {
            _mon = mon;
            _mode = mode;
            int x = mon.Position.X + (mon.Size.X - W) / 2;
            Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, x, mon.Position.Y, W, H, Win32.SWP_NOACTIVATE);
            if (!_shown) Win32.ShowWindow(_hwnd, Win32.SW_SHOWNOACTIVATE);
            _shown = true;
            _low = -1;
        }
        _topT -= dt;
        if (_topT <= 0f)
        {
            _topT = 1f;
            _under = _kind == NotchKind.Idle && MaximizedOn(mon);
        }
        int low = lowered ? 1 : _under ? 2 : 0;
        if (low != _low)
        {
            _low = low;
            var after = low == 1 ? Win32.HWND_NOTOPMOST : low == 2 ? Win32.HWND_BOTTOM : Win32.HWND_TOPMOST;
            if (low == 2) Win32.SetWindowPos(_hwnd, Win32.HWND_NOTOPMOST, 0, 0, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOMOVE | Win32.SWP_NOACTIVATE);
            Win32.SetWindowPos(_hwnd, after, 0, 0, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOMOVE | Win32.SWP_NOACTIVATE);
        }
        if (_topT == 1f) KeepOnTop(low != 0);
        PollClick();
        if (_detailT > 0f)
        {
            _detailT -= dt;
            input.Kind = NotchKind.Detail;
        }
        _in = input;
        if (input.Kind != _kind)
        {
            _alpha = Mathf.Max(0f, _alpha - dt * 9f);
            if (_alpha <= 0f)
            {
                _kind = input.Kind;
                _since = 0f;
            }
        }
        else _alpha = Mathf.Min(1f, _alpha + dt * 5f);
        _since += dt;
        var txt = (input.Text ?? "").Replace('\n', ' ').Trim();
        if (txt != _text) { _text = txt; _fitW = -1f; }
        _target = _kind switch
        {
            NotchKind.Idle => new Vector2(220, 36),
            NotchKind.Detail => new Vector2(360, 112),
            _ => new Vector2(360, 72),
        };
        float k = 1f - Mathf.Exp(-dt * 10f);
        _size = _size.Lerp(_target, k);
        if (_size.DistanceTo(_target) < 0.4f) _size = _target;
        var need = _size == _target ? _target : new Vector2(Mathf.Max(_size.X, _target.X), Mathf.Max(_size.Y, _target.Y));
        if (_size == _target) SetRegion(_target);
        else if (need.X > _regionSize.X + 0.5f || need.Y > _regionSize.Y + 0.5f) SetRegion(need);
        _c.QueueRedraw();
    }

    static bool MaximizedOn(Rect2I mon)
    {
        var fg = Win32.GetForegroundWindow();
        if (fg == IntPtr.Zero || !Win32.IsZoomed(fg)) return false;
        return Desktop.BoundsOf(fg) is { } r && r.Intersects(mon) && r.Position.Y <= mon.Position.Y + 8;
    }

    void KeepOnTop(bool lowered)
    {
        if (lowered) return;
        var p = Pill(_size).GetCenter();
        Win32.GetWindowRect(_hwnd, out var r);
        var hit = Win32.WindowFromPoint(new Win32.POINT { X = r.Left + (int)p.X, Y = r.Top + (int)p.Y });
        if (hit == IntPtr.Zero || Win32.GetAncestor(hit, 2) == _hwnd) return;
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOMOVE | Win32.SWP_NOACTIVATE);
    }

    void PollClick()
    {
        bool lmb = Win32.KeyDown(0x01);
        if (lmb && !_prevLmb && Win32.GetCursorPos(out var c) && Win32.GetWindowRect(_hwnd, out var r))
        {
            var local = new Vector2(c.X - r.Left, c.Y - r.Top);
            if (Pill(_size).Grow(2f).HasPoint(local)) _detailT = _detailT > 0f ? 0f : 6f;
        }
        _prevLmb = lmb;
    }

    static Rect2 Pill(Vector2 size) => new(new Vector2((W - size.X) * 0.5f, Top), size);

    static float Radius(Vector2 size) => Mathf.Min(size.Y * 0.5f, 30f);

    void SetRegion(Vector2 size)
    {
        if (size == _regionSize) return;
        _regionSize = size;
        _w.MousePassthroughPolygon = Capsule(Pill(size).Grow(1.5f), Radius(size) + 1.5f);
    }

    static Vector2[] Capsule(Rect2 r, float rad)
    {
        rad = Mathf.Min(rad, Mathf.Min(r.Size.X, r.Size.Y) * 0.5f);
        var pts = new List<Vector2>();
        var centers = new[]
        {
            new Vector2(r.End.X - rad, r.Position.Y + rad),
            new Vector2(r.End.X - rad, r.End.Y - rad),
            new Vector2(r.Position.X + rad, r.End.Y - rad),
            new Vector2(r.Position.X + rad, r.Position.Y + rad),
        };
        for (int c = 0; c < 4; c++)
        {
            float a0 = -Mathf.Pi * 0.5f + c * Mathf.Pi * 0.5f;
            for (int i = 0; i < 8; i++)
            {
                float a = a0 + i / 8f * Mathf.Pi * 0.5f;
                pts.Add(centers[c] + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * rad);
            }
        }
        return pts.ToArray();
    }

    static bool Inside(Rect2 r, float rad, Vector2 p)
    {
        if (!r.HasPoint(p)) return false;
        float cx = Mathf.Clamp(p.X, r.Position.X + rad, r.End.X - rad);
        float cy = Mathf.Clamp(p.Y, r.Position.Y + rad, r.End.Y - rad);
        return p.DistanceSquaredTo(new Vector2(cx, cy)) <= rad * rad;
    }

    void Paint()
    {
        if (!_shown) return;
        var r = Pill(_size);
        float rad = Radius(_size);
        var box = new StyleBoxFlat { BgColor = new Color(0f, 0f, 0f, 0.97f), BorderColor = new Color(1f, 1f, 1f, 0.09f), AntiAliasing = true, AntiAliasingSize = 1f };
        box.SetBorderWidthAll(1);
        box.SetCornerRadiusAll((int)rad);
        _c.DrawStyleBox(box, r);
        var inner = r.Grow(-4f);
        float irad = Mathf.Max(1f, rad - 4f);
        var dot = new Color(1f, 1f, 1f, 0.07f);
        for (float y = 7f; y < H; y += 6f)
            for (float x = 5f; x < W; x += 6f)
            {
                var p = new Vector2(x, y);
                if (Inside(inner, irad, p)) _c.DrawCircle(p, 0.85f, dot, true, -1f, true);
            }
        float a = _alpha * Mathf.Clamp(1f - (_size - _target).Length() / 60f, 0f, 1f);
        if (a <= 0.01f) return;
        switch (_kind)
        {
            case NotchKind.Idle: PaintIdle(r, a); break;
            case NotchKind.Listening: PaintListening(r, a); break;
            case NotchKind.Thinking: PaintThinking(r, a); break;
            case NotchKind.Speaking: PaintSpeaking(r, a); break;
            case NotchKind.Say: PaintText(r, a, "SAPO DICE", Red); break;
            case NotchKind.Hermes: PaintText(r, a, "HERMES", Red); break;
            case NotchKind.Detail: PaintDetail(r, a); break;
        }
    }

    void Label(Vector2 at, string s, Color c, int size = 10) => _c.DrawString(_label, at, s, HorizontalAlignment.Left, -1, size, c);

    void Text(Vector2 at, string s, Color c, int size = 13) => _c.DrawString(_font, at, s, HorizontalAlignment.Left, -1, size, c);

    string Fit(string s, float width, int size)
    {
        if (_fitW == width) return _fit;
        _fitW = width;
        _fit = s;
        if (_font.GetStringSize(s, HorizontalAlignment.Left, -1, size).X <= width) return _fit;
        int lo = 0, hi = s.Length;
        while (lo < hi)
        {
            int mid = (lo + hi + 1) / 2;
            if (_font.GetStringSize(s[..mid] + "…", HorizontalAlignment.Left, -1, size).X <= width) lo = mid;
            else hi = mid - 1;
        }
        _fit = s[..lo].TrimEnd() + "…";
        return _fit;
    }

    string FitTail(string s, float width, int size)
    {
        if (_font.GetStringSize(s, HorizontalAlignment.Left, -1, size).X <= width) return s;
        int lo = 0, hi = s.Length;
        while (lo < hi)
        {
            int mid = (lo + hi) / 2;
            if (_font.GetStringSize("…" + s[mid..], HorizontalAlignment.Left, -1, size).X <= width) hi = mid;
            else lo = mid + 1;
        }
        return "…" + s[lo..].TrimStart();
    }

    void PaintIdle(Rect2 r, float a)
    {
        float y = r.Position.Y + r.Size.Y * 0.5f;
        float pulse = 0.55f + 0.45f * (0.5f + 0.5f * Mathf.Sin(_time * 1.6f));
        var accent = _in.Connected ? Red : Grey;
        _c.DrawCircle(new Vector2(r.Position.X + 20f, y), 4f, new Color(accent, a * pulse), true, -1f, true);
        Label(new Vector2(r.Position.X + 32f, y + 4f), _in.Asleep ? "ZZZ" : "SAPO", new Color(Grey, a));
        var clock = DateTime.Now.ToString("HH:mm");
        var sz = _font.GetStringSize(clock, HorizontalAlignment.Left, -1, 13);
        Text(new Vector2(r.End.X - 20f - sz.X, y + 5f), clock, new Color(Colors.White, a));
    }

    void Header(Rect2 r, string label, Color accent, float a)
    {
        _c.DrawCircle(new Vector2(r.Position.X + 74f, r.Position.Y + 22f), 2.5f, new Color(accent, a), true, -1f, true);
        Label(new Vector2(r.Position.X + 82f, r.Position.Y + 26f), label, new Color(Grey, a));
    }

    void PaintListening(Rect2 r, float a)
    {
        var ic = new Vector2(r.Position.X + 38f, r.Position.Y + r.Size.Y * 0.5f);
        float beat = 0.5f + 0.5f * Mathf.Sin(_time * 7f);
        _c.DrawCircle(ic, 15f + beat, new Color(Ear, 0.16f * a), true, -1f, true);
        _c.DrawArc(ic, 13f + beat, 0f, Mathf.Tau, 40, new Color(Ear, 0.95f * a), 3f, true);
        for (int i = 0; i < 2; i++)
        {
            float t = Mathf.PosMod(_since * 1.1f + i * 0.5f, 1f);
            _c.DrawArc(ic, 14f + t * 12f, 0f, Mathf.Tau, 40, new Color(Ear, (1f - t) * 0.7f * a), 2f, true);
        }
        Header(r, "ESCUCHANDO", Ear, a);
        float x0 = r.Position.X + 82f, yc = r.Position.Y + 48f;
        for (int col = 0; col < 34; col++)
        {
            float x = x0 + col * 7.5f;
            if (x > r.End.X - 26f) break;
            float h = 0.25f + 0.75f * Mathf.Abs(Mathf.Sin(_time * 5f + col * 0.55f) * Mathf.Sin(_time * 2.3f + col * 0.21f));
            int n = 1 + (int)(h * 3f);
            for (int j = -n; j <= n; j++) _c.DrawCircle(new Vector2(x, yc + j * 4.5f), 1.4f, new Color(Ear, a * (j == 0 ? 1f : 0.75f)), true, -1f, true);
        }
    }

    void PaintThinking(Rect2 r, float a)
    {
        var ic = new Vector2(r.Position.X + 38f, r.Position.Y + r.Size.Y * 0.5f);
        for (int i = 0; i < 3; i++)
        {
            float t = Mathf.Max(0f, Mathf.Sin(_since * 5f - i * 0.9f));
            var p = ic + new Vector2((i - 1) * 10f, -t * 6f);
            _c.DrawCircle(p, 3.6f, new Color(i == 1 ? Red : Colors.White, a * (0.55f + 0.45f * t)), true, -1f, true);
        }
        Header(r, "PENSANDO", Red, a);
        int lit = (int)(_since * 6f) % 14;
        for (int i = 0; i < 14; i++)
        {
            float d = Mathf.PosMod(lit - i, 14);
            float k = Mathf.Clamp(1f - d / 5f, 0.12f, 1f);
            _c.DrawCircle(new Vector2(r.Position.X + 86f + i * 12f, r.Position.Y + 48f), 2.2f, new Color(Colors.White, a * k), true, -1f, true);
        }
    }

    void PaintSpeaking(Rect2 r, float a)
    {
        var ic = new Vector2(r.Position.X + 20f, r.Position.Y + r.Size.Y * 0.5f);
        float lvl = Mathf.Clamp(_in.Level, 0f, 1f);
        for (int col = 0; col < 7; col++)
        {
            float shape = 0.45f + 0.55f * Mathf.Abs(Mathf.Sin(col * 1.7f + _time * 9f));
            int n = Mathf.Clamp(Mathf.RoundToInt((0.25f + lvl * 0.75f) * shape * 5f), 1, 5);
            for (int row = 0; row < 5; row++)
            {
                bool on = row < n;
                var p = new Vector2(ic.X + col * 5.5f, ic.Y + 9f - row * 4.5f);
                _c.DrawCircle(p, 1.5f, on ? new Color(row == 4 ? Red : Colors.White, a) : new Color(Dim, a), true, -1f, true);
            }
        }
        Header(r, "HABLANDO", Red, a);
        float w = r.End.X - 26f - (r.Position.X + 74f);
        if (_text.Length > 0) Text(new Vector2(r.Position.X + 74f, r.Position.Y + 52f), FitTail(_text, w, 13), new Color(Colors.White, a));
    }

    void PaintText(Rect2 r, float a, string label, Color accent)
    {
        var ic = new Vector2(r.Position.X + 38f, r.Position.Y + r.Size.Y * 0.5f);
        if (_kind == NotchKind.Hermes)
        {
            _c.DrawArc(ic, 13f, 0f, Mathf.Tau, 40, new Color(Red, a), 2.5f, true);
            float t = Mathf.PosMod(_since, 1.6f) / 1.6f;
            _c.DrawArc(ic, 13f, -Mathf.Pi * 0.5f, -Mathf.Pi * 0.5f + Mathf.Tau * t, 40, new Color(Colors.White, a), 2.5f, true);
            var hs = _font.GetStringSize("H", HorizontalAlignment.Left, -1, 14);
            Text(ic + new Vector2(-hs.X * 0.5f, 5f), "H", new Color(Colors.White, a), 14);
        }
        else
        {
            for (int i = 0; i < 9; i++)
            {
                var p = ic + new Vector2((i % 3 - 1) * 7f, (i / 3 - 1) * 7f);
                bool on = i != 6 || Mathf.PosMod(_time, 1.2f) < 0.6f;
                _c.DrawCircle(p, 2.2f, new Color(i == 4 ? Red : Colors.White, on ? a : a * 0.2f), true, -1f, true);
            }
        }
        Header(r, label, accent, a);
        float w = r.End.X - 26f - (r.Position.X + 74f);
        if (_text.Length > 0) Text(new Vector2(r.Position.X + 74f, r.Position.Y + 52f), Fit(_text, w, 13), new Color(Colors.White, a));
    }

    void PaintDetail(Rect2 r, float a)
    {
        float x = r.Position.X + 26f, y = r.Position.Y + 24f;
        _c.DrawCircle(new Vector2(x + 2f, y - 4f), 3f, new Color(_in.Connected ? Red : Grey, a), true, -1f, true);
        Label(new Vector2(x + 12f, y), _in.Connected ? "SAPO · CONECTADO" : "SAPO · SIN CEREBRO", new Color(Grey, a));
        var clock = DateTime.Now.ToString("HH:mm");
        var sz = _font.GetStringSize(clock, HorizontalAlignment.Left, -1, 13);
        Text(new Vector2(r.End.X - 26f - sz.X, y + 1f), clock, new Color(Colors.White, a));
        Bar(new Vector2(x, y + 24f), "ÁNIMO", _in.Mood, false, a);
        Bar(new Vector2(x, y + 44f), "ENERGÍA", _in.Energy, false, a);
        Bar(new Vector2(x, y + 64f), "HAMBRE", _in.Hunger, true, a);
    }

    void Bar(Vector2 at, string name, float v, bool warnHigh, float a)
    {
        Label(at, name, new Color(Grey, a));
        int n = 20, lit = Mathf.Clamp(Mathf.RoundToInt(v * n), 0, n);
        bool warn = warnHigh ? v > 0.7f : v < 0.25f;
        for (int i = 0; i < n; i++)
        {
            var p = new Vector2(at.X + 90f + i * 10f, at.Y - 4f);
            var c = i < lit ? (warn ? Red : Colors.White) : Dim;
            _c.DrawCircle(p, 2.6f, new Color(c, a), true, -1f, true);
        }
        var pct = Mathf.RoundToInt(v * 100f).ToString();
        var sz = _font.GetStringSize(pct, HorizontalAlignment.Left, -1, 11);
        _c.DrawString(_font, new Vector2(at.X + 308f - sz.X, at.Y), pct, HorizontalAlignment.Left, -1, 11, new Color(Grey, a));
    }
}

public partial class Frog
{
    Notch _notch;
    bool _notchDemo;
    float _hermesT;
    string _hermesText = "";

    void SetupNotch()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
            if (a == "--notch-demo") _notchDemo = true;
        _notch = new Notch(this);
    }

    void NotchHermes(JsonElement root)
    {
        string t = root.TryGetProperty("title", out var ti) && ti.ValueKind == JsonValueKind.String ? ti.GetString() : "";
        if (string.IsNullOrWhiteSpace(t) && root.TryGetProperty("text", out var tx) && tx.ValueKind == JsonValueKind.String) t = tx.GetString();
        t = (t ?? "").Trim();
        int nl = t.IndexOf('\n');
        if (nl > 0) t = t[..nl];
        if (t.Length == 0) return;
        _hermesText = t.Length > 120 ? t[..120] : t;
        _hermesT = 8f;
    }

    void UpdateNotch(float dt)
    {
        if (_notch == null) return;
        _hermesT = Mathf.Max(0f, _hermesT - dt);
        var input = new NotchInput
        {
            Connected = _wsOpen,
            Energy = _pet?.Energy ?? 0.5f,
            Mood = _pet?.Mood ?? 0.5f,
            Hunger = _pet?.Hunger ?? 0.5f,
            Asleep = _state == State.Sleep,
            Level = _mouthLevel,
        };
        bool say = _bubble.Length > 0 && _bubbleT < _bubbleLife;
        if (_listening) input.Kind = NotchKind.Listening;
        else if (_speaking) { input.Kind = NotchKind.Speaking; input.Text = _bubble; }
        else if (_thinking) input.Kind = NotchKind.Thinking;
        else if (say) { input.Kind = NotchKind.Say; input.Text = _bubble; }
        else if (_hermesT > 0f) { input.Kind = NotchKind.Hermes; input.Text = _hermesText; }
        if (_notchDemo) DemoNotch(ref input);
        _notch.Update(dt, input, _desk, _hidden, _lowered);
    }

    int _demoStep = -1;

    void DemoNotch(ref NotchInput input)
    {
        int step = (int)(_time / 2f) % 7;
        input.Kind = (NotchKind)step;
        input.Connected = true;
        input.Text = input.Kind switch
        {
            NotchKind.Speaking => "Ya te puse la música, no me lo agradezcas tanto.",
            NotchKind.Say => "Llevas tres horas en eso, ¿seguro que es trabajo?",
            NotchKind.Hermes => "Hermes terminó sapo-jarvis.",
            _ => "",
        };
        input.Level = 0.5f + 0.5f * Mathf.Sin(_time * 11f) * Mathf.Sin(_time * 3.7f);
        if (step != _demoStep)
        {
            _demoStep = step;
            GD.Print($"notch demo: {input.Kind}");
        }
    }
}
