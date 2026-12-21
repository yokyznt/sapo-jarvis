using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public enum NotchKind { Idle, Listening, Thinking, Speaking, Say, Hermes, Detail, Dock }

public enum NotchEvent { None, Undock, Pet, Prefs, Sound, Timer }

public struct NotchInput
{
    public NotchKind Kind;
    public string Text;
    public float Level;
    public bool Connected;
    public float Energy, Mood, Hunger;
    public bool Asleep, Docked, Happy, Dragging;
    public Color Body, Outline, WearColor;
    public string Wear;
}

public sealed class Notch
{
    const int W = 460, H = 112, Row = 30, SlotW = 40;
    static readonly Vector2 BarSize = new(72, 6);
    const float BarY = 5f;
    Color Red = new("d71921");
    static readonly Dictionary<string, Color> Accents = new()
    {
        ["rojo"] = new("d71921"), ["blanco"] = new("ededed"), ["verde"] = new("3ddc84"), ["azul"] = new("38a3ff"), ["ambar"] = new("ffb020"), ["morado"] = new("a970ff"),
    };
    bool _always = true, _dotsOn = true, _hoverOpen = true, _secs, _h24, _statsOn = true, _dateOn = true;
    string _rest = "mini", _pos = "centro", _fill = "negro", _miniKind = "hora";
    bool _timerBtns = true, _soundBtn = true, _soundOn = true;
    DateTime _timerEnd;
    int _timerMin, _doneMin;

    public int DoneMinutes => _doneMin;
    readonly Rect2[] _chips = new Rect2[5];
    static readonly int[] TimerSteps = { 5, 15, 25 };

    public int TimerMinutes => _timerMin;
    bool TimerOn => _timerMin > 0;
    float _springK = 1f, _bounce = 0.68f, _optT;
    bool _clickOpen;

    bool MiniNow => _kind == NotchKind.Idle && !_hover && !_in.Docked && !Peek && (_rest == "mini" || TimerOn);
    bool Chips => _timerBtns || _soundBtn;

    void ReadOptions()
    {
        _always = Config.GetBool("notch_siempre", true);
        _rest = Config.GetString("notch_reposo", "mini");
        Red = Accents.TryGetValue(Config.GetString("notch_color", "rojo"), out var ac) ? ac : Accents["rojo"];
        _dotsOn = Config.GetBool("notch_puntos", true);
        _hoverOpen = Config.GetBool("notch_hover", true);
        _h24 = Config.GetString("notch_reloj", "12") == "24";
        _secs = Config.GetBool("notch_segundos", false);
        _statsOn = Config.GetBool("notch_stats", true);
        _dateOn = Config.GetBool("notch_fecha", true);
        _pos = Config.GetString("notch_pos", "centro");
        _fill = Config.GetString("notch_fondo", "negro");
        _miniKind = Config.GetString("notch_mini", "hora");
        _timerBtns = Config.GetBool("notch_timer", true);
        _soundBtn = Config.GetBool("notch_sonido", true);
        _soundOn = Config.GetBool("sounds", true);
        (_springK, _bounce) = Config.GetString("notch_anim", "rebote") switch
        {
            "suave" => (0.8f, 1f),
            "rapida" => (1.6f, 0.82f),
            _ => (1f, 0.68f),
        };
    }

    string Clock(DateTime n)
    {
        var s = _secs ? ":" + n.Second.ToString("00") : "";
        if (_h24) return n.Hour.ToString("00") + ":" + n.Minute.ToString("00") + s;
        int h = n.Hour % 12 == 0 ? 12 : n.Hour % 12;
        return h.ToString("00") + ":" + n.Minute.ToString("00") + s + (n.Hour < 12 ? " a. m." : " p. m.");
    }

    string MiniText()
    {
        if (TimerOn) return Remaining();
        var s = Clock(DateTime.Now);
        if (_miniKind == "bateria" && SysStats.Battery >= 0) s += "  " + SysStats.Battery + "%";
        return s;
    }

    string Remaining()
    {
        var left = _timerEnd - DateTime.Now;
        if (left < TimeSpan.Zero) left = TimeSpan.Zero;
        return (int)left.TotalMinutes + ":" + left.Seconds.ToString("00");
    }

    float MiniLead => TimerOn ? 16f : _miniKind == "sapo" ? 28f : 12f;

    void PaintMini(Rect2 r, float a)
    {
        var text = MiniText();
        float lead = MiniLead;
        float w = Width(text, 12) + lead;
        float cy = r.Position.Y + r.Size.Y * 0.5f;
        float x = r.Position.X + (r.Size.X - w) * 0.5f;
        if (TimerOn) TimerRing(new Vector2(x + 5f, cy), 5.5f, a);
        else if (_miniKind == "sapo") MiniFrog(new Vector2(x + 11f, cy + 1f), a, 0.7f);
        else _c.DrawCircle(new Vector2(x + 3f, cy), 3f, new Color(_in.Connected ? Red : Grey, a * (0.6f + 0.4f * Mathf.Sin(_time * 1.6f))), true, -1f, true);
        Text(new Vector2(x + lead, cy + 4.5f), text, new Color(Colors.White, a), 12);
    }

    void TimerRing(Vector2 c, float rad, float a)
    {
        float total = _timerMin * 60f;
        float left = Mathf.Clamp((float)(_timerEnd - DateTime.Now).TotalSeconds / total, 0f, 1f);
        _c.DrawArc(c, rad, 0f, Mathf.Tau, 24, new Color(Dim, a), 2f, true);
        if (left > 0f) _c.DrawArc(c, rad, -Mathf.Pi * 0.5f, -Mathf.Pi * 0.5f + Mathf.Tau * left, 24, new Color(Red, a), 2f, true);
    }

    Color Fill(float alpha) => _fill switch
    {
        "vidrio" => new Color(0.05f, 0.06f, 0.07f, 0.74f * alpha),
        "sapo" => new Color(Color.FromHsv(_in.Body.H, Mathf.Min(1f, _in.Body.S * 0.7f), 0.17f), 0.97f * alpha),
        _ => new Color(0f, 0f, 0f, 0.97f * alpha),
    };

    static readonly Color Ear = new("38d9ff");
    static readonly Color Grey = new("8c8c8c");
    static readonly Color Dim = new("3a3a3a");
    static readonly Color BarFill = new(0.80f, 0.80f, 0.82f, 0.96f);
    static readonly string[] Days = { "dom.", "lun.", "mar.", "mié.", "jue.", "vie.", "sáb." };
    static readonly string[] Months = { "ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sept.", "oct.", "nov.", "dic." };

    readonly Window _w;
    readonly Control _c;
    readonly IntPtr _hwnd;
    readonly Font _font, _label;
    readonly StyleBoxFlat _box = new() { AntiAliasing = true, AntiAliasingSize = 1f };
    Vector2 _size = new(200, Row), _target = new(200, Row);
    float _open, _openTarget;
    NotchKind _kind = NotchKind.Idle;
    NotchInput _in;
    string _text = "", _wrapKey = "";
    List<string> _lines = new();
    float _alpha = 1f, _time, _since, _topT, _hoverT, _leaveT;
    bool _shown, _prevLmb, _hover, _detail, _pressFrog, _enabled;
    int _low = -1;
    Vector2 _pressAt;
    Vector2I _origin;
    Rect2I _mon;
    Rect2 _regionRect = new(-1, -1, 0, 0);
    Rect2 _slot, _gear, _chev;
    string _mode = "";
    NotchEvent _event;

    public bool Visible => _shown;
    public bool Peek;
    public bool Enabled => _enabled;
    public int Fps
    {
        get
        {
            if (!_shown) return 0;
            if (Moving || _alpha < 1f || _in.Dragging) return _hz;
            if (_open <= 0f) return 0;
            if (_kind is NotchKind.Idle or NotchKind.Detail) return _in.Docked ? 12 : 0;
            return _kind is NotchKind.Say or NotchKind.Hermes ? 30 : _hz;
        }
    }
    int _paintKey;
    float _openV, _pre, _preV, _preGoal;
    Vector2 _sizeV;
    int _hz = 60;

    bool Moving => _open != _openTarget || _openV != 0f || _size != _target || _sizeV != Vector2.Zero || _pre != _preGoal || _preV != 0f;

    static void Spring(ref float x, ref float v, float goal, float hz, float zeta, float dt)
    {
        float w = Mathf.Tau * hz;
        int n = Mathf.Clamp(Mathf.CeilToInt(dt / 0.004f), 1, 12);
        float h = dt / n;
        for (int i = 0; i < n; i++)
        {
            v += (-w * w * (x - goal) - 2f * zeta * w * v) * h;
            x += v * h;
        }
        float s = Mathf.Max(1f, Mathf.Abs(goal));
        if (Mathf.Abs(x - goal) < 0.002f * s && Mathf.Abs(v) < 0.02f * s)
        {
            x = goal;
            v = 0f;
        }
    }
    readonly StyleBoxFlat _mini = new() { AntiAliasing = true };
    ImageTexture _dots;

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
        _c = new Control { Size = new Vector2(W, H), MouseFilter = Control.MouseFilterEnum.Ignore, TextureRepeat = CanvasItem.TextureRepeatEnum.Enabled };
        var img = Image.CreateEmpty(6, 6, false, Image.Format.Rgba8);
        foreach (var (x, y) in new[] { (2, 2), (3, 2), (2, 3), (3, 3) }) img.SetPixel(x, y, new Color(1f, 1f, 1f, 0.5f));
        _dots = ImageTexture.CreateFromImage(img);
        _c.Draw += Paint;
        _w.AddChild(_c);
        parent.AddChild(_w);
        _w.Visible = true;
        _hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, _w.GetWindowId());
        long ex = (long)Win32.GetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE);
        ex = (ex | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE) & ~Win32.WS_EX_APPWINDOW;
        Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
        Win32.SetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE, (IntPtr)ex);
        Win32.NoFrame(_hwnd);
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, -16000, -16000, W, H, Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED);
        var sys = new SystemFont { FontNames = new[] { "Space Mono", "Doto", "Consolas", "Courier New" }, FontWeight = 400, Antialiasing = TextServer.FontAntialiasing.Gray };
        _font = sys;
        _label = new FontVariation { BaseFont = sys, SpacingGlyph = 1 };
        SetRegion(BarRect().Grow(2f));
    }

    public NotchEvent TakeEvent()
    {
        var e = _event;
        _event = NotchEvent.None;
        return e;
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

    public bool DockZone(Vector2 screen)
    {
        if (!_shown) return false;
        var l = screen - (Vector2)_origin;
        return l.Y >= 0f && l.Y < 84f && Mathf.Abs(l.X - W * 0.5f) < 210f;
    }

    public void Update(float dt, NotchInput input, Desktop desk, bool hide, bool lowered)
    {
        dt = Mathf.Min(dt, 0.1f);
        _time += dt;
        _optT -= dt;
        if (_optT <= 0f)
        {
            _optT = 0.5f;
            ReadOptions();
        }
        var mode = Config.GetString("notch", "principal").Trim().ToLowerInvariant();
        _enabled = mode is not ("apagado" or "off" or "no");
        var mon = PickMonitor(desk.Areas, mode);
        bool off = !_enabled || mon.Size.X == 0 || !_always && (hide || desk.FullscreenOn(mon) || desk.GameRunning && desk.GameMonitor == mon);
        if (off)
        {
            if (_shown) Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
            _shown = false;
            _low = -1;
            _open = _openV = _pre = _preV = 0f;
            _sizeV = Vector2.Zero;
            _prevLmb = Win32.KeyDown(0x01);
            return;
        }
        if (mon != _mon || mode + _pos != _mode || !_shown)
        {
            _mon = mon;
            _mode = mode + _pos;
            int ox = _pos switch
            {
                "izquierda" => mon.Position.X + 24,
                "derecha" => mon.End.X - W - 24,
                _ => mon.Position.X + (mon.Size.X - W) / 2,
            };
            _origin = new Vector2I(ox, mon.Position.Y);
            Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, _origin.X, _origin.Y, W, H, Win32.SWP_NOACTIVATE);
            if (!_shown) Win32.ShowWindow(_hwnd, Win32.SW_SHOWNOACTIVATE);
            _shown = true;
            _low = -1;
        }
        int low = lowered && _open < 0.5f ? 1 : 0;
        if (low != _low)
        {
            _low = low;
            Win32.SetWindowPos(_hwnd, low == 1 ? Win32.HWND_NOTOPMOST : Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOMOVE | Win32.SWP_NOACTIVATE);
        }
        _topT -= dt;
        if (_topT <= 0f)
        {
            _topT = 0.5f;
            KeepOnTop(low != 0);
            _hz = Mathf.Clamp(Mathf.RoundToInt(DisplayServer.ScreenGetRefreshRate(DisplayServer.WindowGetCurrentScreen(_w.GetWindowId()))), 60, 120);
        }
        Win32.GetCursorPos(out var cp);
        var cur = new Vector2(cp.X, cp.Y);
        var local = cur - (Vector2)_origin;
        bool lmb = Win32.KeyDown(0x01);
        UpdateHover(dt, local, lmb, input.Dragging);
        if (_hover && input.Kind == NotchKind.Idle && _detail) input.Kind = NotchKind.Detail;
        _in = input;
        if (input.Kind != _kind)
        {
            _alpha = Mathf.Max(0f, _alpha - dt * 14f);
            if (_alpha <= 0f)
            {
                _kind = input.Kind;
                _since = 0f;
            }
        }
        else _alpha = Mathf.Min(1f, _alpha + dt * 5f);
        _since += dt;
        if (TimerOn && DateTime.Now >= _timerEnd)
        {
            _event = NotchEvent.Timer;
            _doneMin = _timerMin;
            _timerMin = 0;
        }
        var txt = (input.Text ?? "").Replace('\n', ' ').Trim();
        if (txt != _text) _text = txt;
        _openTarget = _kind != NotchKind.Idle || _hover || Peek || _rest != "barra" || TimerOn || _in.Docked ? 1f : 0f;
        if (_openTarget > 0f && (_statsOn && !MiniNow || MiniNow && _miniKind == "bateria")) SysStats.Want();
        _target = Layout();
        bool opening = _openTarget > _open;
        Spring(ref _open, ref _openV, _openTarget, (opening ? 3.4f : 4.2f) * _springK, opening ? _bounce : 1f, dt);
        _open = Mathf.Clamp(_open, 0f, 1.06f);
        Spring(ref _size.X, ref _sizeV.X, _target.X, 3.8f * _springK, Mathf.Max(_bounce, 0.7f), dt);
        Spring(ref _size.Y, ref _sizeV.Y, _target.Y, 3.2f * _springK, Mathf.Min(1f, Mathf.Max(_bounce, 0.7f) + 0.08f), dt);
        _size = _size.Clamp(BarSize, new Vector2(W - 4f, H - 4f));
        Spring(ref _pre, ref _preV, _preGoal, 5f, 0.55f, dt);
        UpdateRects();
        PollClick(cur, local, lmb);
        FitRegion();
        int key = HashCode.Combine(_in.Docked, _in.Body, _in.Wear, _in.Dragging, _open > 0f ? (int)_time : -1, _kind);
        if (Fps > 0 || key != _paintKey)
        {
            _paintKey = key;
            _c.QueueRedraw();
        }
    }

    void UpdateHover(float dt, Vector2 local, bool lmb, bool dragging)
    {
        bool zone;
        if (_open < 0.5f) zone = local.Y >= 0f && local.Y < 18f && Mathf.Abs(local.X - W * 0.5f) < 80f;
        else zone = local.Y >= 0f && Shape(1f).Grow(14f).HasPoint(local);
        if (dragging) zone = false;
        _clickOpen = zone && lmb && !_prevLmb;
        if (zone && lmb && !_hover && !_pressFrog && _hoverOpen) zone = false;
        _preGoal = zone && _openTarget <= 0f ? 1f : 0f;
        if (zone)
        {
            _leaveT = 0f;
            _hoverT += dt;
            if (_hoverOpen ? _hoverT > 0.12f : _clickOpen) _hover = true;
        }
        else
        {
            _hoverT = 0f;
            if (_pressFrog) return;
            _leaveT += dt;
            if (_leaveT > 0.45f) { _hover = false; _detail = false; }
        }
    }

    Vector2 Layout()
    {
        switch (_kind)
        {
            case NotchKind.Idle: return MiniNow ? new Vector2(Mathf.Ceil(Width(MiniText(), 12)) + MiniLead + 24f, 22f) : new Vector2(440, Row);
            case NotchKind.Detail: return new Vector2(440, Row + (Chips ? 94 : 66));
            case NotchKind.Listening: return new Vector2(220, Row);
            case NotchKind.Thinking: return new Vector2(200, Row);
            case NotchKind.Dock: return new Vector2(260, Row);
        }
        if (_text.Length == 0) return new Vector2(200, Row);
        float tw = _font.GetStringSize(_text, HorizontalAlignment.Left, -1, 12).X;
        float w = Mathf.Clamp(tw + SlotW + 22f, 200f, 440f);
        Wrap(w - SlotW - 18f);
        return new Vector2(w, _lines.Count > 1 ? 48 : Row);
    }

    void Wrap(float width)
    {
        var key = width + "|" + _text;
        if (key == _wrapKey) return;
        _wrapKey = key;
        _lines = new List<string>();
        var line = "";
        foreach (var word in _text.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var t = line.Length == 0 ? word : line + " " + word;
            if (line.Length > 0 && _font.GetStringSize(t, HorizontalAlignment.Left, -1, 12).X > width)
            {
                _lines.Add(line);
                line = word;
            }
            else line = t;
        }
        if (line.Length > 0) _lines.Add(line);
    }

    Rect2 BarRect()
    {
        var s = BarSize + new Vector2(30f, 2f) * _pre;
        return new Rect2(new Vector2((W - s.X) * 0.5f, BarY - _pre * 1.5f), s);
    }

    Rect2 Open(Vector2 size) => new(new Vector2((W - size.X) * 0.5f, 0f), size);

    Rect2 Shape(float e)
    {
        var a = BarRect();
        var b = Open(_size);
        return new Rect2(a.Position.Lerp(b.Position, e), a.Size.Lerp(b.Size, e));
    }

    static float Ease(float t) => 1f - Mathf.Pow(1f - Mathf.Clamp(t, 0f, 1f), 3f);

    void UpdateRects()
    {
        var r = Open(_size);
        _slot = new Rect2(r.Position.X + 4f, 0f, SlotW, Row);
        _chev = new Rect2(r.End.X - 30f, 0f, 26f, Row);
        _gear = new Rect2(r.End.X - 56f, 0f, 26f, Row);
        float cx = r.Position.X + 16f, cy = Row + 64f;
        for (int i = 0; i < 4; i++)
        {
            float w = i < 3 ? 52f : 70f;
            _chips[i] = _timerBtns ? new Rect2(cx, cy, w, 22f) : new Rect2();
            cx += w + 6f;
        }
        _chips[4] = _soundBtn ? new Rect2(r.End.X - 16f - 96f, cy, 96f, 22f) : new Rect2();
    }

    void PollClick(Vector2 cur, Vector2 local, bool lmb)
    {
        bool live = _open > 0.9f && _alpha > 0.5f;
        if (lmb && !_prevLmb && live)
        {
            bool info = _kind is NotchKind.Idle or NotchKind.Detail;
            if (_in.Docked && _slot.HasPoint(local)) { _pressFrog = true; _pressAt = cur; }
            else if (info && _gear.HasPoint(local)) _event = NotchEvent.Prefs;
            else if (info && _chev.HasPoint(local)) _detail = !_detail;
            else if (_kind == NotchKind.Detail) ChipClick(local);
        }
        if (_pressFrog)
        {
            if (!lmb) { _pressFrog = false; _event = NotchEvent.Pet; }
            else if (cur.DistanceTo(_pressAt) > 8f) { _pressFrog = false; _event = NotchEvent.Undock; }
        }
        _prevLmb = lmb;
    }

    void ChipClick(Vector2 local)
    {
        for (int i = 0; i < 3; i++)
            if (_chips[i].HasPoint(local))
            {
                _timerMin = TimerSteps[i];
                _timerEnd = DateTime.Now.AddMinutes(_timerMin);
                _detail = false;
                _hover = false;
                return;
            }
        if (_chips[3].HasPoint(local) && TimerOn) _timerMin = 0;
        else if (_chips[4].HasPoint(local))
        {
            _soundOn = !_soundOn;
            _event = NotchEvent.Sound;
        }
    }

    void FitRegion()
    {
        Rect2 need;
        if (_open <= 0f && _openTarget <= 0f) need = BarRect().Grow(2f);
        else if (_open >= 1f && _openTarget >= 1f && _size == _target) need = Open(_target).Grow(2f);
        else
        {
            var a = Open(new Vector2(Mathf.Max(_size.X, _target.X), Mathf.Max(_size.Y, _target.Y))).Grow(2f);
            need = _regionRect.Size.X > 0 ? a.Merge(_regionRect) : a;
        }
        need = new Rect2(need.Position.Floor(), need.Size.Ceil());
        if (need != _regionRect) SetRegion(need);
    }

    void SetRegion(Rect2 r)
    {
        _regionRect = r;
        var p = r.Position;
        var e = r.End;
        e.Y = Mathf.Min(e.Y, H);
        _w.MousePassthroughPolygon = new[] { p, new Vector2(e.X, p.Y), e, new Vector2(p.X, e.Y) };
    }

    void KeepOnTop(bool lowered)
    {
        if (lowered) return;
        var p = Shape(Mathf.Clamp(_open, 0f, 1f)).GetCenter();
        var hit = Win32.WindowFromPoint(new Win32.POINT { X = _origin.X + (int)p.X, Y = _origin.Y + (int)p.Y });
        if (hit == IntPtr.Zero || Win32.GetAncestor(hit, 2) == _hwnd) return;
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, 0, 0, 0, 0, Win32.SWP_NOSIZE | Win32.SWP_NOMOVE | Win32.SWP_NOACTIVATE);
    }

    void Paint()
    {
        if (!_shown) return;
        float e = _open;
        var r = Shape(e);
        float ec = Mathf.Clamp(e, 0f, 1f);
        float topR = Mathf.Lerp(3f, 0f, ec), botR = Mathf.Min(Mathf.Lerp(3f, 14f, ec), r.Size.Y * 0.5f);
        var bar = _in.Docked ? new Color(_in.Body, 0.97f) : BarFill;
        if (_in.Dragging && _open < 0.5f) bar = bar.Lerp(Red, 0.5f + 0.5f * Mathf.Sin(_time * 6f));
        _box.BgColor = bar.Lerp(Fill(1f), Mathf.Clamp(e * 1.6f, 0f, 1f));
        bool dock = _kind == NotchKind.Dock && e > 0.5f;
        _box.BorderColor = dock ? new Color(Red, 0.9f) : new Color(0f, 0f, 0f, 0f);
        _box.SetBorderWidthAll(dock ? 2 : 0);
        _box.BorderWidthTop = 0;
        _box.CornerRadiusTopLeft = _box.CornerRadiusTopRight = Mathf.RoundToInt(topR);
        _box.CornerRadiusBottomLeft = _box.CornerRadiusBottomRight = Mathf.RoundToInt(botR);
        _c.DrawStyleBox(_box, r);
        if (e < 0.6f) return;
        if (_dotsOn && r.Size.Y > 26f)
        {
            var dot = new Color(1f, 1f, 1f, 0.12f * e);
            var inner = r.Grow(-5f);
            float body = Mathf.Max(0f, inner.End.Y - 8f);
            _c.DrawTextureRect(_dots, new Rect2(inner.Position.X, 2f, inner.Size.X, body), true, dot);
            _c.DrawTextureRect(_dots, new Rect2(inner.Position.X + 6f, 2f + body, Mathf.Max(0f, inner.Size.X - 12f), Mathf.Max(0f, inner.End.Y - 2f - body)), true, dot);
        }
        float a = _alpha * Mathf.Clamp((e - 0.75f) / 0.25f, 0f, 1f) * Mathf.Clamp(1f - (_size - _target).Length() / 90f, 0f, 1f);
        if (a <= 0.01f) return;
        var o = Open(_size);
        var c = new Vector2(_slot.GetCenter().X, Row * 0.5f);
        _c.DrawSetTransform(new Vector2(0f, (1f - Ease(_alpha)) * 6f));
        switch (_kind)
        {
            case NotchKind.Idle: if (MiniNow) PaintMini(o, a); else PaintInfo(o, a); break;
            case NotchKind.Detail: PaintInfo(o, a); PaintDetail(o, a); break;
            case NotchKind.Listening: PaintListening(o, c, a); break;
            case NotchKind.Thinking: PaintThinking(o, c, a); break;
            case NotchKind.Dock: PaintDock(o, c, a); break;
            default: PaintText(o, c, a); break;
        }
        _c.DrawSetTransform(Vector2.Zero);
    }

    void Label(Vector2 at, string s, Color c, int size = 9) => _c.DrawString(_label, at, s, HorizontalAlignment.Left, -1, size, c);

    void Text(Vector2 at, string s, Color c, int size = 12) => _c.DrawString(_font, at, s, HorizontalAlignment.Left, -1, size, c);

    float Width(string s, int size, bool label = false) => (label ? _label : _font).GetStringSize(s, HorizontalAlignment.Left, -1, size).X;

    void SlotIcon(Vector2 c, float a)
    {
        if (_in.Docked) MiniFrog(c, a);
        else _c.DrawCircle(c, 3.5f, new Color(_in.Connected ? Red : Grey, a * (0.6f + 0.4f * Mathf.Sin(_time * 1.6f))), true, -1f, true);
    }

    void PaintInfo(Rect2 r, float a)
    {
        float y = Row * 0.5f + 4f;
        SlotIcon(new Vector2(_slot.GetCenter().X, Row * 0.5f), a);
        var now = DateTime.Now;
        var date = Days[(int)now.DayOfWeek] + " " + now.Day + " " + Months[now.Month - 1];
        var clock = Clock(now);
        float x = _slot.End.X;
        if (TimerOn)
        {
            TimerRing(new Vector2(x + 6f, Row * 0.5f), 5.5f, a);
            var rem = Remaining();
            Text(new Vector2(x + 16f, y), rem, new Color(Red, a), 12);
            x += Width(rem, 12) + 26f;
        }
        else if (_dateOn)
        {
            Text(new Vector2(x, y), date, new Color(Grey, a), 11);
            x += Width(date, 11) + 8f;
        }
        Text(new Vector2(x, y), clock, new Color(Colors.White, a), 12);
        float rx = _gear.Position.X - 6f;
        var stats = new List<(string, int, bool)>();
        if (SysStats.Battery >= 0) stats.Add(("BAT", SysStats.Battery, SysStats.Battery < 20 && !SysStats.Charging));
        stats.Add(("RAM", SysStats.Ram, SysStats.Ram > 85));
        stats.Add(("GPU", SysStats.Gpu, SysStats.Gpu > 90));
        stats.Add(("CPU", SysStats.Cpu, SysStats.Cpu > 90));
        if (!_statsOn) stats.Clear();
        foreach (var (name, v, warn) in stats)
        {
            var val = v < 0 ? "--" : v + "%";
            float vw = Width(val, 11);
            Text(new Vector2(rx - vw, y), val, new Color(warn ? Red : Colors.White, a), 11);
            float lw = Width(name, 8, true);
            Label(new Vector2(rx - vw - 4f - lw, y - 1f), name, new Color(Grey, a), 8);
            rx -= vw + lw + 14f;
        }
        Gear(_gear.GetCenter(), a);
        var cc = _chev.GetCenter();
        float d = _detail ? -1f : 1f;
        var col = new Color(Colors.White, a * 0.85f);
        _c.DrawLine(cc + new Vector2(-4f, -2f * d), cc + new Vector2(0f, 2f * d), col, 1.5f, true);
        _c.DrawLine(cc + new Vector2(4f, -2f * d), cc + new Vector2(0f, 2f * d), col, 1.5f, true);
    }

    void Gear(Vector2 c, float a)
    {
        var col = new Color(Colors.White, a * 0.85f);
        for (int i = 0; i < 8; i++)
        {
            float t = i * Mathf.Tau / 8f;
            var d = new Vector2(Mathf.Cos(t), Mathf.Sin(t));
            _c.DrawLine(c + d * 4.5f, c + d * 6.5f, col, 2f, true);
        }
        _c.DrawArc(c, 4.2f, 0f, Mathf.Tau, 20, col, 1.6f, true);
        _c.DrawCircle(c, 1.4f, col, true, -1f, true);
    }

    void PaintDetail(Rect2 r, float a)
    {
        float x = r.Position.X + 16f, y = Row + 16f;
        Bar(new Vector2(x, y), "ÁNIMO", _in.Mood, false, a);
        Bar(new Vector2(x, y + 18f), "ENERGÍA", _in.Energy, false, a);
        Bar(new Vector2(x, y + 36f), "HAMBRE", _in.Hunger, true, a);
        float rx = r.End.X - 16f;
        var up = SysStats.Uptime;
        var lines = new List<(string, string, Color)>
        {
            ("CEREBRO", _in.Connected ? "conectado" : "sin conexión", _in.Connected ? Colors.White : Red),
            ("ENCENDIDA", up.Days > 0 ? $"{up.Days}d {up.Hours}h" : $"{up.Hours}h {up.Minutes}m", Colors.White),
        };
        if (SysStats.Battery >= 0) lines.Add(("BATERÍA", SysStats.Battery + "%" + (SysStats.Charging ? " +" : ""), Colors.White));
        else lines.Add(("SAPO", _in.Docked ? "en el notch" : "en el escritorio", Colors.White));
        for (int i = 0; i < lines.Count; i++)
        {
            var (name, val, col) = lines[i];
            float vw = Width(val, 11);
            Text(new Vector2(rx - vw, y + i * 18f), val, new Color(col, a), 11);
            Label(new Vector2(rx - vw - 6f - Width(name, 8, true), y + i * 18f - 1f), name, new Color(Grey, a), 8);
        }
        if (!Chips) return;
        for (int i = 0; i < 4; i++)
        {
            if (_chips[i].Size.X <= 0f) continue;
            bool cancel = i == 3;
            if (cancel && !TimerOn) continue;
            var label = cancel ? "Cancelar" : TimerSteps[i] + " min";
            bool lit = !cancel && TimerOn && _timerMin == TimerSteps[i];
            Chip(_chips[i], label, lit, a);
        }
        if (_chips[4].Size.X > 0f) Chip(_chips[4], _soundOn ? "Croacs: sí" : "Croacs: no", _soundOn, a);
    }

    void Chip(Rect2 r, string label, bool lit, float a)
    {
        var sb = _mini;
        sb.BgColor = new Color(lit ? Red : Colors.White, lit ? a * 0.9f : a * 0.09f);
        sb.SetCornerRadiusAll(11);
        _c.DrawStyleBox(sb, r);
        sb.SetCornerRadiusAll(7);
        float tw = Width(label, 11);
        Text(new Vector2(r.GetCenter().X - tw * 0.5f, r.Position.Y + 15f), label, new Color(Colors.White, a), 11);
    }

    void Bar(Vector2 at, string name, float v, bool warnHigh, float a)
    {
        Label(at, name, new Color(Grey, a), 8);
        int n = 14, lit = Mathf.Clamp(Mathf.RoundToInt(v * n), 0, n);
        bool warn = warnHigh ? v > 0.7f : v < 0.25f;
        for (int i = 0; i < n; i++)
            _c.DrawCircle(new Vector2(at.X + 62f + i * 7f, at.Y - 3f), 2f, new Color(i < lit ? (warn ? Red : Colors.White) : Dim, a), true, -1f, true);
    }

    void PaintListening(Rect2 r, Vector2 c, float a)
    {
        float beat = 0.5f + 0.5f * Mathf.Sin(_time * 7f);
        if (_in.Docked) MiniFrog(c, a);
        _c.DrawArc(c, 11f + beat, 0f, Mathf.Tau, 40, new Color(Ear, 0.9f * a), 2f, true);
        float t = Mathf.PosMod(_since * 1.1f, 1f);
        _c.DrawArc(c, 12f + t * 5f, 0f, Mathf.Tau, 40, new Color(Ear, (1f - t) * 0.6f * a), 1.5f, true);
        float x0 = _slot.End.X;
        Label(new Vector2(x0, Row * 0.5f + 4f), "ESCUCHANDO", new Color(Ear, a), 9);
        float wx = x0 + Width("ESCUCHANDO", 9, true) + 10f;
        for (int col = 0; col < 12; col++)
        {
            float x = wx + col * 6f;
            if (x > r.End.X - 14f) break;
            float h = 0.25f + 0.75f * Mathf.Abs(Mathf.Sin(_time * 5f + col * 0.55f) * Mathf.Sin(_time * 2.3f + col * 0.21f));
            int n = (int)(h * 2.5f);
            for (int j = -n; j <= n; j++) _c.DrawCircle(new Vector2(x, Row * 0.5f + j * 3.5f), 1.2f, new Color(Ear, a), true, -1f, true);
        }
    }

    void PaintThinking(Rect2 r, Vector2 c, float a)
    {
        if (_in.Docked) MiniFrog(c, a);
        else
            for (int i = 0; i < 3; i++)
            {
                float t = Mathf.Max(0f, Mathf.Sin(_since * 5f - i * 0.9f));
                _c.DrawCircle(c + new Vector2((i - 1) * 7f, -t * 4f), 2.6f, new Color(i == 1 ? Red : Colors.White, a * (0.55f + 0.45f * t)), true, -1f, true);
            }
        float x0 = _slot.End.X;
        Label(new Vector2(x0, Row * 0.5f + 4f), "PENSANDO", new Color(Grey, a), 9);
        int lit = (int)(_since * 6f) % 8;
        float dx = x0 + Width("PENSANDO", 9, true) + 10f;
        for (int i = 0; i < 8; i++)
        {
            float d = Mathf.PosMod(lit - i, 8);
            _c.DrawCircle(new Vector2(dx + i * 8f, Row * 0.5f), 1.8f, new Color(Colors.White, a * Mathf.Clamp(1f - d / 4f, 0.15f, 1f)), true, -1f, true);
        }
    }

    void PaintDock(Rect2 r, Vector2 c, float a)
    {
        var s = new Rect2(c - new Vector2(13f, 9f), new Vector2(26f, 18f));
        float t = 0.5f + 0.5f * Mathf.Sin(_time * 6f);
        for (float x = s.Position.X; x < s.End.X; x += 4f)
        {
            _c.DrawLine(new Vector2(x, s.Position.Y), new Vector2(x + 2f, s.Position.Y), new Color(Red, a), 1.5f);
            _c.DrawLine(new Vector2(x, s.End.Y), new Vector2(x + 2f, s.End.Y), new Color(Red, a), 1.5f);
        }
        for (float y = s.Position.Y; y < s.End.Y; y += 4f)
        {
            _c.DrawLine(new Vector2(s.Position.X, y), new Vector2(s.Position.X, y + 2f), new Color(Red, a), 1.5f);
            _c.DrawLine(new Vector2(s.End.X, y), new Vector2(s.End.X, y + 2f), new Color(Red, a), 1.5f);
        }
        _c.DrawCircle(c, 2f + t, new Color(Red, a), true, -1f, true);
        Label(new Vector2(_slot.End.X, Row * 0.5f + 4f), "SUELTA PARA GUARDARLO", new Color(Colors.White, a), 9);
    }

    void PaintText(Rect2 r, Vector2 c, float a)
    {
        if (_in.Docked) MiniFrog(c, a);
        else if (_kind == NotchKind.Hermes)
        {
            _c.DrawArc(c, 9f, 0f, Mathf.Tau, 32, new Color(Red, a), 2f, true);
            float t = Mathf.PosMod(_since, 1.6f) / 1.6f;
            _c.DrawArc(c, 9f, -Mathf.Pi * 0.5f, -Mathf.Pi * 0.5f + Mathf.Tau * t, 32, new Color(Colors.White, a), 2f, true);
            Text(c + new Vector2(-Width("H", 11) * 0.5f, 4f), "H", new Color(Colors.White, a), 11);
        }
        else if (_kind == NotchKind.Speaking)
        {
            float lvl = Mathf.Clamp(_in.Level, 0f, 1f);
            for (int col = 0; col < 5; col++)
            {
                float shape = 0.45f + 0.55f * Mathf.Abs(Mathf.Sin(col * 1.7f + _time * 9f));
                float h = 2f + (0.25f + lvl * 0.75f) * shape * 12f;
                var x = c.X + (col - 2) * 4.5f;
                _c.DrawLine(new Vector2(x, c.Y - h * 0.5f), new Vector2(x, c.Y + h * 0.5f), new Color(col == 2 ? Red : Colors.White, a), 2f, true);
            }
        }
        else
            for (int i = 0; i < 9; i++)
            {
                bool on = i != 6 || Mathf.PosMod(_time, 1.2f) < 0.6f;
                _c.DrawCircle(c + new Vector2((i % 3 - 1) * 5f, (i / 3 - 1) * 5f), 1.6f, new Color(i == 4 ? Red : Colors.White, on ? a : a * 0.2f), true, -1f, true);
            }
        if (_text.Length == 0) return;
        float x0 = _slot.End.X, w = r.End.X - 16f - x0;
        Wrap(w);
        IList<string> show = _lines;
        if (_lines.Count > 2)
        {
            if (_kind == NotchKind.Speaking) show = _lines.GetRange(_lines.Count - 2, 2);
            else
            {
                var second = _lines[1];
                while (second.Length > 1 && Width(second + "…", 12) > w) second = second[..^1];
                show = new List<string> { _lines[0], second.TrimEnd() + "…" };
            }
        }
        float y0 = show.Count > 1 ? 19f : Row * 0.5f + 4.5f;
        for (int i = 0; i < show.Count; i++) Text(new Vector2(x0, y0 + i * 17f), show[i], new Color(Colors.White, a), 12);
    }

    void MiniFrog(Vector2 c, float a, float k = 1f)
    {
        if (k != 1f)
        {
            _c.DrawSetTransform(c * (1f - k), 0f, Vector2.One * k);
            MiniFrog(c, a);
            _c.DrawSetTransform(Vector2.Zero);
            return;
        }
        var body = new Color(_in.Body, a);
        var ink = new Color(_in.Outline, a);
        var b = new Rect2(c + new Vector2(-12f, -5f), new Vector2(24f, 14f));
        var hl = c + new Vector2(-6f, -6f);
        var hr = c + new Vector2(6f, -6f);
        var sb = _mini;
        sb.BgColor = ink;
        sb.SetCornerRadiusAll(7);
        _c.DrawStyleBox(sb, b.Grow(1.3f));
        _c.DrawCircle(hl, 6.3f, ink, true, -1f, true);
        _c.DrawCircle(hr, 6.3f, ink, true, -1f, true);
        sb.BgColor = body;
        _c.DrawStyleBox(sb, b);
        _c.DrawCircle(hl, 5f, body, true, -1f, true);
        _c.DrawCircle(hr, 5f, body, true, -1f, true);
        sb.BgColor = new Color(Color.FromHsv(_in.Body.H, _in.Body.S * 0.42f, Mathf.Min(1f, _in.Body.V * 1.1f + 0.06f)), a);
        sb.SetCornerRadiusAll(4);
        _c.DrawStyleBox(sb, new Rect2(c + new Vector2(-7f, 1.5f), new Vector2(14f, 6.5f)));
        sb.SetCornerRadiusAll(7);
        var eye = new Color(0.04f, 0.04f, 0.04f, a);
        foreach (var e in new[] { hl, hr })
        {
            if (_in.Happy)
            {
                _c.DrawArc(e + new Vector2(0f, 1.5f), 2.4f, Mathf.Pi * 1.1f, Mathf.Pi * 1.9f, 8, eye, 1.4f, true);
                continue;
            }
            if (_in.Asleep)
            {
                _c.DrawLine(e + new Vector2(-2.2f, 0.5f), e + new Vector2(2.2f, 0.5f), eye, 1.4f, true);
                continue;
            }
            float blink = Mathf.PosMod(_time, 4.3f) < 0.12f ? 0.15f : 1f;
            float h = 6f * blink * (1f - 0.4f * Mathf.Clamp(_in.Level, 0f, 1f));
            float w = 3.6f;
            float half = Mathf.Max(0f, h * 0.5f - w * 0.5f);
            _c.DrawRect(new Rect2(e.X - w * 0.5f, e.Y - half, w, half * 2f), eye);
            _c.DrawCircle(e - new Vector2(0f, half), w * 0.5f, eye, true, -1f, true);
            _c.DrawCircle(e + new Vector2(0f, half), w * 0.5f, eye, true, -1f, true);
            if (blink > 0.5f) _c.DrawCircle(e + new Vector2(-0.6f, -half), 0.7f, new Color(1f, 1f, 1f, a), true, -1f, true);
        }
        MiniWear(c, a, hl, hr);
    }

    void MiniPoly(Vector2[] p, Color fill, Color edge)
    {
        _c.DrawColoredPolygon(p, fill);
        var closed = new Vector2[p.Length + 1];
        p.CopyTo(closed, 0);
        closed[^1] = p[0];
        _c.DrawPolyline(closed, edge, 1f, true);
    }

    static Vector2[] MiniOval(Vector2 c, float rx, float ry)
    {
        var p = new Vector2[16];
        for (int i = 0; i < 16; i++) p[i] = c + new Vector2(Mathf.Cos(Mathf.Tau * i / 16f) * rx, Mathf.Sin(Mathf.Tau * i / 16f) * ry);
        return p;
    }

    void MiniWear(Vector2 c, float a, Vector2 hl, Vector2 hr)
    {
        if (string.IsNullOrEmpty(_in.Wear) || _in.Wear == "none") return;
        var acc = new Color(_in.WearColor, a);
        var edge = new Color(_in.Outline, a);
        var white = new Color(1f, 1f, 1f, a);
        switch (_in.Wear)
        {
            case "gorro":
                MiniPoly(new[] { c + new Vector2(-4.5f, -10f), c + new Vector2(1f, -20f), c + new Vector2(5f, -10f) }, acc, edge);
                _c.DrawCircle(c + new Vector2(1f, -20f), 1.7f, white, true, -1f, true);
                _c.DrawCircle(c + new Vector2(0.4f, -14f), 0.8f, white, true, -1f, true);
                break;
            case "corona":
                MiniPoly(new[] { c + new Vector2(-5f, -9.5f), c + new Vector2(-5.5f, -15f), c + new Vector2(-2.5f, -12.5f), c + new Vector2(0f, -16.5f), c + new Vector2(2.5f, -12.5f), c + new Vector2(5.5f, -15f), c + new Vector2(5f, -9.5f) }, acc, new Color(_in.WearColor.Darkened(0.45f), a));
                break;
            case "mono":
                {
                    var k = c + new Vector2(9f, -12f);
                    var dark = new Color(_in.WearColor.Darkened(0.4f), a);
                    MiniPoly(new[] { k, k + new Vector2(-4.2f, -2.5f), k + new Vector2(-4.2f, 2.5f) }, acc, dark);
                    MiniPoly(new[] { k, k + new Vector2(4.2f, -2.5f), k + new Vector2(4.2f, 2.5f) }, acc, dark);
                    _c.DrawCircle(k, 1.3f, acc, true, -1f, true);
                    break;
                }
            case "lentes":
                foreach (var e in new[] { hl, hr })
                {
                    _c.DrawCircle(e, 4.4f, new Color(1f, 1f, 1f, 0.15f * a), true, -1f, true);
                    _c.DrawArc(e, 4.4f, 0f, Mathf.Tau, 20, acc, 1.3f, true);
                }
                _c.DrawLine(hl + new Vector2(4.4f, -0.5f), hr - new Vector2(4.4f, 0.5f), acc, 1.3f, true);
                break;
            case "audifonos":
                _c.DrawArc(c + new Vector2(0f, -3f), 12f, Mathf.Pi * 1.08f, Mathf.Pi * 1.92f, 20, new Color(0.17f, 0.17f, 0.17f, a), 1.8f, true);
                MiniPoly(MiniOval(c + new Vector2(-12.5f, -3f), 2.3f, 3.6f), acc, edge);
                MiniPoly(MiniOval(c + new Vector2(12.5f, -3f), 2.3f, 3.6f), acc, edge);
                break;
            case "leaf":
                _c.DrawLine(c + new Vector2(0f, -11f), c + new Vector2(0.5f, -14.5f), new Color(_in.WearColor.Darkened(0.35f), a), 1.2f, true);
                MiniPoly(MiniOval(c + new Vector2(3.2f, -15.5f), 3.2f, 1.5f), acc, new Color(_in.WearColor.Darkened(0.3f), a));
                break;
            case "drop":
                MiniPoly(new[] { c + new Vector2(0f, -20f), c + new Vector2(2.3f, -15f), c + new Vector2(0f, -12.6f), c + new Vector2(-2.3f, -15f) }, acc, new Color(_in.WearColor.Darkened(0.3f), a));
                break;
            case "moon":
                _c.DrawArc(c + new Vector2(14f, -14f), 2.4f, Mathf.Pi * 0.55f, Mathf.Pi * 1.85f, 14, acc, 1.8f, true);
                break;
            case "sparkle":
                foreach (var (s, r) in new[] { (c + new Vector2(14f, -13f), 3f), (c + new Vector2(-14f, -10f), 2f) })
                    MiniPoly(new[] { s + new Vector2(0f, -r), s + new Vector2(r * 0.3f, -r * 0.3f), s + new Vector2(r, 0f), s + new Vector2(r * 0.3f, r * 0.3f), s + new Vector2(0f, r), s + new Vector2(-r * 0.3f, r * 0.3f), s + new Vector2(-r, 0f), s + new Vector2(-r * 0.3f, -r * 0.3f) }, acc, new Color(_in.WearColor.Darkened(0.3f), a));
                break;
        }
    }
}

public partial class Frog
{
    Notch _notch;
    bool _notchDemo, _docked;
    float _hermesT;
    string _hermesText = "";

    void SetupNotch()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
            if (a == "--notch-demo") _notchDemo = true;
        _notch = new Notch(this);
        _docked = Config.GetBool("docked", false) && Config.GetString("notch", "principal") is not ("apagado" or "off" or "no");
    }

    bool NotchTalks => _notch is { Visible: true } && _confirmId == null;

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

    bool TryDock(Vector2 c)
    {
        if (_notch == null || !_notch.DockZone(c)) return false;
        _docked = true;
        Config.Set("docked", JsonValue.Create(true));
        if (_menuOpen) CloseMenu();
        EndTongue();
        EndDance();
        _state = State.Idle;
        _vel = Vector2.Zero;
        _happy = 1.2f;
        Croak("feliz");
        UpdateVisibility(false);
        return true;
    }

    void Undock(Vector2 c, bool hold)
    {
        _docked = false;
        Config.Set("docked", JsonValue.Create(false));
        _pos = c + new Vector2(0f, R * (hold ? 0.4f : 1.6f));
        _vel = Vector2.Zero;
        _platform = null;
        if (hold)
        {
            BeginHold(c);
            _pressPos = c;
            _pressTime = _time - 1f;
            _prevLmb = true;
        }
        else _state = State.Air;
        Croak("sorpresa");
        UpdateVisibility(false);
    }

    void UpdateNotch(float dt)
    {
        if (_notch == null) return;
        _hermesT = Mathf.Max(0f, _hermesT - dt);
        bool dragging = _state == State.Held && _pressedOnFrog && !_hidden;
        var input = new NotchInput
        {
            Connected = _wsOpen,
            Energy = _pet?.Energy ?? 0.5f,
            Mood = _pet?.Mood ?? 0.5f,
            Hunger = _pet?.Hunger ?? 0.5f,
            Asleep = _state == State.Sleep,
            Level = _mouthLevel,
            Docked = _docked,
            Happy = _happy > 0f,
            Dragging = dragging,
            Body = Skin,
            Outline = Ink,
            Wear = _acc.Id,
            WearColor = _acc.Accent,
        };
        bool say = _bubble.Length > 0 && _bubbleT < _bubbleLife;
        if (dragging && _notch.DockZone(_cursor)) input.Kind = NotchKind.Dock;
        else if (_listening) input.Kind = NotchKind.Listening;
        else if (_speaking) { input.Kind = NotchKind.Speaking; input.Text = _bubble; }
        else if (_thinking) input.Kind = NotchKind.Thinking;
        else if (say) { input.Kind = NotchKind.Say; input.Text = _bubble; }
        else if (_hermesT > 0f) { input.Kind = NotchKind.Hermes; input.Text = _hermesText; }
        if (_notchDemo) DemoNotch(ref input);
        _notch.Update(dt, input, _desk, _userHidden, _lowered);
        if (_docked && (!_notch.Enabled || _confirmId != null))
        {
            var a = _desk.AreaAt(_cursor).Work;
            Undock(new Vector2(a.Position.X + a.Size.X * 0.5f, a.Position.Y + R * 2f), false);
        }
        switch (_notch.TakeEvent())
        {
            case NotchEvent.Undock: if (_docked) { Win32.GetCursorPos(out var p); Undock(new Vector2(p.X, p.Y), true); } break;
            case NotchEvent.Pet:
                _boredom = 0f;
                _ignored1 = _ignored2 = false;
                _happy = 1.6f;
                Croak("feliz");
                SendEvent("petted");
                break;
            case NotchEvent.Prefs: RunTray("prefs"); break;
            case NotchEvent.Sound: RunMenu("sounds"); break;
            case NotchEvent.Timer:
                _happy = 1.6f;
                _croakCd = 0f;
                Croak("feliz");
                Say($"¡Ya pasaron tus {_notch.DoneMinutes} minutos!");
                break;
        }
    }

    int _demoStep = -1;

    void DemoNotch(ref NotchInput input)
    {
        int count = Enum.GetValues<NotchKind>().Length - 1;
        int step = (int)(_time / 2f) % (count + 1);
        input.Kind = step < count ? (NotchKind)step : NotchKind.Idle;
        _notch.Peek = step == count;
        input.Connected = true;
        input.Text = input.Kind switch
        {
            NotchKind.Speaking => "Ya te puse la música, no me lo agradezcas tanto.",
            NotchKind.Say => "Llevas tres horas en eso, ¿seguro que es trabajo? Porque yo te veo en YouTube desde hace rato.",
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
