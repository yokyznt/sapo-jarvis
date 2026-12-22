using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public enum NotchKind { Idle, Listening, Thinking, Speaking, Say, Hermes, Alert, Detail, Dock, Drop }

public enum NotchEvent { None, Undock, Pet, Prefs, Sound, Timer, Chat, Calm, AlertDone, Feed, Game }

public struct NotchInput
{
    public NotchKind Kind;
    public string Text;
    public float Level;
    public bool Connected;
    public float Energy, Mood, Hunger;
    public bool Asleep, Docked, Happy, Dragging, Calm, Game;
    public Color Body, Outline, WearColor;
    public string Wear;
}

public sealed partial class Notch
{
    const int W = 720, H = 440, Row = 40, SlotW = 42, MiniH = 32, TileH = 42;
    static readonly Vector2 LineSize = new(72, 6), DotSize = new(14, 14);
    const float ColW = 64f;
    float ColFoot => OnTop("ajustes") || OnTop("flecha") ? 34f : 6f;
    const float BarY = 5f, Gap = 13f, Pad = 6f;
    Color Red = new("d71921");
    static readonly Color Amber = new("ffb84d");
    static readonly Color Warn = new("ff5d5d");
    static readonly Color Bolt = new("f2c14e"), Love = new("ef7d95"), Tummy = new("7fd08a"), Spark = new("b9a3f5"), Tile = new(1f, 1f, 1f, 0.07f);
    static readonly Dictionary<string, Color> Accents = new()
    {
        ["rojo"] = new("d71921"), ["blanco"] = new("ededed"), ["verde"] = new("3ddc84"), ["azul"] = new("38a3ff"), ["ambar"] = new("ffb020"), ["morado"] = new("a970ff"),
    };
    static readonly HashSet<string> Known = new() { "ajustes", "flecha", "titulo", "sapo", "fecha", "reloj", "temporizador", "sonido", "cpu", "gpu", "ram", "bateria", "disco", "ia", "claude", "codex", "animo", "energia", "hambre", "musica", "clima", "avisos", "recordatorio", "red", "cronometro" };
    static readonly string[] DefIzq = { "sapo", "fecha", "reloj" }, DefDer = { "cpu", "ram", "musica", "clima", "avisos", "ia", "ajustes", "flecha" }, DefAbajo = { "energia", "animo", "hambre", "titulo", "reloj", "clima", "recordatorio", "musica", "gpu", "red", "disco", "bateria", "temporizador" };
    bool _always = true, _hoverOpen = true, _secs, _h24, _pegar = true, _autoHide, _border;
    string _rest = "mini", _fill = "negro", _miniKind = "hora", _layoutKey = "", _posKey = "auto", _place = "";
    float _scale = 1f, _opacity = 1f, _round = 1f, _px = 0.5f, _py;
    bool _free, _dotOn = true;
    float _ax = 0.5f;
    string _abre = "lado";
    string[] _izq = DefIzq, _der = DefDer, _abajo = DefAbajo;
    bool _soundOn = true;
    DateTime _timerEnd;
    int _timerMin, _doneMin;

    public int DoneMinutes => _doneMin;
    static readonly int[] TimerSteps = { 5, 15, 25, 45 };

    public int TimerMinutes => _timerMin;
    bool TimerOn => _timerMin > 0;
    float _springK = 1f, _bounce = 0.68f, _optT;
    bool _clickOpen;

    bool Side => _ax != 0.5f;
    bool Dot => _dotOn && Side;
    Vector2 BarSize => Dot ? DotSize : LineSize;
    bool Column => Side && _abre != "lado" && _kind == NotchKind.Idle && !MiniNow;
    string RestMode => _autoHide || Dot ? "barra" : _rest;
    bool MiniNow => _kind == NotchKind.Idle && !_hover && !Peek && (RestMode == "mini" || TimerOn || WatchOn);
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
        public readonly string Name, Who;
        public readonly float Five, Seven;
        public readonly DateTimeOffset? Reset;
        public IaRow(string name, string who, float five, float seven, DateTimeOffset? reset) { Name = name; Who = who; Five = five; Seven = seven; Reset = reset; }
    }

    readonly List<Item> _items = new();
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
        _dotOn = Config.GetBool("notch_punto", true);
        _abre = Config.GetString("notch_abre", "lado") switch { "arriba" => "arriba", "abajo" => "abajo", _ => "lado" };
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
        ReadPages();
        var layout = Config.GetNode("notch_layout");
        var lk = layout?.ToJsonString() ?? "";
        if (lk != _layoutKey)
        {
            _layoutKey = lk;
            _izq = Zone(layout, "izq", DefIzq);
            _der = Zone(layout, "der", DefDer);
            _abajo = Zone(layout, "abajo", DefAbajo, true);
            if (layout is JsonObject old && old["v"] == null) UpgradeLayout();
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

    void UpgradeLayout()
    {
        var der = new List<string>(_der);
        foreach (var id in new[] { "ajustes", "flecha" })
            if (!der.Contains(id)) der.Add(id);
        var low = new List<string> { "titulo", "reloj", "clima", "recordatorio", "musica" };
        if (Array.IndexOf(_abajo, "ia") >= 0) low.Add("ia");
        foreach (var id in _abajo)
            if (id is not ("sapo" or "fecha") && !low.Contains(id)) low.Add(id);
        _der = der.ToArray();
        _abajo = low.ToArray();
    }

    bool OnTop(string id) => Array.IndexOf(_izq, id) >= 0 || Array.IndexOf(_der, id) >= 0;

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

    static string[] Zone(JsonNode n, string key, string[] def, bool blocks = false)
    {
        if (n is not JsonObject o || o[key] is not JsonArray a) return def;
        var list = new List<string>();
        foreach (var x in a)
            if (x is JsonValue v && v.TryGetValue<string>(out var s) && (Known.Contains(s) || blocks && Blocks.ContainsKey(s)) && !list.Contains(s)) list.Add(s);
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
                var who = o["provider"] is JsonValue pv && pv.TryGetValue<string>(out var ps) ? ps : "";
                if (who.Length == 0) who = name.Contains("Codex", StringComparison.OrdinalIgnoreCase) || name.Contains("GPT", StringComparison.OrdinalIgnoreCase) ? "codex" : "claude";
                if (who == "claude" && !_useClaude || who == "codex" && !_useCodex) continue;
                _ia.Add(new IaRow(name, who, five, seven, reset));
            }
            _iaMax = Mathf.Max(IaOf("claude"), IaOf("codex"));
        }
        catch (Exception) { }
    }

    void ReadDisk(float dt)
    {
        _diskT -= dt;
        if (_diskT > 0f) return;
        _diskT = 30f;
        try
        {
            var d = new DriveInfo(Path.GetPathRoot(System.Environment.SystemDirectory));
            _disk = (int)Math.Round(100.0 * (d.TotalSize - d.AvailableFreeSpace) / d.TotalSize);
            _diskFree = (int)(d.AvailableFreeSpace >> 30);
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

    string MiniText() => TimerOn ? Remaining() : WatchOn ? WatchText() : Clock(DateTime.Now);

    string MiniExtra()
    {
        if (TimerOn || WatchOn) return "";
        if (_miniKind == "bateria" && SysStats.Battery >= 0) return SysStats.Battery + "%";
        if (_miniKind == "ia" && _iaMax >= 0f) return Mathf.RoundToInt(_iaMax) + "%";
        if (_miniKind == "clima" && NotchData.Sky != null) return NotchData.Sky.Temp + "°";
        if (_miniKind == "musica" && NotchData.HasMusic) return Fit(NotchData.Title, 130f, 12);
        return "";
    }

    float MiniExtraW => MiniExtra() is { Length: > 0 } x ? 28f + Width(x, 12) : 0f;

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

    float MiniLead => TimerOn || WatchOn ? 19f : _miniKind == "sapo" || _in.Docked ? 33f : 15f;

    void PaintMini(Rect2 r, float a)
    {
        var text = MiniText();
        var extra = MiniExtra();
        float lead = MiniLead, tw = Width(text, 13);
        float cy = r.Position.Y + r.Size.Y * 0.5f;
        float x = r.Position.X + (r.Size.X - lead - tw - MiniExtraW) * 0.5f;
        if (TimerOn) TimerRing(new Vector2(x + 6f, cy), 6f, a);
        else if (!WatchOn && (_miniKind == "sapo" || _in.Docked)) FrogIn(new Rect2(x - 4f, r.Position.Y + 1f, 34f, r.Size.Y - 3f), a);
        else if (WatchOn) Ico("timer", new Vector2(x + 6f, cy), 13f, new Color(Red, a));
        else Status(new Vector2(x + 4f, cy), a);
        Mid(x + lead, cy, text, new Color(Colors.White, a), 13);
        if (extra.Length == 0) return;
        float ex = x + lead + tw + 10f;
        if (_miniKind == "ia") Ico(IaWho, new Vector2(ex + 6f, cy), 13f, new Color(Brand(IaWho), a));
        else Icon(_miniKind, new Vector2(ex + 6f, cy), 6.5f, a);
        Mid(ex + 18f, cy, extra, new Color(Colors.White, a), 12);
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
            if (Moving || _moving || _gliding || PageMoving || _alpha < 1f || _in.Dragging) return _hz;
            if (_open <= 0f) return 0;
            if (GameOn || _kind == NotchKind.Detail && Has(_page, "moscas") && (_lickT < 1f || _popT < 1f)) return _hz;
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
        _w.FilesDropped += f => Dropped?.Invoke(f);
        _w.Visible = true;
        _hwnd = (IntPtr)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, _w.GetWindowId());
        long ex = (long)Win32.GetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE);
        ex = (ex | Win32.WS_EX_TOOLWINDOW | Win32.WS_EX_NOACTIVATE) & ~Win32.WS_EX_APPWINDOW;
        Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
        Win32.SetWindowLongPtr(_hwnd, Win32.GWL_EXSTYLE, (IntPtr)ex);
        Win32.NoFrame(_hwnd);
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, -16000, -16000, W, H, Win32.SWP_NOACTIVATE | Win32.SWP_FRAMECHANGED | Win32.SWP_NOOWNERZORDER);
        Font face = ResourceLoader.Exists("res://fonts/Figtree.ttf") ? GD.Load<Font>("res://fonts/Figtree.ttf") : new SystemFont { FontNames = new[] { "Figtree", "Segoe UI" }, FontWeight = 700 };
        _font = Weight(face, 650);
        _label = Weight(face, 500);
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

    Vector2 ToLocal(Vector2 screen) => (screen - (Vector2)_origin) / _scale - new Vector2(0f, _oy);

    public bool DockZone(Vector2 screen)
    {
        if (!_shown) return false;
        var l = ToLocal(screen);
        return l.Y >= (_bottom ? -50f : 0f) && l.Y < 84f && Mathf.Abs(l.X - W * _ax) < 210f;
    }

    bool Upward(float y, Rect2I mon, bool side)
    {
        if (y <= 0.001f) return false;
        if (y >= 0.999f) return true;
        float need = H * _scale;
        if (side && _abre == "arriba" && y * mon.Size.Y >= need) return true;
        if (side && _abre == "abajo" && (1f - y) * mon.Size.Y >= need) return false;
        return y > 0.5f;
    }

    static float SideOf(float x) => x <= 0.02f ? 0f : x >= 0.98f ? 1f : 0.5f;

    Vector2I PlaceOrigin(Rect2I mon)
    {
        var ws = WinSize;
        float ax = _free ? SideOf(_px) : 0.5f;
        if (ax != _ax)
        {
            float was = Shape(_open).Position.X;
            _ax = ax;
            _origin.X += Mathf.RoundToInt((was - Shape(_open).Position.X) * _scale);
            _regionRect = new Rect2(-1, -1, 0, 0);
        }
        bool bottom = _free && Upward(_py, mon, Side);
        if (bottom != _bottom)
        {
            float was = _oy;
            _bottom = bottom;
            FitAnchor();
            _origin.Y += Mathf.RoundToInt((was - _oy) * _scale);
            _regionRect = new Rect2(-1, -1, 0, 0);
        }
        if (!_free) return new Vector2I(mon.Position.X + (mon.Size.X - ws.X) / 2, mon.Position.Y);
        float top = mon.Position.Y + _py * mon.Size.Y - (_bottom ? ws.Y : 0f);
        if (Side) return new Vector2I(_ax < 0.5f ? mon.Position.X : mon.End.X - ws.X, Mathf.RoundToInt(top));
        float half = RestWidth() * _scale * 0.5f;
        float cx = Mathf.Clamp(mon.Position.X + _px * mon.Size.X, mon.Position.X + half + 6f, mon.End.X - half - 6f);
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
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, _origin.X, _origin.Y, ws.X, ws.Y, Win32.SWP_NOACTIVATE | Win32.SWP_NOOWNERZORDER);
    }

    public void Update(float dt, NotchInput input, Desktop desk, bool hide)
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
            _open = _openV = _pre = _preV = 0f;
            _sizeV = Vector2.Zero;
            _pressNotch = _moving = _gliding = false;
            _prevLmb = Win32.KeyDown(0x01);
            return;
        }
        var place = mode + "|" + _posKey + "|" + _scale + "|" + _abre;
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
            _topT = 0f;
        }
        if (_gliding)
        {
            var o = ((Vector2)_origin).Lerp(_glide, 1f - Mathf.Exp(-dt * 16f));
            if (o.DistanceTo(_glide) < 1f) { o = _glide; _gliding = false; }
            _origin = new Vector2I(Mathf.RoundToInt(o.X), Mathf.RoundToInt(o.Y));
            MoveWindow();
        }
        _topT -= dt;
        if (_topT <= 0f)
        {
            _topT = 0.2f;
            KeepOnTop();
            _hz = Mathf.Clamp(Mathf.RoundToInt(DisplayServer.ScreenGetRefreshRate(DisplayServer.WindowGetCurrentScreen(_w.GetWindowId()))), 60, 120);
        }
        Win32.GetCursorPos(out var cp);
        var cur = new Vector2(cp.X, cp.Y);
        var local = ToLocal(cur);
        bool lmb = Win32.KeyDown(0x01);
        UpdateHover(dt, local, lmb, input.Dragging);
        if ((_hover || Peek) && input.Kind == NotchKind.Idle && _detail) input.Kind = NotchKind.Detail;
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
            TimerDone();
        }
        var txt = (input.Text ?? "").Replace('\n', ' ').Trim();
        if (txt != _text) _text = txt;
        _openTarget = _kind != NotchKind.Idle || _hover || Peek || RestMode != "barra" || TimerOn || WatchOn ? 1f : 0f;
        if (_openTarget > 0f) SysStats.Want();
        _target = Layout();
        bool opening = _openTarget > _open;
        Spring(ref _open, ref _openV, _openTarget, (opening ? 3.4f : 4.2f) * _springK, opening ? _bounce : 1f, dt);
        _open = Mathf.Clamp(_open, 0f, 1.06f);
        Spring(ref _size.X, ref _sizeV.X, _target.X, 3.8f * _springK, Mathf.Max(_bounce, 0.7f), dt);
        Spring(ref _size.Y, ref _sizeV.Y, _target.Y, 3.2f * _springK, Mathf.Min(1f, Mathf.Max(_bounce, 0.7f) + 0.08f), dt);
        if (!_size.IsFinite() || !_sizeV.IsFinite() || !float.IsFinite(_open) || !float.IsFinite(_openV))
        {
            _size = BarSize;
            _sizeV = Vector2.Zero;
            _open = _openV = 0f;
        }
        _size = _size.Clamp(BarSize, new Vector2(W - 4f, H - 4f));
        Spring(ref _pre, ref _preV, _preGoal, 5f, 0.55f, dt);
        FitAnchor();
        Plan();
        StepPage(dt);
        StepGame(dt);
        FindHot(local);
        PollClick(cur, local, lmb);
        FitRegion();
        int key = HashCode.Combine(_in.Docked, _in.Body, _in.Wear, _in.Dragging, _open > 0f ? (int)_time : -1, HashCode.Combine(_kind, _iaStamp, NotchData.Rev, _hot, _page, _calShift, HashCode.Combine(_noticeAt, _clipAt, _time - _clipDoneAt < 1.6f, _score, _playing), _oy));
        if (Fps > 0 || key != _paintKey)
        {
            _paintKey = key;
            _c.QueueRedraw();
        }
    }

    void UpdateHover(float dt, Vector2 local, bool lmb, bool dragging)
    {
        bool zone;
        if (_open < 0.5f && Dot) zone = BarRect().Grow(12f).HasPoint(local);
        else if (_open < 0.5f) zone = local.Y >= (_bottom ? -8f : 0f) && local.Y < 18f && Mathf.Abs(local.X - BarRect().GetCenter().X) < 80f;
        else zone = (_bottom || local.Y >= 0f) && Shape(1f).Grow(14f).HasPoint(local);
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
            if (_leaveT > 0.45f && !Peek) { _hover = false; _detail = false; }
        }
    }

    List<string> TopLeft()
    {
        var l = new List<string>(_izq);
        if (_in.Docked && !OnTop("sapo")) l.Insert(0, "sapo");
        if (TimerOn && !OnTop("temporizador")) l.Insert(l.Count > 0 && l[0] == "sapo" ? 1 : 0, "temporizador");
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
            case "claude" or "codex":
                {
                    float v = IaOf(id);
                    if (v < 0f) return false;
                    name = id == "claude" ? "Claude" : "Codex";
                    val = IaText(id);
                    if (v >= 70f) col = IaColor(v);
                    return true;
                }
            case "musica": if (!NotchData.HasMusic) return false; name = "Sonando"; val = Fit(NotchData.Title, 120f, 12); return true;
            case "clima": if (NotchData.Sky == null) return false; name = "Clima"; val = NotchData.Sky.Temp + "°"; return true;
            case "avisos": name = "Avisos"; val = NotchData.Notices.Count.ToString(); if (NotchData.Notices.Count == 0) col = Soft; return true;
            case "recordatorio": if (NotchData.Reminders.Count == 0) return false; name = NotchData.Reminders[0].Text; val = When(NotchData.Reminders[0].Due); return true;
            case "red": if (SysStats.Down < 0) return false; name = "Red"; val = Rate(SysStats.Down); return true;
            case "animo": name = "Ánimo"; val = Pct(Mathf.RoundToInt(_in.Mood * 100f)); if (_in.Mood < 0.25f) col = Warn; return true;
            case "energia": name = "Energía"; val = Pct(Mathf.RoundToInt(_in.Energy * 100f)); if (_in.Energy < 0.25f) col = Warn; return true;
            case "hambre": name = "Comida"; val = Pct(Mathf.RoundToInt((1f - _in.Hunger) * 100f)); if (_in.Hunger > 0.7f) col = Warn; return true;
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
            case "ajustes" or "flecha": return 18f;
            case "fecha": return Width(DateText(DateTime.Now), 12);
            case "reloj": return Width(Clock(DateTime.Now), 13);
            case "temporizador": return TimerOn ? 19f + Width(Remaining(), 13) : 13f;
            case "sonido" or "animo" or "energia" or "hambre": return 15f;
            case "cronometro": return WatchOn || _watch > TimeSpan.Zero ? 19f + Width(WatchText(), 13) : 13f;
            case "ia": return IaTopWidth();
            case "red": return SysStats.Down < 0 ? 0f : 76f;
        }
        return StatOf(id, out _, out var v, out _) ? 18f + Width(v, 12) : 0f;
    }

    float RestWidth()
    {
        float w = 22f + Gap;
        foreach (var id in TopLeft()) { float t = TopWidth(id); if (t > 0f) w += t + Gap; }
        foreach (var id in _der) { float t = TopWidth(id); if (t > 0f) w += t + Gap; }
        return Mathf.Clamp(Mathf.Ceil(w), 240f, W - 4f);
    }

    void Plan()
    {
        _items.Clear();
        var r = Open(_size);
        _slot = new Rect2(r.Position.X + 4f, 0f, 40f, Row);
        _chev = _gear = default;
        if (_kind is not (NotchKind.Idle or NotchKind.Detail) || MiniNow) return;
        if (Column)
        {
            float cy = 6f, cx = r.Position.X + (r.Size.X - ColW) * _ax;
            foreach (var (id, h) in ColumnItems())
            {
                var rr = new Rect2(cx, cy, ColW, h);
                _items.Add(new Item(id, rr, true));
                if (id == "sapo") _slot = rr;
                cy += h;
            }
            bool gear = OnTop("ajustes"), chev = OnTop("flecha");
            if (gear) _gear = new Rect2(cx + (chev ? 5f : 19f), cy + 3f, 26f, 26f);
            if (chev) _chev = new Rect2(cx + (gear ? 33f : 19f), cy + 3f, 26f, 26f);
            return;
        }
        float left = r.Position.X + 12f, right = r.End.X - 10f;
        foreach (var id in TopLeft())
        {
            float w = TopWidth(id);
            if (w <= 0f) continue;
            if (left + w > right - Gap) break;
            PutTop(id, new Rect2(left, 0f, w, Row));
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
            PutTop(id, new Rect2(x, 0f, w, Row));
            x += w + Gap;
        }
    }

    void PutTop(string id, Rect2 r)
    {
        var box = new Rect2(r.GetCenter() - new Vector2(13f, 13f), new Vector2(26f, 26f));
        if (id == "ajustes") { _gear = box; return; }
        if (id == "flecha") { _chev = box; return; }
        _items.Add(new Item(id, r, true));
        if (id == "sapo") _slot = r.Grow(4f);
    }

    List<(string Id, float H)> ColumnItems()
    {
        var l = new List<(string, float)>();
        var ids = TopLeft();
        ids.AddRange(_der);
        float sum = 6f;
        foreach (var id in ids)
        {
            if (id is "ajustes" or "flecha" || TopWidth(id) <= 0f) continue;
            float h = id == "sapo" ? 40f : ColumnText(id, out _).Length > 0 ? 38f : 32f;
            if (sum + h > H - ColFoot - 4f) break;
            l.Add((id, h));
            sum += h;
        }
        return l;
    }

    string ColumnText(string id, out Color col)
    {
        col = Colors.White;
        var now = DateTime.Now;
        switch (id)
        {
            case "reloj": return (_h24 ? now.Hour.ToString("00") : (now.Hour % 12 == 0 ? 12 : now.Hour % 12).ToString()) + ":" + now.Minute.ToString("00");
            case "fecha": return now.Day + " " + Months[now.Month - 1];
            case "temporizador": return TimerOn ? Remaining() : "";
            case "cronometro": return WatchOn || _watch > TimeSpan.Zero ? WatchText() : "";
            case "sapo" or "sonido" or "animo" or "energia" or "hambre" or "musica": return "";
            case "red": return SysStats.Down < 1048576 ? SysStats.Down / 1024 + " K" : (SysStats.Down / 1048576.0).ToString("0.0") + " M";
        }
        return StatOf(id, out _, out var v, out col) ? v : "";
    }

    void PaintColumn(float a)
    {
        foreach (var it in _items)
        {
            var id = it.Id;
            var c = it.R.GetCenter();
            if (id == "sapo") { SlotIcon(c, a); continue; }
            Hit(it.R.Grow(-3f), () => TopClick(id), a, 9);
            var t = ColumnText(id, out var col);
            var at = t.Length > 0 ? new Vector2(c.X, it.R.Position.Y + 12.5f) : c;
            switch (id)
            {
                case "temporizador": TimerRing(at, 6.5f, a); break;
                case "sonido": Ico(_soundOn ? "volume-2" : "volume-x", at, 16f, new Color(_soundOn ? Colors.White : Soft, a)); break;
                case "cronometro": Ico("timer", at, 15f, new Color(WatchOn ? Red : Soft, a)); break;
                case "reloj" or "fecha": Ico(IconOf(id), at, 14f, new Color(Soft, a)); break;
                case "ia": Ico(IaWho, at, 15f, new Color(Brand(IaWho), a)); break;
                default: Icon(id, at, 7f, a); break;
            }
            if (t.Length == 0) continue;
            t = Fit(t, ColW - 8f, 11);
            Mid(c.X - Width(t, 11) * 0.5f, it.R.Position.Y + 28.5f, t, new Color(col, a), 11);
        }
        if (_gear.HasArea()) Hit(_gear, () => _event = NotchEvent.Prefs, a, 8);
        if (_gear.HasArea()) Ico("settings", _gear.GetCenter(), 15f, new Color(Soft, a));
        if (!_chev.HasArea()) return;
        Hit(_chev, () => Go(_page), a, 8);
        Ico(_ax < 0.5f ? "chevron-right" : "chevron-left", _chev.GetCenter(), 16f, new Color(Soft, a));
    }

    Vector2 Layout()
    {
        if (Column)
        {
            float sum = 6f + ColFoot;
            foreach (var (_, h) in ColumnItems()) sum += h;
            return new Vector2(ColW, sum);
        }
        switch (_kind)
        {
            case NotchKind.Idle: return MiniNow ? new Vector2(Mathf.Ceil(Width(MiniText(), 13) + MiniExtraW) + MiniLead + 24f, MiniH) : new Vector2(RestWidth(), Row);
            case NotchKind.Detail:
                {
                    float w = Mathf.Max(RestWidth(), 600f);
                    return new Vector2(w, Mathf.Min(H - 4f, PageTop + PageHeight(w - 28f) + 12f));
                }
            case NotchKind.Listening: return new Vector2(226, Row);
            case NotchKind.Thinking: return new Vector2(200, Row);
            case NotchKind.Dock: return new Vector2(210, Row);
            case NotchKind.Drop: return new Vector2(250, Row);
            case NotchKind.Alert: return new Vector2(380, 60);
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
        var s = BarSize + (Dot ? new Vector2(6f, 6f) : new Vector2(30f, 2f)) * _pre;
        float inset = Side ? 6f - _pre * 2f : 0f;
        return new Rect2(new Vector2((W - s.X) * _ax + inset * (1f - 2f * _ax), BarY - _pre * (Dot ? 2f : 1.5f)), s);
    }

    Rect2 Open(Vector2 size) => new(new Vector2((W - size.X) * _ax, 0f), size);

    Rect2 Shape(float e)
    {
        var a = BarRect();
        var b = Open(_size);
        return new Rect2(a.Position.Lerp(b.Position, e), a.Size.Lerp(b.Size, e));
    }

    static float Ease(float t) => 1f - Mathf.Pow(1f - Mathf.Clamp(t, 0f, 1f), 3f);

    void PollClick(Vector2 cur, Vector2 local, bool lmb)
    {
        bool live = _open > 0.9f && _alpha > 0.5f;
        if (lmb && !_prevLmb)
        {
            if (live && _in.Docked && _slot.HasPoint(local)) { _pressFrog = true; _pressAt = cur; }
            else if (live && GameTap(local)) { }
            else if (Shape(Mathf.Clamp(_open, 0f, 1f)).Grow(3f).HasPoint(local))
            {
                _pressNotch = true;
                _pending = !live || MiniNow ? null : _hot >= 0 && _hot < _hits.Count ? _hits[_hot].Act : !_chev.HasArea() && (!_detail || local.Y < Row) ? Flip : null;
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
                else _pending?.Invoke();
                _pending = null;
                _moving = false;
                _paintKey = 0;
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

    void Flip()
    {
        if (_detail) _detail = false;
        else Go(_page);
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
        var shape = Shape(Mathf.Clamp(_open, 0f, 1f));
        float cx = _origin.X + shape.GetCenter().X * _scale, top = _origin.Y + (shape.Position.Y + _oy) * _scale, bot = top + shape.Size.Y * _scale;
        bool low = (top + bot) * 0.5f > mon.Position.Y + mon.Size.Y * 0.5f;
        float grip = (_pegar ? 48f : 8f) * _scale;
        float ax = cx - half - mon.Position.X < grip ? 0f : mon.End.X - cx - half < grip ? 1f : 0.5f;
        if (ax != 0.5f) low = Upward((top + bot) * 0.5f / mon.Size.Y - (float)mon.Position.Y / mon.Size.Y, mon, true);
        cx = Mathf.Clamp(cx, mon.Position.X + half + 6f, mon.End.X - half - 6f);
        float edgeY = low ? Mathf.Min(bot, mon.End.Y) : Mathf.Max(top, mon.Position.Y);
        float snap = 48f * _scale, mid = mon.Position.X + mon.Size.X * 0.5f;
        if (Mathf.Abs(cx - mid) < snap) cx = mid;
        if (_pegar)
        {
            if (edgeY - mon.Position.Y < snap) edgeY = mon.Position.Y;
            if (mon.End.Y - edgeY < snap) edgeY = mon.End.Y;
        }
        if (ax != 0.5f) cx = ax < 0.5f ? mon.Position.X : mon.End.X;
        bool auto = cx == mid && edgeY == mon.Position.Y;
        JsonNode node = auto ? JsonValue.Create("auto") : new JsonObject
        {
            ["x"] = Math.Round((cx - mon.Position.X) / mon.Size.X, 4),
            ["y"] = Math.Round((edgeY - mon.Position.Y) / mon.Size.Y, 4),
        };
        Config.Set("notch_pos", node);
        _optT = 0f;
        _place = "";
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
        float y0 = _bottom ? Mathf.Max(0f, H - r.End.Y) : r.Position.Y, y1 = _bottom ? H : Mathf.Min(r.End.Y, H);
        var p = new Vector2(r.Position.X, y0) * _scale;
        var e = new Vector2(r.End.X, y1) * _scale;
        _w.MousePassthroughPolygon = new[] { p, new Vector2(e.X, p.Y), e, new Vector2(p.X, e.Y) };
    }

    void KeepOnTop()
    {
        if (!Win32.IsWindowVisible(_hwnd)) Win32.ShowWindow(_hwnd, Win32.SW_SHOWNOACTIVATE);
        if (Win32.GetWindowRect(_hwnd, out var at) && (at.Left != _origin.X || at.Top != _origin.Y)) MoveWindow();
        if (!Win32.OnTop(_hwnd))
        {
            Win32.Raise(_hwnd);
            return;
        }
        var p = Shape(Mathf.Clamp(_open, 0f, 1f)).GetCenter() * _scale;
        var hit = Win32.WindowFromPoint(new Win32.POINT { X = _origin.X + (int)p.X, Y = _origin.Y + (int)(p.Y + _oy * _scale) });
        if (hit == IntPtr.Zero || Win32.GetAncestor(hit, 2) == _hwnd) return;
        Win32.Raise(_hwnd);
    }

    void Paint()
    {
        _hits.Clear();
        if (!_shown) return;
        var basis = new Vector2(0f, _oy);
        _c.DrawSetTransform(basis);
        float e = _open;
        var r = Shape(e);
        float ec = Mathf.Clamp(e, 0f, 1f);
        bool floating = _moving || (_bottom ? _origin.Y + WinSize.Y < _mon.End.Y - 1 : _origin.Y > _mon.Position.Y + 1);
        float shut = Dot ? 9f : 3f, full = Mathf.Min(Mathf.Lerp(shut, 17f * _round, ec), Mathf.Min(r.Size.X, r.Size.Y) * 0.5f), flat = Mathf.Min(Mathf.Lerp(shut, 0f, ec), full);
        bool atL = !_moving && _ax < 0.5f, atR = !_moving && _ax > 0.5f, atT = !floating && !_bottom, atB = !floating && _bottom;
        var bar = _in.Docked ? new Color(_in.Body, 0.97f) : BarFill;
        if (_autoHide && !_in.Docked) bar.A *= Mathf.Lerp(0.22f, 1f, Mathf.Clamp(_pre + ec, 0f, 1f));
        if ((_in.Dragging || _moving) && _open < 0.5f) bar = bar.Lerp(Red, 0.5f + 0.5f * Mathf.Sin(_time * 6f));
        _box.BgColor = bar.Lerp(Fill(1f), Mathf.Clamp(e * 1.6f, 0f, 1f));
        bool dock = _kind is NotchKind.Dock or NotchKind.Drop && e > 0.5f;
        bool edge = dock || _moving || _border && e > 0.5f;
        _box.BorderColor = edge ? new Color(Red, dock || _moving ? 0.9f : 0.55f) : new Color(0f, 0f, 0f, 0f);
        _box.SetBorderWidthAll(edge ? (dock ? 2 : 1) : 0);
        if (atB) _box.BorderWidthBottom = 0;
        if (atT) _box.BorderWidthTop = 0;
        if (atL) _box.BorderWidthLeft = 0;
        if (atR) _box.BorderWidthRight = 0;
        _box.CornerRadiusTopLeft = Mathf.RoundToInt(atT || atL ? flat : full);
        _box.CornerRadiusTopRight = Mathf.RoundToInt(atT || atR ? flat : full);
        _box.CornerRadiusBottomLeft = Mathf.RoundToInt(atB || atL ? flat : full);
        _box.CornerRadiusBottomRight = Mathf.RoundToInt(atB || atR ? flat : full);
        if (ec < 0.5f)
        {
            _mini.SetCornerRadiusAll(Mathf.RoundToInt(full + 1.5f));
            _mini.BgColor = new Color(0f, 0f, 0f, 0.55f * bar.A * (1f - ec * 2f));
            _c.DrawStyleBox(_mini, r.Grow(1.5f));
            _mini.SetCornerRadiusAll(7);
        }
        _c.DrawStyleBox(_box, r);
        if (e < 0.6f) return;
        float a = _alpha * Mathf.Clamp((e - 0.75f) / 0.25f, 0f, 1f) * Mathf.Clamp(1f - (_size - _target).Length() / 90f, 0f, 1f);
        if (a <= 0.01f) return;
        var o = Open(_size);
        var c = new Vector2(o.Position.X + 24f, Row * 0.5f);
        _rise = basis + new Vector2(0f, (1f - Ease(_alpha)) * 6f);
        _c.DrawSetTransform(_rise);
        switch (_kind)
        {
            case NotchKind.Idle: if (MiniNow) PaintMini(o, a); else if (Column) PaintColumn(a); else PaintTop(a); break;
            case NotchKind.Detail: PaintTop(a); PaintPanel(o, a); break;
            case NotchKind.Alert: PaintAlert(o, a); break;
            case NotchKind.Listening: PaintListening(o, c, a); break;
            case NotchKind.Thinking: PaintThinking(o, c, a); break;
            case NotchKind.Dock: PaintDock(o, c, a); break;
            case NotchKind.Drop: PaintDrop(c, a); break;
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
        else Status(c, a);
    }

    void PaintTop(float a)
    {
        const float cy = Row * 0.5f;
        var now = DateTime.Now;
        foreach (var it in _items)
        {
            if (!it.Top) continue;
            float x = it.R.Position.X;
            var id = it.Id;
            if (id != "sapo") Hit(new Rect2(it.R.Position.X - 6f, 6f, it.R.Size.X + 12f, Row - 12f), () => TopClick(id), a, 8);
            switch (it.Id)
            {
                case "sapo": SlotIcon(it.R.GetCenter(), a); break;
                case "fecha": Mid(x, cy, DateText(now), new Color(Soft, a), 12, true); break;
                case "reloj": Mid(x, cy, Clock(now), new Color(Colors.White, a), 13); break;
                case "temporizador":
                    TimerRing(new Vector2(x + 6.5f, cy), 6f, a);
                    if (TimerOn) Mid(x + 19f, cy, Remaining(), new Color(Colors.White, a), 13);
                    break;
                case "sonido": Ico(_soundOn ? "volume-2" : "volume-x", new Vector2(x + 7.5f, cy), 15f, new Color(_soundOn ? Colors.White : Soft, a)); break;
                case "animo" or "energia" or "hambre": Icon(it.Id, new Vector2(x + 7.5f, cy), 7.5f, a); break;
                case "cronometro":
                    Ico("timer", new Vector2(x + 6.5f, cy), 14f, new Color(WatchOn ? Red : Soft, a));
                    if (WatchOn || _watch > TimeSpan.Zero) Mid(x + 19f, cy, WatchText(), new Color(Colors.White, a), 13);
                    break;
                case "ia": PaintIaTop(x, cy, a); break;
                default:
                    if (!StatOf(it.Id, out _, out var val, out var col)) break;
                    Icon(it.Id, new Vector2(x + 6.5f, cy), 6.5f, a);
                    Mid(x + 18f, cy, val, new Color(col, a), 12);
                    break;
            }
        }
        if (_gear.HasArea()) Hit(_gear, () => _event = NotchEvent.Prefs, a, 8);
        if (_gear.HasArea()) Ico("settings", _gear.GetCenter(), 16f, new Color(Soft, a));
        if (!_chev.HasArea()) return;
        Hit(_chev, Flip, a, 8);
        Ico(_detail ? "chevron-up" : "chevron-down", _chev.GetCenter(), 17f, new Color(Soft, a));
    }

    Color OnAccent => Red.Luminance > 0.4f ? new Color("10160e") : Colors.White;
    static readonly Color Soft = new("a1a1aa");

    void Round(Rect2 r, int rad, Color c)
    {
        _mini.SetCornerRadiusAll(rad);
        _mini.BgColor = c;
        _c.DrawStyleBox(_mini, r);
        _mini.SetCornerRadiusAll(7);
    }

    public static string Cut(string s, int n) => s[..(n > 0 && char.IsHighSurrogate(s[n - 1]) ? n - 1 : n)];

    readonly Dictionary<(string, float, int), string> _fits = new();

    string Fit(string s, float w, int size)
    {
        if (string.IsNullOrEmpty(s)) return "";
        if (_fits.TryGetValue((s, w, size), out var hit)) return hit;
        var t = s;
        if (Width(t, size) > w)
        {
            while (t.Length > 1 && Width(t + "…", size) > w) t = Cut(t, t.Length - 1);
            t = t.TrimEnd() + "…";
        }
        if (_fits.Count > 200) _fits.Clear();
        return _fits[(s, w, size)] = t;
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

    static Vector2[] AppleShape(Vector2 c, float s)
    {
        var p = new Vector2[32];
        for (int i = 0; i < p.Length; i++)
        {
            float t = Mathf.Tau * i / p.Length, x = Mathf.Sin(t), y = -Mathf.Cos(t);
            float dip = Mathf.Exp(-x * x * 12f) * (y < 0f ? 0.26f : -0.1f);
            p[i] = c + new Vector2(x * (0.88f - 0.1f * Mathf.Max(0f, y)), y * 0.8f + dip + 0.2f) * s;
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
        switch (id)
        {
            case "energia": Liquid(new[] { Place(BoltShape, c, s) }, c, s, _in.Energy, _in.Energy < 0.25f ? Warn : Bolt, a); break;
            case "animo":
                Liquid(new[] { HeartShape(c, s) }, c, s, _in.Mood, _in.Mood < 0.25f ? Warn : Love, a);
                break;
            case "hambre":
                Fill(Leaning(c + new Vector2(s * 0.28f, -s * 0.84f), s * 0.3f, s * 0.14f, -0.7f), new Color(_in.Hunger > 0.7f ? Warn : Tummy, a), 1f);
                Liquid(new[] { AppleShape(c, s) }, c, s, 1f - _in.Hunger, _in.Hunger > 0.7f ? Warn : Tummy, a);
                break;
            case "bateria":
                {
                    var col = SysStats.Charging ? Tummy : SysStats.Battery is >= 0 and < 20 ? Warn : Soft;
                    Ico(SysStats.Charging ? "battery-charging" : "battery", c, s * 2.3f, new Color(col, a));
                    break;
                }
            case "clima": Ico(NotchData.Sky?.Icon ?? "cloud", c, s * 2.2f, new Color(SkyColor(NotchData.Sky?.Icon), a)); break;
            case "musica": Cover(new Rect2(c - Vector2.One * s * 1.25f, Vector2.One * s * 2.5f), a); break;
            case "claude" or "codex": Ico(id, c, s * 2.1f, new Color(Brand(id), a)); break;
            default: Ico(IconOf(id), c, s * 2.1f, line); break;
        }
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

    void FrogIn(Rect2 box, float a, float most = 1.2f)
    {
        var b = WearBox(_in.Wear);
        float k = Mathf.Min(most, Mathf.Min(box.Size.X / b.Size.X, box.Size.Y / b.Size.Y));
        var at = new Vector2(box.GetCenter().X - b.GetCenter().X * k, box.End.Y - (box.Size.Y - b.Size.Y * k) * 0.5f - b.End.Y * k);
        _c.DrawSetTransform(_rise + at, 0f, Vector2.One * k);
        MiniFrog(Vector2.Zero, a);
        _c.DrawSetTransform(_rise);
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
        Mid(x0, Row * 0.5f, "Escuchando", new Color(Ear, a), 13);
        float wx = x0 + Width("Escuchando", 13) + 10f;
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
        Ico("arrow-down", c + new Vector2(0f, Mathf.Sin(_time * 6f) * 2f), 18f, new Color(Red, a));
        Mid(c.X + 20f, Row * 0.5f, "Soltar para acoplar", new Color(Colors.White, a), 13);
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
                while (second.Length > 1 && Width(second + "…", 13) > w) second = Cut(second, second.Length - 1);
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
    float _hermesT, _alertT;
    string _hermesText = "";

    void SetupNotch()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
        {
            if (a == "--notch-demo") _notchDemo = true;
            if (a.StartsWith("--notch-shot=")) { _notchDemo = true; _notchShot = a[13..]; }
        }
        _notch = new Notch(this) { Out = Send, Dropped = f => { if (f.Length > 0) Eat(f[0]); } };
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
        _hermesText = t.Length > 120 ? Notch.Cut(t, 120) : t;
        _hermesT = 8f;
    }

    void NotchAlert(JsonElement root)
    {
        string S(string k) => root.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        var kind = S("kind");
        if (_notch == null || kind != "reminder" && (_calm || !Config.GetBool("notch_emergentes", true))) return;
        _notch.SetAlert(kind, S("app"), S("title"), S("text"));
        _alertT = kind == "reminder" ? 12f : 6f;
        if (kind == "reminder") Croak("feliz");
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
        _alertT = Mathf.Max(0f, _alertT - dt);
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
            Calm = _calm,
            Game = _desk.GameRunning,
            Body = Skin,
            Outline = Ink,
            Wear = _acc.Id,
            WearColor = _acc.Accent,
        };
        bool say = _bubble.Length > 0 && _bubbleT < _bubbleLife;
        if (dragging && _notch.DockZone(_cursor)) input.Kind = NotchKind.Dock;
        else if (!dragging && _notch.FileOver(_cursor, dt)) input.Kind = NotchKind.Drop;
        else if (_listening) input.Kind = NotchKind.Listening;
        else if (_speaking) { input.Kind = NotchKind.Speaking; input.Text = _bubble; }
        else if (_thinking) input.Kind = NotchKind.Thinking;
        else if (say) { input.Kind = NotchKind.Say; input.Text = _bubble; }
        else if (_alertT > 0f) input.Kind = NotchKind.Alert;
        else if (_hermesT > 0f) { input.Kind = NotchKind.Hermes; input.Text = _hermesText; }
        if (_notchDemo) DemoNotch(ref input);
        _notch.Update(dt, input, _desk, _userHidden);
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
                Say(_notch.DoneText);
                break;
            case NotchEvent.Chat: RunMenu("talk"); break;
            case NotchEvent.Calm: _calm = !_calm; break;
            case NotchEvent.Feed: AskFood(); break;
            case NotchEvent.AlertDone: _alertT = 0f; break;
            case NotchEvent.Game:
                if (_notch.Caught > 0) _pet?.Feed(Mathf.Min(0.35f, _notch.Caught * 0.015f));
                _boredom = 0f;
                _happy = 1.6f;
                _croakCd = 0f;
                Croak(_notch.Caught > 0 ? "feliz" : "plop");
                break;
        }
    }

    int _demoStep = -1, _shotStep = -1;
    string _notchShot;

    void DemoNotch(ref NotchInput input)
    {
        var steps = Notch.DemoSteps;
        int step = (int)(_time / 2f) % steps.Length;
        if (step != _demoStep)
        {
            if (_demoStep < 0) NotchData.Demo();
            _notch.DemoStep(steps[step]);
        }
        input.Kind = Enum.TryParse<NotchKind>(steps[step], out var dk) ? dk : NotchKind.Idle;
        _notch.Peek = !Enum.TryParse<NotchKind>(steps[step], out _);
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
            _notch.Shot($"{_notchShot}_{step:00}_{steps[step]}.png");
        }
        input.Level = 0.5f + 0.5f * Mathf.Sin(_time * 11f) * Mathf.Sin(_time * 3.7f);
        if (step != _demoStep)
        {
            _demoStep = step;
            GD.Print($"notch demo: {steps[step]}");
        }
    }
}
