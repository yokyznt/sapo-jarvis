using System;
using System.Collections.Generic;
using System.IO;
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
    const int W = 640, H = 320, Row = 40, SlotW = 42, MiniH = 32, TileH = 42;
    static readonly Vector2 BarSize = new(72, 6);
    const float BarY = 5f, Gap = 13f, Pad = 6f;
    Color Red = new("d71921");
    static readonly Color Amber = new("ffb84d");
    static readonly Color Warn = new("ff5d5d");
    static readonly Color Bolt = new("ffd24a"), Love = new("ff7d9c"), Tummy = new("8fe07a"), Spark = new("c4a5ff"), Tile = new(1f, 1f, 1f, 0.065f);
    static readonly Dictionary<string, Color> Accents = new()
    {
        ["rojo"] = new("d71921"), ["blanco"] = new("ededed"), ["verde"] = new("3ddc84"), ["azul"] = new("38a3ff"), ["ambar"] = new("ffb020"), ["morado"] = new("a970ff"),
    };
    static readonly HashSet<string> Known = new() { "sapo", "fecha", "reloj", "temporizador", "sonido", "cpu", "gpu", "ram", "bateria", "disco", "ia", "animo", "energia", "hambre" };
    static readonly string[] DefIzq = { "sapo", "fecha", "reloj" }, DefDer = { "ia", "cpu", "gpu", "ram", "bateria" }, DefAbajo = { "animo", "energia", "hambre", "temporizador", "sonido" };
    bool _always = true, _hoverOpen = true, _secs, _h24, _pegar = true, _autoHide, _border;
    string _rest = "mini", _fill = "negro", _miniKind = "hora", _layoutKey = "", _posKey = "auto", _place = "";
    float _scale = 1f, _opacity = 1f, _round = 1f, _px = 0.5f, _py;
    bool _free;
    string[] _izq = DefIzq, _der = DefDer, _abajo = DefAbajo;
    bool _soundOn = true;
    DateTime _timerEnd;
    int _timerMin, _doneMin;

    public int DoneMinutes => _doneMin;
    readonly Rect2[] _chips = new Rect2[5];
    static readonly int[] TimerSteps = { 5, 15, 25 };

    public int TimerMinutes => _timerMin;
    bool TimerOn => _timerMin > 0;
    float _springK = 1f, _bounce = 0.68f, _optT;
    bool _clickOpen;

    string RestMode => _autoHide ? "barra" : _rest;
    bool MiniNow => _kind == NotchKind.Idle && !_hover && !Peek && (RestMode == "mini" || TimerOn);
    Vector2I WinSize => new(Mathf.CeilToInt(W * _scale), Mathf.CeilToInt(H * _scale));

    readonly struct Item
    {
        public readonly string Id;
        public readonly Rect2 R;
        public readonly bool Top;
        public Item(string id, Rect2 r, bool top) { Id = id; R = r; Top = top; }
    }

    readonly struct IaRow
    {
        public readonly string Name;
        public readonly float Five, Seven;
        public readonly DateTimeOffset? Reset;
        public IaRow(string name, float five, float seven, DateTimeOffset? reset) { Name = name; Five = five; Seven = seven; Reset = reset; }
    }

    readonly List<Item> _items = new();
    readonly List<string> _lowIds = new();
    readonly List<IaRow> _ia = new();
    float _iaMax = -1f, _iaT, _diskT;
    int _disk = -1;
    DateTime _iaStamp;

    void ReadOptions()
    {
        _always = Config.GetBool("notch_siempre", true);
        _rest = Config.GetString("notch_reposo", "mini");
        Red = Accents.TryGetValue(Config.GetString("notch_color", "rojo"), out var ac) ? ac : Accents["rojo"];
        _hoverOpen = Config.GetBool("notch_hover", true);
        _h24 = Config.GetString("notch_reloj", "12") == "24";
        _secs = Config.GetBool("notch_segundos", false);
        _fill = Config.GetString("notch_fondo", "negro");
        _miniKind = Config.GetString("notch_mini", "hora");
        _soundOn = Config.GetBool("sounds", true);
        _pegar = Config.GetBool("notch_pegar", true);
        _autoHide = Config.GetBool("notch_auto_ocultar", false);
        _border = Config.GetBool("notch_borde", false);
        _opacity = Mathf.Clamp(Config.GetFloat("notch_opacidad", 1f), 0.3f, 1f);
        _scale = Mathf.Clamp(Config.GetFloat("notch_escala", 1f), 0.8f, 1.5f);
        _round = Config.GetString("notch_redondez", "normal") switch { "cuadrado" => 0.35f, "redondo" => 1.7f, _ => 1f };
        _c.Modulate = new Color(1f, 1f, 1f, _opacity);
        (_springK, _bounce) = Config.GetString("notch_anim", "rebote") switch
        {
            "suave" => (0.8f, 1f),
            "rapida" => (1.6f, 0.82f),
            _ => (1f, 0.68f),
        };
        var layout = Config.GetNode("notch_layout");
        var lk = layout?.ToJsonString() ?? "";
        if (lk != _layoutKey)
        {
            _layoutKey = lk;
            _izq = Zone(layout, "izq", DefIzq);
            _der = Zone(layout, "der", DefDer);
            _abajo = Zone(layout, "abajo", DefAbajo);
        }
        var pos = Config.GetNode("notch_pos");
        _posKey = pos?.ToJsonString() ?? "auto";
        _free = false;
        if (pos is JsonObject po && TryNum(po["x"], out var px) && TryNum(po["y"], out var py))
        {
            _free = true;
            _px = Mathf.Clamp(px, 0f, 1f);
            _py = Mathf.Clamp(py, 0f, 1f);
        }
        else if (_posKey.Contains("izquierda") || _posKey.Contains("derecha"))
        {
            _free = true;
            _px = _posKey.Contains("izquierda") ? 0f : 1f;
            _py = 0f;
        }
    }

    static bool TryNum(JsonNode n, out float v)
    {
        v = 0f;
        try
        {
            if (n is not JsonValue jv) return false;
            v = jv.GetValue<float>();
            return true;
        }
        catch (Exception) { return false; }
    }

    static string[] Zone(JsonNode n, string key, string[] def)
    {
        if (n is not JsonObject o || o[key] is not JsonArray a) return def;
        var list = new List<string>();
        foreach (var x in a)
            if (x is JsonValue v && v.TryGetValue<string>(out var s) && Known.Contains(s) && !list.Contains(s)) list.Add(s);
        return list.ToArray();
    }

    void ReadIa(float dt)
    {
        _iaT -= dt;
        if (_iaT > 0f) return;
        _iaT = 5f;
        var path = Path.Combine(Config.Dir, "ia.json");
        try
        {
            var stamp = File.Exists(path) ? File.GetLastWriteTimeUtc(path) : DateTime.MinValue;
            if (stamp == _iaStamp) return;
            _iaStamp = stamp;
            _ia.Clear();
            _iaMax = -1f;
            if (stamp == DateTime.MinValue || JsonNode.Parse(File.ReadAllText(path))?["accounts"] is not JsonArray arr) return;
            foreach (var n in arr)
            {
                if (n is not JsonObject o) continue;
                float five = TryNum(o["five_hour"], out var f) ? f : -1f;
                float seven = TryNum(o["seven_day"], out var s) ? s : -1f;
                DateTimeOffset? reset = o["resets_at"] is JsonValue rv && rv.TryGetValue<string>(out var rs) && DateTimeOffset.TryParse(rs, out var dto) ? dto : null;
                var name = o["name"] is JsonValue nv && nv.TryGetValue<string>(out var ns) ? ns : "IA";
                _ia.Add(new IaRow(name, five, seven, reset));
                _iaMax = Mathf.Max(_iaMax, five);
            }
        }
        catch (Exception) { }
    }

    void ReadDisk(float dt)
    {
        _diskT -= dt;
        if (_diskT > 0f) return;
        _diskT = 30f;
        if (Array.IndexOf(_izq, "disco") < 0 && Array.IndexOf(_der, "disco") < 0 && Array.IndexOf(_abajo, "disco") < 0) return;
        try
        {
            var d = new DriveInfo(Path.GetPathRoot(System.Environment.SystemDirectory));
            _disk = (int)Math.Round(100.0 * (d.TotalSize - d.AvailableFreeSpace) / d.TotalSize);
        }
        catch (Exception) { _disk = -1; }
    }

    static Color IaColor(float v) => v >= 90f ? Warn : v >= 70f ? Amber : Spark;

    string Clock(DateTime n)
    {
        var s = _secs ? ":" + n.Second.ToString("00") : "";
        if (_h24) return n.Hour.ToString("00") + ":" + n.Minute.ToString("00") + s;
        int h = n.Hour % 12 == 0 ? 12 : n.Hour % 12;
        return h + ":" + n.Minute.ToString("00") + s + (n.Hour < 12 ? " am" : " pm");
    }

    static string DateText(DateTime n) => Days[(int)n.DayOfWeek] + " " + n.Day + " " + Months[n.Month - 1];

    string MiniText() => TimerOn ? Remaining() : Clock(DateTime.Now);

    string MiniExtra()
    {
        if (TimerOn) return "";
        if (_miniKind == "bateria" && SysStats.Battery >= 0) return SysStats.Battery + "%";
        if (_miniKind == "ia" && _iaMax >= 0f) return Mathf.RoundToInt(_iaMax) + "%";
        return "";
    }

    float MiniExtraW => MiniExtra() is { Length: > 0 } x ? 26f + Width(x, 12) : 0f;

    string Remaining()
    {
        var left = _timerEnd - DateTime.Now;
        if (left < TimeSpan.Zero) left = TimeSpan.Zero;
        return (int)left.TotalMinutes + ":" + left.Seconds.ToString("00");
    }

    static string Ago(TimeSpan t)
    {
        if (t < TimeSpan.Zero) t = TimeSpan.Zero;
        return t.TotalDays >= 1 ? (int)t.TotalDays + " d" : t.TotalHours >= 1 ? (int)t.TotalHours + " h " + t.Minutes + " m" : t.Minutes + " min";
    }

    float MiniLead => TimerOn ? 19f : _miniKind == "sapo" || _in.Docked ? 33f : 21f;

    void PaintMini(Rect2 r, float a)
    {
        var text = MiniText();
        var extra = MiniExtra();
        float lead = MiniLead, tw = Width(text, 13);
        float cy = r.Position.Y + r.Size.Y * 0.5f;
        float x = r.Position.X + (r.Size.X - lead - tw - MiniExtraW) * 0.5f;
        if (TimerOn) TimerRing(new Vector2(x + 6f, cy), 6f, a);
        else if (_miniKind == "sapo" || _in.Docked) FrogIn(new Rect2(x - 4f, r.Position.Y + 1f, 34f, r.Size.Y - 3f), a);
        else LilyPad(new Vector2(x + 7f, cy), 7f, a);
        Mid(x + lead, cy, text, new Color(Colors.White, a), 13);
        if (extra.Length == 0) return;
        float ex = x + lead + tw + 10f;
        Icon(_miniKind, new Vector2(ex + 6f, cy), 6f, a);
        Mid(ex + 16f, cy, extra, new Color(Colors.White, a), 12);
    }

    void TimerRing(Vector2 c, float rad, float a)
    {
        float total = Mathf.Max(1f, _timerMin * 60f);
        float left = TimerOn ? Mathf.Clamp((float)(_timerEnd - DateTime.Now).TotalSeconds / total, 0f, 1f) : 0f;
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
    static readonly string[] Days = { "dom", "lun", "mar", "mié", "jue", "vie", "sáb" };
    static readonly string[] Months = { "ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic" };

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
    bool _shown, _prevLmb, _hover, _detail, _pressFrog, _pressNotch, _moving, _gliding, _enabled;
    int _low = -1;
    Vector2 _pressAt, _grab, _glide;
    Vector2I _origin;
    Vector2I _winSize = new(W, H);
    Rect2I _mon;
    List<MonitorArea> _areas = new();
    Rect2 _regionRect = new(-1, -1, 0, 0);
    Rect2 _slot, _gear, _chev;
    NotchEvent _event;

    public bool Visible => _shown;
    public bool Peek;
    public bool Enabled => _enabled;
    public int Fps
    {
        get
        {
            if (!_shown) return 0;
            if (Moving || _moving || _gliding || _alpha < 1f || _in.Dragging) return _hz;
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
        Win32.NoFrame(_hwnd);
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, -16000, -16000, W, H, Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED);
        Font face = ResourceLoader.Exists("res://fonts/Nunito.ttf") ? GD.Load<Font>("res://fonts/Nunito.ttf") : new SystemFont { FontNames = new[] { "Nunito", "Segoe UI" }, FontWeight = 700 };
        _font = Weight(face, 800);
        _label = Weight(face, 700);
        SetRegion(BarRect().Grow(2f));
    }

    static FontVariation Weight(Font face, int w) => new() { BaseFont = face, VariationOpentype = new Godot.Collections.Dictionary { [TextServerManager.GetPrimaryInterface().NameToTag("wght")] = w } };

    public void Shot(string path) => _w.GetTexture().GetImage().SavePng(path);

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

    Vector2 ToLocal(Vector2 screen) => (screen - (Vector2)_origin) / _scale;

    public bool DockZone(Vector2 screen)
    {
        if (!_shown) return false;
        var l = ToLocal(screen);
        return l.Y >= 0f && l.Y < 84f && Mathf.Abs(l.X - W * 0.5f) < 210f;
    }

    Vector2I PlaceOrigin(Rect2I mon)
    {
        var ws = WinSize;
        if (!_free) return new Vector2I(mon.Position.X + (mon.Size.X - ws.X) / 2, mon.Position.Y);
        float half = RestWidth() * _scale * 0.5f;
        float cx = Mathf.Clamp(mon.Position.X + _px * mon.Size.X, mon.Position.X + half + 6f, mon.End.X - half - 6f);
        float top = Mathf.Clamp(mon.Position.Y + _py * mon.Size.Y, mon.Position.Y, mon.End.Y - 80f * _scale);
        return new Vector2I(Mathf.RoundToInt(cx - ws.X * 0.5f), Mathf.RoundToInt(top));
    }

    void MoveWindow()
    {
        var ws = WinSize;
        if (ws != _winSize)
        {
            _winSize = ws;
            _w.Size = ws;
            _c.Scale = Vector2.One * _scale;
            _regionRect = new Rect2(-1, -1, 0, 0);
        }
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, _origin.X, _origin.Y, ws.X, ws.Y, Win32.SWP_NOACTIVATE);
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
        ReadIa(dt);
        ReadDisk(dt);
        _areas = desk.Areas;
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
            _pressNotch = _moving = _gliding = false;
            _prevLmb = Win32.KeyDown(0x01);
            return;
        }
        var place = mode + "|" + _posKey + "|" + _scale;
        if (!_moving && (mon != _mon || place != _place || !_shown))
        {
            bool glide = _shown && mon == _mon && WinSize == _winSize;
            _mon = mon;
            _place = place;
            var to = PlaceOrigin(mon);
            if (glide)
            {
                _glide = to;
                _gliding = true;
            }
            else
            {
                _origin = to;
                _gliding = false;
                MoveWindow();
            }
            if (!_shown) Win32.ShowWindow(_hwnd, Win32.SW_SHOWNOACTIVATE);
            _shown = true;
            _low = -1;
        }
        if (_gliding)
        {
            var o = ((Vector2)_origin).Lerp(_glide, 1f - Mathf.Exp(-dt * 16f));
            if (o.DistanceTo(_glide) < 1f) { o = _glide; _gliding = false; }
            _origin = new Vector2I(Mathf.RoundToInt(o.X), Mathf.RoundToInt(o.Y));
            MoveWindow();
        }
        int low = lowered && _open < 0.5f && !_moving ? 1 : 0;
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
        var local = ToLocal(cur);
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
        _openTarget = _kind != NotchKind.Idle || _hover || Peek || RestMode != "barra" || TimerOn ? 1f : 0f;
        if (_openTarget > 0f) SysStats.Want();
        _target = Layout();
        bool opening = _openTarget > _open;
        Spring(ref _open, ref _openV, _openTarget, (opening ? 3.4f : 4.2f) * _springK, opening ? _bounce : 1f, dt);
        _open = Mathf.Clamp(_open, 0f, 1.06f);
        Spring(ref _size.X, ref _sizeV.X, _target.X, 3.8f * _springK, Mathf.Max(_bounce, 0.7f), dt);
        Spring(ref _size.Y, ref _sizeV.Y, _target.Y, 3.2f * _springK, Mathf.Min(1f, Mathf.Max(_bounce, 0.7f) + 0.08f), dt);
        _size = _size.Clamp(BarSize, new Vector2(W - 4f, H - 4f));
        Spring(ref _pre, ref _preV, _preGoal, 5f, 0.55f, dt);
        Plan();
        PollClick(cur, local, lmb);
        FitRegion();
        int key = HashCode.Combine(_in.Docked, _in.Body, _in.Wear, _in.Dragging, _open > 0f ? (int)_time : -1, _kind, _iaStamp);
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
        if (_moving) zone = true;
        _clickOpen = zone && lmb && !_prevLmb;
        if (zone && lmb && !_hover && !_pressFrog && !_pressNotch && _hoverOpen) zone = false;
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

    List<string> TopLeft()
    {
        var l = new List<string>(_izq);
        bool top(string s) => Array.IndexOf(_izq, s) >= 0 || Array.IndexOf(_der, s) >= 0;
        if (_in.Docked && !top("sapo")) l.Insert(0, "sapo");
        if (TimerOn && !top("temporizador")) l.Insert(l.Count > 0 && l[0] == "sapo" ? 1 : 0, "temporizador");
        return l;
    }

    List<string> LowIds()
    {
        var l = new List<string>();
        if ((Array.IndexOf(_izq, "ia") >= 0 || Array.IndexOf(_der, "ia") >= 0) && Array.IndexOf(_abajo, "ia") < 0) l.Add("ia");
        foreach (var id in _abajo)
        {
            l.Add(id);
        }
        return l;
    }

    bool StatOf(string id, out string name, out string val, out Color col)
    {
        col = Colors.White;
        name = val = "";
        var now = DateTime.Now;
        switch (id)
        {
            case "cpu": name = "CPU"; val = Pct(SysStats.Cpu); if (SysStats.Cpu > 90) col = Warn; return true;
            case "gpu": name = "GPU"; val = Pct(SysStats.Gpu); if (SysStats.Gpu > 90) col = Warn; return true;
            case "ram": name = "RAM"; val = Pct(SysStats.Ram); if (SysStats.Ram > 85) col = Warn; return true;
            case "bateria":
                if (SysStats.Battery < 0) return false;
                name = "Batería"; val = SysStats.Battery + "%";
                if (SysStats.Battery < 20 && !SysStats.Charging) col = Warn;
                return true;
            case "disco": if (_disk < 0) return false; name = "Disco"; val = _disk + "%"; if (_disk > 90) col = Warn; return true;
            case "ia": if (_iaMax < 0f) return false; name = "IA"; val = Mathf.RoundToInt(_iaMax) + "%"; if (_iaMax >= 70f) col = IaColor(_iaMax); return true;
            case "animo": name = "Ánimo"; val = Pct(Mathf.RoundToInt(_in.Mood * 100f)); if (_in.Mood < 0.25f) col = Warn; return true;
            case "energia": name = "Energía"; val = Pct(Mathf.RoundToInt(_in.Energy * 100f)); if (_in.Energy < 0.25f) col = Warn; return true;
            case "hambre": name = "Pancita"; val = Pct(Mathf.RoundToInt((1f - _in.Hunger) * 100f)); if (_in.Hunger > 0.7f) col = Warn; return true;
            case "sapo": name = "Sapo"; val = _in.Docked ? "Aquí" : "Afuera"; return true;
            case "fecha": name = "Hoy"; val = DateText(now); return true;
            case "reloj": name = "Hora"; val = Clock(now); return true;
        }
        return false;
    }

    static string Pct(int v) => v < 0 ? "--" : v + "%";

    float TopWidth(string id)
    {
        switch (id)
        {
            case "sapo": return SlotW;
            case "fecha": return Width(DateText(DateTime.Now), 12);
            case "reloj": return Width(Clock(DateTime.Now), 13);
            case "temporizador": return TimerOn ? 19f + Width(Remaining(), 13) : 13f;
            case "sonido": return 15f;
        }
        return StatOf(id, out _, out var v, out _) ? 18f + Width(v, 12) : 0f;
    }

    float Tail => LowIds().Count > 0 ? 62f : 36f;

    float RestWidth()
    {
        float w = 12f + Tail + Gap * 2f;
        foreach (var id in TopLeft()) { float t = TopWidth(id); if (t > 0f) w += t + Gap; }
        foreach (var id in _der) { float t = TopWidth(id); if (t > 0f) w += t + Gap; }
        return Mathf.Clamp(Mathf.Ceil(w), 240f, W - 4f);
    }

    float PlanLow(Rect2 r, bool store)
    {
        float x0 = r.Position.X + 12f, w = r.Size.X - 24f, y = Row + 3f;
        bool timer = _lowIds.Contains("temporizador"), sound = _lowIds.Contains("sonido");
        float cx = x0;
        int left = 0;
        float tw = 0f;
        void Put(string id, int cols)
        {
            if (left == 0)
            {
                left = cols;
                tw = (w - Pad * (cols - 1)) / cols;
                cx = x0;
            }
            if (store) _items.Add(new Item(id, new Rect2(cx, y, tw, TileH), false));
            cx += tw + Pad;
            if (--left == 0) y += TileH + Pad;
        }
        if (_lowIds.Contains("ia"))
        {
            int n = Mathf.Max(1, _ia.Count);
            for (int i = 0; i < n; i++) Put("ia#" + i, i == n - 1 && n % 2 == 1 ? 1 : 2);
        }
        var small = new List<string>();
        foreach (var id in _lowIds)
            if (id is not ("ia" or "temporizador" or "sonido") && StatOf(id, out _, out _, out _)) small.Add(id);
        for (int i = 0; i < small.Count; i++) Put(small[i], small.Count == 4 ? 4 : Mathf.Min(3, small.Count - (i - i % 3)));
        if (timer || sound)
        {
            y += 2f;
            if (store)
            {
                float bx = x0;
                for (int i = 0; i < 4; i++)
                {
                    float bw = i < 3 ? 56f : 74f;
                    _chips[i] = timer ? new Rect2(bx, y, bw, 26f) : new Rect2();
                    bx += bw + Pad;
                }
                _chips[4] = sound ? new Rect2(x0 + w - 92f, y, 92f, 26f) : new Rect2();
            }
            y += 26f + Pad;
        }
        return y + 6f;
    }

    void Plan()
    {
        _items.Clear();
        for (int i = 0; i < _chips.Length; i++) _chips[i] = new Rect2();
        _lowIds.Clear();
        _lowIds.AddRange(LowIds());
        var r = Open(_size);
        bool hasLow = _lowIds.Count > 0;
        _slot = new Rect2(r.Position.X + 4f, 0f, 40f, Row);
        _chev = hasLow ? new Rect2(r.End.X - 30f, 0f, 26f, Row) : new Rect2();
        _gear = new Rect2(r.End.X - (hasLow ? 56f : 30f), 0f, 26f, Row);
        if (_kind is not (NotchKind.Idle or NotchKind.Detail) || MiniNow) return;
        float left = r.Position.X + 12f, right = _gear.Position.X - 6f;
        foreach (var id in TopLeft())
        {
            float w = TopWidth(id);
            if (w <= 0f) continue;
            if (left + w > right - Gap) break;
            var rr = new Rect2(left, 0f, w, Row);
            _items.Add(new Item(id, rr, true));
            if (id == "sapo") _slot = rr.Grow(4f);
            left += w + Gap;
        }
        var der = new List<(string, float)>();
        float total = 0f;
        foreach (var id in _der)
        {
            float w = TopWidth(id);
            if (w <= 0f) continue;
            der.Add((id, w));
            total += w + Gap;
        }
        while (der.Count > 0 && right - total < left)
        {
            total -= der[0].Item2 + Gap;
            der.RemoveAt(0);
        }
        float x = right - total + Gap;
        foreach (var (id, w) in der)
        {
            var rr = new Rect2(x, 0f, w, Row);
            _items.Add(new Item(id, rr, true));
            if (id == "sapo") _slot = rr.Grow(4f);
            x += w + Gap;
        }
        if (_kind == NotchKind.Detail) PlanLow(r, true);
    }

    Vector2 Layout()
    {
        switch (_kind)
        {
            case NotchKind.Idle: return MiniNow ? new Vector2(Mathf.Ceil(Width(MiniText(), 13) + MiniExtraW) + MiniLead + 24f, MiniH) : new Vector2(RestWidth(), Row);
            case NotchKind.Detail:
                {
                    float w = Mathf.Max(RestWidth(), 440f);
                    return new Vector2(w, Mathf.Min(H - 4f, PlanLow(new Rect2((W - w) * 0.5f, 0f, w, Row), false)));
                }
            case NotchKind.Listening: return new Vector2(226, Row);
            case NotchKind.Thinking: return new Vector2(200, Row);
            case NotchKind.Dock: return new Vector2(210, Row);
        }
        if (_text.Length == 0) return new Vector2(200, Row);
        float tw = _font.GetStringSize(_text, HorizontalAlignment.Left, -1, 13).X;
        float tw2 = Mathf.Clamp(tw + SlotW + 34f, 200f, 440f);
        Wrap(tw2 - 62f);
        return new Vector2(tw2, _lines.Count > 1 ? 52 : Row);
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
            if (line.Length > 0 && _font.GetStringSize(t, HorizontalAlignment.Left, -1, 13).X > width)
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

    string HitItem(Vector2 local)
    {
        foreach (var it in _items)
            if (it.R.Grow(3f).HasPoint(local)) return it.Id;
        return null;
    }

    void PollClick(Vector2 cur, Vector2 local, bool lmb)
    {
        bool live = _open > 0.9f && _alpha > 0.5f;
        if (lmb && !_prevLmb)
        {
            bool info = live && _kind is (NotchKind.Idle or NotchKind.Detail) && !MiniNow;
            bool done = true;
            if (live && _in.Docked && _slot.HasPoint(local)) { _pressFrog = true; _pressAt = cur; }
            else if (info && _gear.HasPoint(local)) _event = NotchEvent.Prefs;
            else if (info && _chev.Size.X > 0f && _chev.HasPoint(local)) _detail = !_detail;
            else if (info && ItemClick(HitItem(local))) { }
            else if (live && _kind == NotchKind.Detail && ChipClick(local)) { }
            else done = false;
            if (!done && Shape(Mathf.Clamp(_open, 0f, 1f)).Grow(3f).HasPoint(local))
            {
                _pressNotch = true;
                _pressAt = cur;
                _grab = cur - (Vector2)_origin;
            }
        }
        if (_pressFrog)
        {
            if (!lmb) { _pressFrog = false; _event = NotchEvent.Pet; }
            else if (cur.DistanceTo(_pressAt) > 8f) { _pressFrog = false; _event = NotchEvent.Undock; }
        }
        if (_pressNotch)
        {
            if (!lmb)
            {
                _pressNotch = false;
                if (_moving) Drop(cur);
                _moving = false;
            }
            else if (_moving || cur.DistanceTo(_pressAt) > 6f)
            {
                _moving = true;
                _gliding = false;
                var o = cur - _grab;
                _origin = new Vector2I(Mathf.RoundToInt(o.X), Mathf.RoundToInt(o.Y));
                MoveWindow();
            }
        }
        _prevLmb = lmb;
    }

    bool ItemClick(string id)
    {
        switch (id)
        {
            case "sonido":
                _soundOn = !_soundOn;
                _event = NotchEvent.Sound;
                return true;
            case "temporizador":
                if (TimerOn) _timerMin = 0;
                else _detail = true;
                return true;
            case "ia":
                _detail = !_detail;
                return true;
        }
        return false;
    }

    void Drop(Vector2 cur)
    {
        var mon = _mon;
        foreach (var a in _areas)
        {
            if (!a.Monitor.HasPoint(new Vector2I(Mathf.RoundToInt(cur.X), Mathf.RoundToInt(cur.Y))) || a.Monitor == _mon) continue;
            string mode = a.Primary ? "principal" : a.Monitor == PickMonitor(_areas, "arriba") ? "arriba" : null;
            if (mode == null) continue;
            Config.Set("notch", JsonValue.Create(mode));
            mon = a.Monitor;
        }
        float half = Shape(Mathf.Clamp(_open, 0f, 1f)).Size.X * _scale * 0.5f;
        float cx = _origin.X + WinSize.X * 0.5f, top = _origin.Y;
        cx = Mathf.Clamp(cx, mon.Position.X + half + 6f, mon.End.X - half - 6f);
        top = Mathf.Clamp(top, mon.Position.Y, mon.End.Y - 80f * _scale);
        float snap = 48f * _scale, mid = mon.Position.X + mon.Size.X * 0.5f;
        if (Mathf.Abs(cx - mid) < snap) cx = mid;
        if (_pegar)
        {
            if (top - mon.Position.Y < snap) top = mon.Position.Y;
            if (cx - half - mon.Position.X < snap) cx = mon.Position.X + half + 6f;
            if (mon.End.X - cx - half < snap) cx = mon.End.X - half - 6f;
        }
        bool auto = cx == mid && top == mon.Position.Y;
        JsonNode node = auto ? JsonValue.Create("auto") : new JsonObject
        {
            ["x"] = Math.Round((cx - mon.Position.X) / mon.Size.X, 4),
            ["y"] = Math.Round((top - mon.Position.Y) / mon.Size.Y, 4),
        };
        Config.Set("notch_pos", node);
        _optT = 0f;
        _place = "";
    }

    bool ChipClick(Vector2 local)
    {
        for (int i = 0; i < 3; i++)
            if (_chips[i].Size.X > 0f && _chips[i].HasPoint(local))
            {
                _timerMin = TimerSteps[i];
                _timerEnd = DateTime.Now.AddMinutes(_timerMin);
                _detail = false;
                _hover = false;
                return true;
            }
        if (_chips[3].Size.X > 0f && _chips[3].HasPoint(local) && TimerOn) { _timerMin = 0; return true; }
        if (_chips[4].Size.X > 0f && _chips[4].HasPoint(local))
        {
            _soundOn = !_soundOn;
            _event = NotchEvent.Sound;
            return true;
        }
        return false;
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
        var p = r.Position * _scale;
        var e = new Vector2(r.End.X, Mathf.Min(r.End.Y, H)) * _scale;
        _w.MousePassthroughPolygon = new[] { p, new Vector2(e.X, p.Y), e, new Vector2(p.X, e.Y) };
    }

    void KeepOnTop(bool lowered)
    {
        if (lowered) return;
        var p = Shape(Mathf.Clamp(_open, 0f, 1f)).GetCenter() * _scale;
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
        bool floating = _moving || _origin.Y > _mon.Position.Y + 1;
        float botR = Mathf.Min(Mathf.Lerp(3f, 17f, ec) * _round, r.Size.Y * 0.5f);
        float topR = floating ? botR : Mathf.Lerp(3f, 0f, ec);
        var bar = _in.Docked ? new Color(_in.Body, 0.97f) : BarFill;
        if (_autoHide && !_in.Docked) bar.A *= Mathf.Lerp(0.22f, 1f, Mathf.Clamp(_pre + ec, 0f, 1f));
        if ((_in.Dragging || _moving) && _open < 0.5f) bar = bar.Lerp(Red, 0.5f + 0.5f * Mathf.Sin(_time * 6f));
        _box.BgColor = bar.Lerp(Fill(1f), Mathf.Clamp(e * 1.6f, 0f, 1f));
        bool dock = _kind == NotchKind.Dock && e > 0.5f;
        bool edge = dock || _moving || _border && e > 0.5f;
        _box.BorderColor = edge ? new Color(Red, dock || _moving ? 0.9f : 0.55f) : new Color(0f, 0f, 0f, 0f);
        _box.SetBorderWidthAll(edge ? (dock ? 2 : 1) : 0);
        if (!floating) _box.BorderWidthTop = 0;
        _box.CornerRadiusTopLeft = _box.CornerRadiusTopRight = Mathf.RoundToInt(topR);
        _box.CornerRadiusBottomLeft = _box.CornerRadiusBottomRight = Mathf.RoundToInt(botR);
        _c.DrawStyleBox(_box, r);
        if (e < 0.6f) return;
        float a = _alpha * Mathf.Clamp((e - 0.75f) / 0.25f, 0f, 1f) * Mathf.Clamp(1f - (_size - _target).Length() / 90f, 0f, 1f);
        if (a <= 0.01f) return;
        var o = Open(_size);
        var c = new Vector2(o.Position.X + 24f, Row * 0.5f);
        _rise = new Vector2(0f, (1f - Ease(_alpha)) * 6f);
        _c.DrawSetTransform(_rise);
        switch (_kind)
        {
            case NotchKind.Idle: if (MiniNow) PaintMini(o, a); else PaintTop(a); break;
            case NotchKind.Detail: PaintTop(a); PaintLow(a); break;
            case NotchKind.Listening: PaintListening(o, c, a); break;
            case NotchKind.Thinking: PaintThinking(o, c, a); break;
            case NotchKind.Dock: PaintDock(o, c, a); break;
            default: PaintText(o, c, a); break;
        }
        _c.DrawSetTransform(Vector2.Zero);
    }

    void Text(Vector2 at, string s, Color c, int size = 12) => _c.DrawString(_font, at, s, HorizontalAlignment.Left, -1, size, c);

    float Width(string s, int size, bool label = false) => (label ? _label : _font).GetStringSize(s, HorizontalAlignment.Left, -1, size).X;

    Vector2 _rise;

    void Mid(float x, float cy, string s, Color c, int size, bool label = false) => _c.DrawString(label ? _label : _font, new Vector2(x, Mathf.Round(cy + size * 0.36f)), s, HorizontalAlignment.Left, -1, size, c);

    void SlotIcon(Vector2 c, float a)
    {
        if (_in.Docked) FrogIn(new Rect2(c - new Vector2(21f, 18.5f), new Vector2(42f, 36f)), a);
        else LilyPad(c, 9f, a);
    }

    void PaintTop(float a)
    {
        const float cy = Row * 0.5f;
        var now = DateTime.Now;
        foreach (var it in _items)
        {
            if (!it.Top) continue;
            float x = it.R.Position.X;
            switch (it.Id)
            {
                case "sapo": SlotIcon(it.R.GetCenter(), a); break;
                case "fecha": Mid(x, cy, DateText(now), new Color(Soft, a), 12, true); break;
                case "reloj": Mid(x, cy, Clock(now), new Color(Colors.White, a), 13); break;
                case "temporizador":
                    TimerRing(new Vector2(x + 6.5f, cy), 6f, a);
                    if (TimerOn) Mid(x + 19f, cy, Remaining(), new Color(Colors.White, a), 13);
                    break;
                case "sonido": Note(new Vector2(x + 7f, cy), 6f, _soundOn ? Colors.White : Dim, a); break;
                default:
                    if (!StatOf(it.Id, out _, out var val, out var col)) break;
                    Icon(it.Id, new Vector2(x + 6.5f, cy), 6.5f, a);
                    Mid(x + 18f, cy, val, new Color(col, a), 12);
                    break;
            }
        }
        Gear(_gear.GetCenter(), a);
        if (_chev.Size.X <= 0f) return;
        var cc = _chev.GetCenter();
        float d = _detail ? -1f : 1f;
        _c.DrawPolyline(new[] { cc + new Vector2(-4.5f, -2f * d), cc + new Vector2(0f, 2.4f * d), cc + new Vector2(4.5f, -2f * d) }, new Color(Soft, a), 2f, true);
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

    void PaintLow(float a)
    {
        foreach (var it in _items)
        {
            if (it.Top) continue;
            var r = it.R;
            Round(r, 12, new Color(Tile, Tile.A * a));
            float cy = r.GetCenter().Y;
            if (it.Id.StartsWith("ia#"))
            {
                PaintIa(r, int.Parse(it.Id[3..]), a);
                continue;
            }
            if (!StatOf(it.Id, out var name, out var val, out var col)) continue;
            bool pet = it.Id is "animo" or "energia" or "hambre";
            if (it.Id == "sapo") SlotIcon(new Vector2(r.Position.X + 24f, cy), a);
            else Icon(it.Id, new Vector2(r.Position.X + 23f, cy), pet ? 12.5f : 9f, a);
            float x = r.Position.X + 44f;
            Mid(x, cy - 8f, name, new Color(Soft, a), 11, true);
            Mid(x, cy + 8f, val, new Color(col, a), 13);
        }
        for (int i = 0; i < 4; i++)
        {
            if (_chips[i].Size.X <= 0f) continue;
            bool cancel = i == 3;
            if (cancel && !TimerOn) continue;
            Chip(_chips[i], cancel ? "Cancelar" : TimerSteps[i] + " min", !cancel && TimerOn && _timerMin == TimerSteps[i], a);
        }
        if (_chips[4].Size.X <= 0f) return;
        Chip(_chips[4], "", _soundOn, a);
        var ink = _soundOn ? OnAccent : Soft;
        float mid = _chips[4].GetCenter().Y;
        Note(new Vector2(_chips[4].Position.X + 19f, mid), 6f, ink, a);
        Mid(_chips[4].Position.X + 33f, mid, "Croacs", new Color(ink, a), 12);
    }

    Color OnAccent => Red.Luminance > 0.4f ? new Color("10160e") : Colors.White;
    static readonly Color Soft = new("a9b0a6");

    void Round(Rect2 r, int rad, Color c)
    {
        _mini.SetCornerRadiusAll(rad);
        _mini.BgColor = c;
        _c.DrawStyleBox(_mini, r);
        _mini.SetCornerRadiusAll(7);
    }

    void PaintIa(Rect2 r, int i, float a)
    {
        float cy = r.GetCenter().Y;
        var c = new Vector2(r.Position.X + 23f, cy);
        float x = r.Position.X + 46f, max = r.End.X - 10f - x;
        bool none = i >= _ia.Count;
        float five = none ? -1f : _ia[i].Five, seven = none ? -1f : _ia[i].Seven;
        Ring(c, 14f, 3f, five, a);
        Ring(c, 9.2f, 2.4f, seven, a);
        Fill(Star4(c, 4.2f), new Color(five < 0f ? Dim : IaColor(five), a));
        Mid(x, cy - 8f, Fit(none ? "Uso de IA" : _ia[i].Name, max, 12), new Color(five < 0f ? Soft : Colors.White, a), 12);
        if (five < 0f && seven < 0f)
        {
            Mid(x, cy + 8f, Fit(none ? "Agrega tu cuenta" : "Sin datos", max, 11), new Color(Soft, a), 11, true);
            return;
        }
        var val = (five < 0f ? "--" : Mathf.RoundToInt(five) + "%") + (_ia[i].Reset is { } rs ? " · " + Ago(rs - DateTimeOffset.Now) : "");
        Mid(x, cy + 8f, val, new Color(five >= 70f ? IaColor(five) : Colors.White, a), 12);
        if (seven < 0f) return;
        var wk = "sem " + Mathf.RoundToInt(seven) + "%";
        float ww = Width(wk, 11, true);
        if (Width(val, 12) + ww + 10f <= max) Mid(r.End.X - 12f - ww, cy + 8f, wk, new Color(seven >= 70f ? IaColor(seven) : Soft, a), 11, true);
    }

    string Fit(string s, float w, int size)
    {
        if (Width(s, size) <= w) return s;
        while (s.Length > 2 && Width(s + "…", size) > w) s = s[..^1];
        return s.TrimEnd() + "…";
    }

    void Ring(Vector2 c, float rad, float w, float v, float a)
    {
        _c.DrawArc(c, rad, 0f, Mathf.Tau, 40, new Color(1f, 1f, 1f, 0.12f * a), w, true);
        float k = Mathf.Clamp(v / 100f, 0f, 1f);
        if (k <= 0f) return;
        var col = new Color(IaColor(v), a);
        float s = -Mathf.Pi * 0.5f, e = s + Mathf.Tau * k;
        _c.DrawArc(c, rad, s, e, 40, col, w, true);
        foreach (var t in new[] { s, e }) _c.DrawCircle(c + new Vector2(Mathf.Cos(t), Mathf.Sin(t)) * rad, w * 0.5f, col, true, -1f, true);
    }

    static readonly Vector2[] BoltShape = { new(0.22f, -1f), new(-0.68f, 0.16f), new(-0.08f, 0.16f), new(-0.24f, 1f), new(0.68f, -0.24f), new(0.08f, -0.24f) };

    static Vector2[] Place(Vector2[] unit, Vector2 c, float s)
    {
        var p = new Vector2[unit.Length];
        for (int i = 0; i < p.Length; i++) p[i] = c + unit[i] * s;
        return p;
    }

    static Vector2[] HeartShape(Vector2 c, float s)
    {
        var p = new Vector2[28];
        for (int i = 0; i < p.Length; i++)
        {
            float t = Mathf.Tau * i / p.Length, n = Mathf.Sin(t);
            p[i] = c + new Vector2(16f * n * n * n, -(13f * Mathf.Cos(t) - 5f * Mathf.Cos(2f * t) - 2f * Mathf.Cos(3f * t) - Mathf.Cos(4f * t)) - 2f) * (s / 15.5f);
        }
        return p;
    }

    static Vector2[] Leaning(Vector2 c, float rx, float ry, float rot)
    {
        var p = MiniOval(Vector2.Zero, rx, ry);
        for (int i = 0; i < p.Length; i++) p[i] = c + p[i].Rotated(rot);
        return p;
    }

    static Vector2[] Star4(Vector2 c, float s)
    {
        var p = new Vector2[8];
        for (int i = 0; i < 8; i++)
        {
            float t = Mathf.Tau * i / 8f - Mathf.Pi * 0.5f;
            p[i] = c + new Vector2(Mathf.Cos(t), Mathf.Sin(t)) * (i % 2 == 0 ? s : s * 0.4f);
        }
        return p;
    }

    void Fill(Vector2[] p, Color c, float soft = 1.4f)
    {
        _c.DrawColoredPolygon(p, c);
        var closed = new Vector2[p.Length + 1];
        p.CopyTo(closed, 0);
        closed[^1] = p[0];
        _c.DrawPolyline(closed, c, soft, true);
    }

    void Liquid(Vector2[][] parts, Vector2 c, float s, float level, Color col, float a)
    {
        foreach (var p in parts) Fill(p, new Color(col.Lerp(Colors.Black, 0.72f), a));
        level = Mathf.Clamp(level, 0f, 1f);
        if (level <= 0.01f) return;
        float top = c.Y + s - 2f * s * level;
        var water = new Vector2[11];
        for (int i = 0; i < 9; i++)
        {
            float k = i / 8f;
            water[i] = new Vector2(c.X + (k * 2f - 1f) * s * 1.4f, top + (level < 0.98f ? Mathf.Sin(k * 7f + _time * 2.4f) * s * 0.07f : -s));
        }
        water[9] = c + new Vector2(s * 1.4f, s * 1.4f);
        water[10] = c + new Vector2(-s * 1.4f, s * 1.4f);
        foreach (var p in parts)
            foreach (var cut in Geometry2D.IntersectPolygons(p, water))
                if (cut.Length > 2 && Geometry2D.TriangulatePolygon(cut).Length > 0) Fill(cut, new Color(col, a), 1f);
    }

    void Icon(string id, Vector2 c, float s, float a)
    {
        var line = new Color(Soft, a);
        float w = Mathf.Max(1.5f, s * 0.2f);
        switch (id)
        {
            case "energia": Liquid(new[] { Place(BoltShape, c, s) }, c, s, _in.Energy, _in.Energy < 0.25f ? Warn : Bolt, a); break;
            case "animo":
                Liquid(new[] { HeartShape(c, s) }, c, s, _in.Mood, _in.Mood < 0.25f ? Warn : Love, a);
                if (s < 10f) break;
                {
                    var ink = new Color(0.16f, 0.05f, 0.08f, a);
                    _c.DrawCircle(c + new Vector2(-s * 0.32f, -s * 0.12f), s * 0.1f, ink, true, -1f, true);
                    _c.DrawCircle(c + new Vector2(s * 0.32f, -s * 0.12f), s * 0.1f, ink, true, -1f, true);
                    if (_in.Mood >= 0.45f) _c.DrawArc(c + new Vector2(0f, s * 0.02f), s * 0.2f, 0.35f, Mathf.Pi - 0.35f, 10, ink, 1.5f, true);
                    else _c.DrawArc(c + new Vector2(0f, s * 0.36f), s * 0.2f, Mathf.Pi + 0.35f, Mathf.Tau - 0.35f, 10, ink, 1.5f, true);
                }
                break;
            case "hambre":
                foreach (int side in new[] { -1, 1 }) Fill(Leaning(c + new Vector2(side * s * 0.56f, -s * 0.5f), s * 0.52f, s * 0.32f, side * -0.6f), new Color(0.85f, 0.95f, 1f, 0.55f * a));
                Liquid(new[] { MiniOval(c + new Vector2(0f, s * 0.22f), s * 0.62f, s * 0.74f) }, c + new Vector2(0f, s * 0.22f), s * 0.74f, 1f - _in.Hunger, _in.Hunger > 0.7f ? Warn : Tummy, a);
                if (s < 10f) break;
                foreach (int side in new[] { -1, 1 })
                {
                    _c.DrawCircle(c + new Vector2(side * s * 0.26f, -s * 0.12f), s * 0.23f, new Color(1f, 1f, 1f, a), true, -1f, true);
                    _c.DrawCircle(c + new Vector2(side * s * 0.21f, -s * 0.08f), s * 0.12f, new Color(0.05f, 0.05f, 0.05f, a), true, -1f, true);
                }
                _c.DrawArc(c + new Vector2(0f, s * 0.3f), s * 0.17f, 0.35f, Mathf.Pi - 0.35f, 10, new Color(0.05f, 0.12f, 0.04f, a), 1.5f, true);
                break;
            case "ia": Liquid(new[] { Star4(c, s) }, c, s, _iaMax / 100f, IaColor(_iaMax), a); break;
            case "cpu":
                foreach (float k in new[] { -0.35f, 0.35f })
                {
                    _c.DrawLine(c + new Vector2(k * s, -s), c + new Vector2(k * s, s), line, w * 0.8f, true);
                    _c.DrawLine(c + new Vector2(-s, k * s), c + new Vector2(s, k * s), line, w * 0.8f, true);
                }
                Round(new Rect2(c - Vector2.One * s * 0.72f, Vector2.One * s * 1.44f), Mathf.RoundToInt(s * 0.35f), line);
                Round(new Rect2(c - Vector2.One * s * 0.32f, Vector2.One * s * 0.64f), 1, new Color(0f, 0f, 0f, a));
                break;
            case "gpu":
                Round(new Rect2(c - new Vector2(s, s * 0.68f), new Vector2(s * 2f, s * 1.36f)), Mathf.RoundToInt(s * 0.35f), line);
                _c.DrawCircle(c, s * 0.44f, new Color(0f, 0f, 0f, a), true, -1f, true);
                _c.DrawCircle(c, s * 0.16f, line, true, -1f, true);
                break;
            case "ram":
                Round(new Rect2(c - new Vector2(s, s * 0.6f), new Vector2(s * 2f, s * 0.95f)), 2, line);
                for (int i = 0; i < 4; i++) _c.DrawLine(c + new Vector2((-0.72f + i * 0.48f) * s, s * 0.4f), c + new Vector2((-0.72f + i * 0.48f) * s, s * 0.75f), line, w * 0.9f, true);
                for (int i = 0; i < 3; i++) _c.DrawRect(new Rect2(c + new Vector2((-0.72f + i * 0.52f) * s, -s * 0.36f), new Vector2(s * 0.36f, s * 0.44f)), new Color(0f, 0f, 0f, a));
                break;
            case "bateria":
                {
                    int b = Mathf.Max(0, SysStats.Battery);
                    var col = SysStats.Charging ? Tummy : b < 20 ? Warn : Colors.White;
                    var box = new Rect2(c - new Vector2(s, s * 0.6f), new Vector2(s * 1.8f, s * 1.2f));
                    Round(box, Mathf.RoundToInt(s * 0.35f), new Color(1f, 1f, 1f, 0.26f * a));
                    Round(new Rect2(box.Position, new Vector2(Mathf.Max(3f, box.Size.X * b / 100f), box.Size.Y)), Mathf.RoundToInt(s * 0.35f), new Color(col, a));
                    _c.DrawLine(c + new Vector2(s, -s * 0.22f), c + new Vector2(s, s * 0.22f), new Color(1f, 1f, 1f, 0.45f * a), w, true);
                    if (SysStats.Charging) Fill(Place(BoltShape, c - new Vector2(s * 0.1f, 0f), s * 0.5f), new Color(0.05f, 0.12f, 0.04f, a), 0.8f);
                    break;
                }
            case "disco":
                _c.DrawCircle(c, s * 0.95f, line, true, -1f, true);
                _c.DrawCircle(c, s * 0.3f, new Color(0f, 0f, 0f, a), true, -1f, true);
                break;
            case "reloj":
                _c.DrawArc(c, s * 0.88f, 0f, Mathf.Tau, 32, line, w, true);
                _c.DrawPolyline(new[] { c + new Vector2(0f, -s * 0.48f), c, c + new Vector2(s * 0.36f, s * 0.2f) }, line, w, true);
                break;
            case "fecha":
                Round(new Rect2(c - new Vector2(s * 0.9f, s * 0.8f), new Vector2(s * 1.8f, s * 1.7f)), Mathf.RoundToInt(s * 0.4f), line);
                _c.DrawRect(new Rect2(c - new Vector2(s * 0.62f, s * 0.2f), new Vector2(s * 1.24f, s * 0.8f)), new Color(0f, 0f, 0f, a));
                break;
        }
    }

    void Note(Vector2 c, float s, Color col, float a)
    {
        var k = new Color(col, a);
        Fill(Leaning(c + new Vector2(-s * 0.35f, s * 0.6f), s * 0.42f, s * 0.32f, -0.35f), k, 0.8f);
        _c.DrawPolyline(new[] { c + new Vector2(s * 0.02f, s * 0.55f), c + new Vector2(s * 0.02f, -s * 0.85f), c + new Vector2(s * 0.62f, -s * 0.4f) }, k, 1.8f, true);
    }

    void LilyPad(Vector2 c, float s, float a)
    {
        var p = new Vector2[23];
        p[0] = c;
        for (int i = 0; i < 22; i++)
        {
            float t = Mathf.Lerp(-0.25f, Mathf.Tau - 0.85f, i / 21f);
            p[i + 1] = c + new Vector2(Mathf.Cos(t) * s, Mathf.Sin(t) * s * 0.78f);
        }
        Fill(p, new Color(_in.Connected ? new Color("5fae4c") : Dim, a));
        var f = c + new Vector2(-s * 0.2f, -s * 0.12f);
        for (int i = 0; i < 5; i++)
        {
            float t = Mathf.Tau * i / 5f - Mathf.Pi * 0.5f;
            _c.DrawCircle(f + new Vector2(Mathf.Cos(t), Mathf.Sin(t)) * s * 0.24f, s * 0.19f, new Color(_in.Connected ? new Color("ffb3c7") : Grey, a), true, -1f, true);
        }
        _c.DrawCircle(f, s * 0.14f, new Color(_in.Connected ? Bolt : Soft, a), true, -1f, true);
    }

    static Rect2 WearBox(string id)
    {
        float l = -14f, r = 14f, t = -13f;
        switch (id)
        {
            case "gorro": t = -22.5f; break;
            case "corona": t = -17.5f; break;
            case "mono": t = -15.5f; break;
            case "audifonos": l = -16f; r = 16f; t = -16f; break;
            case "leaf": t = -18.5f; break;
            case "drop": t = -21f; break;
            case "moon": r = 18f; t = -18f; break;
            case "sparkle": l = -17f; r = 18f; t = -17f; break;
        }
        return new Rect2(l, t, r - l, 10.8f - t);
    }

    void FrogIn(Rect2 box, float a)
    {
        var b = WearBox(_in.Wear);
        float k = Mathf.Min(1.2f, Mathf.Min(box.Size.X / b.Size.X, box.Size.Y / b.Size.Y));
        var at = new Vector2(box.GetCenter().X - b.GetCenter().X * k, box.End.Y - (box.Size.Y - b.Size.Y * k) * 0.5f - b.End.Y * k);
        _c.DrawSetTransform(_rise + at, 0f, Vector2.One * k);
        MiniFrog(Vector2.Zero, a);
        _c.DrawSetTransform(_rise);
    }

    void Chip(Rect2 r, string label, bool lit, float a)
    {
        Round(r, 13, lit ? new Color(Red, a) : new Color(1f, 1f, 1f, 0.1f * a));
        var c = r.GetCenter();
        if (label.Length > 0) Mid(c.X - Width(label, 12) * 0.5f, c.Y, label, new Color(lit ? OnAccent : Colors.White, a), 12);
    }

    void PaintListening(Rect2 r, Vector2 c, float a)
    {
        float beat = 0.5f + 0.5f * Mathf.Sin(_time * 7f);
        if (_in.Docked) FrogIn(new Rect2(c - new Vector2(10f, 10f), new Vector2(20f, 20f)), a);
        else _c.DrawCircle(c, 4f + beat, new Color(Ear, a), true, -1f, true);
        _c.DrawArc(c, 11f + beat, 0f, Mathf.Tau, 40, new Color(Ear, 0.9f * a), 2f, true);
        float t = Mathf.PosMod(_since * 1.1f, 1f);
        _c.DrawArc(c, 12f + t * 4f, 0f, Mathf.Tau, 40, new Color(Ear, (1f - t) * 0.6f * a), 1.5f, true);
        float x0 = c.X + 20f;
        Mid(x0, Row * 0.5f, "Te escucho", new Color(Ear, a), 13);
        float wx = x0 + Width("Te escucho", 13) + 10f;
        for (int col = 0; col < 12; col++)
        {
            float x = wx + col * 6f;
            if (x > r.End.X - 14f) break;
            float h = 3f + 14f * Mathf.Abs(Mathf.Sin(_time * 5f + col * 0.55f) * Mathf.Sin(_time * 2.3f + col * 0.21f));
            _c.DrawLine(new Vector2(x, Row * 0.5f - h * 0.5f), new Vector2(x, Row * 0.5f + h * 0.5f), new Color(Ear, a), 2f, true);
        }
    }

    void PaintThinking(Rect2 r, Vector2 c, float a)
    {
        if (_in.Docked) SlotIcon(c, a);
        else _c.DrawArc(c, 7f, _since * 6f, _since * 6f + Mathf.Pi * 1.3f, 24, new Color(Red, a), 2f, true);
        float x0 = c.X + 20f;
        Mid(x0, Row * 0.5f, "Pensando", new Color(Colors.White, a), 13);
        float dx = x0 + Width("Pensando", 13) + 14f;
        for (int i = 0; i < 3; i++)
        {
            float hop = Mathf.Max(0f, Mathf.Sin(_since * 6f - i * 0.8f));
            _c.DrawCircle(new Vector2(dx + i * 11f, Row * 0.5f + 2f - hop * 5f), 3f, new Color(Red, a * (0.55f + 0.45f * hop)), true, -1f, true);
        }
    }

    void PaintDock(Rect2 r, Vector2 c, float a)
    {
        LilyPad(c, 10f + Mathf.Sin(_time * 6f), a);
        Mid(c.X + 20f, Row * 0.5f, "Suéltalo aquí", new Color(Colors.White, a), 13);
    }

    void PaintText(Rect2 r, Vector2 c, float a)
    {
        if (_in.Docked) SlotIcon(c, a);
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
        {
            var sb = _mini;
            sb.SetCornerRadiusAll(4);
            sb.BgColor = new Color(Colors.White, a);
            _c.DrawStyleBox(sb, new Rect2(c - new Vector2(8f, 6f), new Vector2(16f, 11f)));
            sb.SetCornerRadiusAll(7);
            _c.DrawColoredPolygon(new[] { c + new Vector2(-4f, 4f), c + new Vector2(1f, 4f), c + new Vector2(-5f, 9f) }, new Color(Colors.White, a));
            _c.DrawLine(c + new Vector2(-4f, -1f), c + new Vector2(4f, -1f), new Color(Red, a), 1.5f, true);
        }
        if (_text.Length == 0) return;
        float x0 = c.X + 24f, w = r.End.X - 14f - x0;
        Wrap(w);
        IList<string> show = _lines;
        if (_lines.Count > 2)
        {
            if (_kind == NotchKind.Speaking) show = _lines.GetRange(_lines.Count - 2, 2);
            else
            {
                var second = _lines[1];
                while (second.Length > 1 && Width(second + "…", 13) > w) second = second[..^1];
                show = new List<string> { _lines[0], second.TrimEnd() + "…" };
            }
        }
        float y0 = show.Count > 1 ? 22f : Row * 0.5f + 4.7f;
        for (int i = 0; i < show.Count; i++) Text(new Vector2(x0, y0 + i * 17f), show[i], new Color(Colors.White, a), 13);
    }

    void MiniFrog(Vector2 c, float a)
    {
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
        {
            if (a == "--notch-demo") _notchDemo = true;
            if (a.StartsWith("--notch-shot=")) { _notchDemo = true; _notchShot = a[13..]; }
        }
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

    int _demoStep = -1, _shotStep = -1;
    string _notchShot;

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
        if (_notchShot != null && step != _shotStep && Mathf.PosMod(_time, 2f) > 1.7f)
        {
            _shotStep = step;
            _notch.Shot($"{_notchShot}_{step}.png");
        }
        input.Level = 0.5f + 0.5f * Mathf.Sin(_time * 11f) * Mathf.Sin(_time * 3.7f);
        if (step != _demoStep)
        {
            _demoStep = step;
            GD.Print($"notch demo: {input.Kind}");
        }
    }
}
