using System;
using System.Collections.Generic;
using Godot;

namespace Sapo;

public enum FoodKind { Mosca, Fresa, Manzana, Galleta, Sushi }

public static class FoodArt
{
    static readonly Color Ink = new("15110f");

    public static float Value(FoodKind k) => k switch { FoodKind.Mosca => 0.16f, FoodKind.Fresa => 0.18f, FoodKind.Galleta => 0.22f, FoodKind.Manzana => 0.26f, _ => 0.32f };

    static Vector2[] Oval(Vector2 c, float rx, float ry, float rot = 0f, int n = 28)
    {
        var p = new Vector2[n];
        for (int i = 0; i < n; i++)
        {
            float a = Mathf.Tau * i / n;
            p[i] = c + new Vector2(Mathf.Cos(a) * rx, Mathf.Sin(a) * ry).Rotated(rot);
        }
        return p;
    }

    static Vector2[] Smooth(params Vector2[] k)
    {
        const int n = 8;
        var p = new Vector2[k.Length * n];
        for (int i = 0; i < k.Length; i++)
        {
            Vector2 a = k[(i + k.Length - 1) % k.Length], b = k[i], c = k[(i + 1) % k.Length], d = k[(i + 2) % k.Length];
            for (int j = 0; j < n; j++) p[i * n + j] = b.CubicInterpolate(c, a, d, j / (float)n);
        }
        return p;
    }

    static void Solid(CanvasItem ci, Vector2[] p, Color fill, Color edge, float w)
    {
        ci.DrawColoredPolygon(p, fill);
        var loop = new Vector2[p.Length + 1];
        p.CopyTo(loop, 0);
        loop[^1] = p[0];
        ci.DrawPolyline(loop, edge, w, true);
    }

    static Color Edge(Color c) => Color.FromHsv(c.H, Mathf.Min(1f, c.S * 1.15f), c.V * 0.55f);

    static void Dot(CanvasItem ci, Vector2 c, float r, Color col) => ci.DrawCircle(c, r, col, true, -1f, true);

    public static void Draw(CanvasItem ci, FoodKind k, Vector2 at, float s, float time, float alpha = 1f)
    {
        ci.DrawSetTransform(at, 0f, new Vector2(s, s));
        float lw = 1.6f / s;
        Color A(string hex) => new(new Color(hex), alpha);
        void Body(Vector2[] p, string hex)
        {
            var c = new Color(hex);
            Solid(ci, p, new Color(c, alpha), new Color(Edge(c), alpha), lw * 1.4f);
        }
        switch (k)
        {
            case FoodKind.Mosca:
                float flap = 0.35f + 0.3f * Mathf.Sin(time * 70f);
                foreach (int side in new[] { -1, 1 })
                    Solid(ci, Oval(new Vector2(side * 0.42f, -0.42f), 0.46f, 0.24f, side * (-0.5f - flap)), new Color(0.86f, 0.93f, 1f, 0.72f * alpha), new Color(0.35f, 0.42f, 0.5f, 0.8f * alpha), lw);
                Body(Oval(new Vector2(0f, 0.12f), 0.34f, 0.44f), "3b4048");
                ci.DrawArc(new Vector2(0f, 0.05f), 0.3f, 0.2f * Mathf.Pi, 0.8f * Mathf.Pi, 12, A("6d7682"), lw * 1.6f, true);
                Body(Oval(new Vector2(0f, -0.34f), 0.27f, 0.22f), "2b2f36");
                Dot(ci, new Vector2(-0.16f, -0.38f), 0.14f, A("c8402f"));
                Dot(ci, new Vector2(0.16f, -0.38f), 0.14f, A("c8402f"));
                Dot(ci, new Vector2(-0.12f, -0.43f), 0.045f, new Color(1f, 1f, 1f, 0.85f * alpha));
                Dot(ci, new Vector2(0.2f, -0.43f), 0.045f, new Color(1f, 1f, 1f, 0.85f * alpha));
                break;
            case FoodKind.Fresa:
                Body(Smooth(new(0f, -0.52f), new(0.55f, -0.5f), new(0.72f, -0.05f), new(0.38f, 0.52f), new(0f, 0.82f), new(-0.38f, 0.52f), new(-0.72f, -0.05f), new(-0.55f, -0.5f)), "e0384a");
                foreach (var q in new Vector2[] { new(-0.36f, -0.12f), new(0f, -0.18f), new(0.36f, -0.12f), new(-0.2f, 0.18f), new(0.2f, 0.18f), new(0f, 0.48f) })
                    ci.DrawColoredPolygon(Oval(q, 0.045f, 0.075f, 0f, 10), A("ffd98a"));
                Body(Smooth(new(0f, -0.4f), new(-0.28f, -0.3f), new(-0.62f, -0.46f), new(-0.3f, -0.64f), new(0f, -0.72f), new(0.3f, -0.64f), new(0.62f, -0.46f), new(0.28f, -0.3f)), "4f9d4a");
                break;
            case FoodKind.Manzana:
                ci.DrawPolyline(new Vector2[] { new(0f, -0.4f), new(0.03f, -0.66f), new(0.14f, -0.86f) }, A("5b3a24"), 0.09f, true);
                Body(Smooth(new(0f, -0.42f), new(0.42f, -0.56f), new(0.76f, -0.2f), new(0.66f, 0.38f), new(0.3f, 0.76f), new(0f, 0.68f), new(-0.3f, 0.76f), new(-0.66f, 0.38f), new(-0.76f, -0.2f), new(-0.42f, -0.56f)), "d63a35");
                Body(Smooth(new(0.1f, -0.66f), new(0.32f, -0.92f), new(0.64f, -0.88f), new(0.44f, -0.62f)), "5fae4f");
                ci.DrawColoredPolygon(Oval(new(-0.38f, -0.16f), 0.1f, 0.2f, 0.35f, 16), new Color(1f, 1f, 1f, 0.5f * alpha));
                break;
            case FoodKind.Galleta:
                Body(Oval(Vector2.Zero, 0.76f, 0.74f), "d49a56");
                Dot(ci, new Vector2(-0.06f, -0.08f), 0.54f, new Color(1f, 0.86f, 0.62f, 0.22f * alpha));
                foreach (var q in new Vector2[] { new(-0.36f, -0.26f), new(0.18f, -0.42f), new(0.42f, 0.04f), new(-0.08f, 0.08f), new(-0.42f, 0.26f), new(0.16f, 0.44f) })
                    Dot(ci, q, 0.11f, A("4a2a1b"));
                break;
            default:
                Body(Smooth(new(-0.72f, 0.04f), new(-0.36f, -0.1f), new(0.36f, -0.1f), new(0.72f, 0.04f), new(0.74f, 0.42f), new(0.4f, 0.58f), new(-0.4f, 0.58f), new(-0.74f, 0.42f)), "f7f4ec");
                Body(Smooth(new(-0.86f, 0.12f), new(-0.6f, -0.32f), new(0f, -0.46f), new(0.6f, -0.32f), new(0.86f, 0.12f), new(0.4f, 0.02f), new(-0.4f, 0.02f)), "f58a5b");
                for (int i = -1; i <= 1; i++) ci.DrawPolyline(new Vector2[] { new(i * 0.36f - 0.08f, -0.32f), new(i * 0.36f + 0.06f, -0.04f) }, new Color(1f, 0.88f, 0.78f, 0.9f * alpha), 0.07f, true);
                ci.DrawColoredPolygon(new Vector2[] { new(-0.13f, -0.44f), new(0.13f, -0.44f), new(0.13f, 0.58f), new(-0.13f, 0.58f) }, A("23352c"));
                break;
        }
        ci.DrawSetTransform(Vector2.Zero, 0f, Vector2.One);
    }
}

public sealed class FoodView
{
    readonly Window _w;
    readonly Control _c;
    readonly IntPtr _hwnd;
    float _u, _fall, _vel, _age, _squash, _squashV, _seed;
    Vector2I _origin;
    Vector2 _size;
    bool _still;

    public FoodKind Kind { get; private set; }
    public bool Active { get; private set; }
    public bool Landed { get; private set; }
    public float Age => _age;
    public Rect2I Monitor { get; private set; }
    public Vector2 Pos => _origin + Local;
    bool Flies => Kind == FoodKind.Mosca;
    float Ground => _size.Y - _u * 1.15f;

    Vector2 Local => Flies
        ? new Vector2(_size.X * 0.5f + Mathf.Sin(_age * 1.3f + _seed) * _u * 1.1f, _size.Y * 0.5f + Mathf.Sin(_age * 2.1f + _seed * 2f) * _u * 0.7f + _fall)
        : new Vector2(_size.X * 0.5f, Ground + _fall);

    public FoodView(Node parent)
    {
        parent.GetTree().Root.GuiEmbedSubwindows = false;
        _w = new Window { Title = "Sapo comida", Borderless = true, Transparent = true, TransparentBg = true, AlwaysOnTop = true, Unfocusable = true, Unresizable = true, Size = new Vector2I(160, 320), Position = new Vector2I(-16000, -16000), Visible = false };
        _c = new Control { Size = new Vector2(160, 320), MouseFilter = Control.MouseFilterEnum.Ignore };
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
    }

    public void Place(FoodKind kind, Vector2 at, float unit, Rect2I monitor, float seed)
    {
        Kind = kind;
        Monitor = monitor;
        _u = unit;
        _seed = seed;
        _age = 0f;
        _vel = _squash = _squashV = 0f;
        Landed = false;
        Active = true;
        _still = false;
        _size = Flies ? new Vector2(unit * 6f, unit * 5f) : new Vector2(unit * 3f, unit * 9f);
        var wi = new Vector2I(Mathf.CeilToInt(_size.X), Mathf.CeilToInt(_size.Y));
        _size = wi;
        _fall = Flies ? -unit * 1.6f : -(_size.Y - unit * 2.4f);
        _origin = Flies ? (Vector2I)(at - _size * 0.5f).Round() : (Vector2I)new Vector2(at.X - _size.X * 0.5f, at.Y - _size.Y).Round();
        _w.Size = wi;
        _c.Size = _size;
        _w.MousePassthroughPolygon = Box(new Rect2(Vector2.Zero, _size));
        _c.QueueRedraw();
        Win32.SetWindowPos(_hwnd, Win32.HWND_TOPMOST, _origin.X, _origin.Y, wi.X, wi.Y, Win32.SWP_NOACTIVATE | Win32.SWP_NOOWNERZORDER | Win32.SWP_FRAMECHANGED);
        Win32.ShowWindow(_hwnd, Win32.SW_SHOWNOACTIVATE);
    }

    static Vector2[] Box(Rect2 r) => new[] { r.Position, new Vector2(r.End.X, r.Position.Y), r.End, new Vector2(r.Position.X, r.End.Y) };

    public void Hide()
    {
        if (!Active) return;
        Active = false;
        Win32.ShowWindow(_hwnd, Win32.SW_HIDE);
    }

    public bool Hit(Vector2 screen) => Active && screen.DistanceTo(Pos) < _u * 1.2f;

    public void Step(float dt)
    {
        if (!Active) return;
        _age += dt;
        if (Flies)
        {
            _fall = Mathf.Lerp(_fall, 0f, 1f - Mathf.Exp(-dt * 4f));
            Landed = _age > 0.6f;
            _c.QueueRedraw();
            return;
        }
        if (!Landed || _fall < 0f || Mathf.Abs(_vel) > 1f)
        {
            _vel += _u * 95f * dt;
            _fall += _vel * dt;
            if (_fall >= 0f)
            {
                _fall = 0f;
                _squashV += Mathf.Min(_vel / (_u * 26f), 1f) * 5f;
                _vel = _vel > _u * 9f ? -_vel * 0.32f : 0f;
                Landed = true;
            }
        }
        _squashV += (-420f * _squash - 22f * _squashV) * Mathf.Min(dt, 1f / 60f);
        _squash += _squashV * Mathf.Min(dt, 1f / 60f);
        bool still = Landed && _vel == 0f && _fall == 0f && Mathf.Abs(_squash) < 0.004f && Mathf.Abs(_squashV) < 0.05f;
        if (still && !_still) _w.MousePassthroughPolygon = Box(new Rect2(0f, _size.Y - _u * 2.5f, _size.X, _u * 2.5f));
        if (!still || !_still) _c.QueueRedraw();
        _still = still;
    }

    public bool Moving => Active && (Flies || !_still);

    void Paint()
    {
        if (!Active) return;
        var p = Local;
        if (!Flies)
        {
            float k = Mathf.Clamp(1f + _fall / (_u * 7f), 0.25f, 1f);
            _c.DrawSetTransform(new Vector2(p.X, _size.Y - _u * 0.28f), 0f, new Vector2(1f, 0.2f));
            for (int i = 0; i < 6; i++) _c.DrawCircle(Vector2.Zero, _u * (1f - i * 0.12f) * k, new Color(0f, 0f, 0f, 0.045f * k), true, -1f, true);
            _c.DrawSetTransform(Vector2.Zero, 0f, Vector2.One);
        }
        float pop = Mathf.Min(1f, 0.7f + _age * 2.4f);
        FoodArt.Draw(_c, Kind, p + new Vector2(0f, _squash * _u * 0.5f), _u * pop * (1f - _squash * 0.12f), _age, Mathf.Min(1f, _age * 6f));
    }
}

public partial class Frog
{
    FoodView _food;
    FoodKind _bite;
    float _biteValue = 0.35f, _foodIn = 45f, _huntT, _huntWait, _foodArg = -1f;
    bool _foodAsk, _foodForced, _foodCarry, _foodLmb;

    bool FoodSeen => _food is { Active: true } && !_foodCarry;
    bool FoodNear => FoodSeen && _food.Monitor.HasPoint((Vector2I)_pos.Round());
    float FoodAt => Config.GetString("food", "normal") switch { "apagada" => 2f, "poca" => 0.72f, "mucha" => 0.22f, _ => 0.45f };
    float Starving => _pet == null ? 0f : Mathf.SmoothStep(0.4f, 0.95f, _pet.Hunger);

    void ParseFoodArg(string a)
    {
        if (a.StartsWith("--feed=") && float.TryParse(a[7..], System.Globalization.CultureInfo.InvariantCulture, out var t)) _foodArg = t;
        if (a.StartsWith("--treat=") && Enum.TryParse<FoodKind>(a[8..], true, out var kind)) (_treatArg, _treatIn) = (kind, 5f);
    }

    void AskFood()
    {
        if (_docked)
        {
            Swallow(FoodKind.Fresa);
            return;
        }
        _napTimer = 0f;
        _calm = false;
        _foodAsk = true;
    }

    MonitorArea? PickFoodArea()
    {
        var here = _desk.AreaAt(_pos);
        var open = _desk.Areas.FindAll(a => _desk.Allowed(a) && !_desk.FullscreenOn(a.Monitor));
        if (open.Count == 0) return null;
        bool free = open.Contains(here);
        var pick = Config.GetNode("food_monitor")?.ToString() ?? "auto";
        if (int.TryParse(pick, out int at) && at >= 0 && at < _desk.Areas.Count)
        {
            var chosen = _desk.Areas[at];
            return open.Contains(chosen) ? chosen : _desk.Allowed(chosen) ? null : free ? here : null;
        }
        switch (pick)
        {
            case "principal": { int i = open.FindIndex(a => a.Primary); return i >= 0 ? open[i] : free ? here : null; }
            case "arriba":
                open.Sort((a, b) => a.Monitor.Position.Y.CompareTo(b.Monitor.Position.Y));
                return open[0];
            case "sapo": return free ? here : null;
        }
        return free && _rng.Randf() < 0.4f ? here : open[_rng.RandiRange(0, open.Count - 1)];
    }

    bool SpawnFood(MonitorArea? where = null)
    {
        if ((where ?? PickFoodArea()) is not { } area) return false;
        _food ??= new FoodView(this);
        float unit = Mathf.Max(15f, R * 0.5f);
        var w = area.Work;
        var kind = (FoodKind)_rng.RandiRange(0, 4);
        bool here = area.Monitor.HasPoint((Vector2I)_pos.Round());
        float x;
        if (here)
        {
            float side = _rng.Randf() < 0.5f ? -1f : 1f, far = _rng.RandfRange(R * 5f, R * 14f);
            x = _pos.X + side * far;
            if (x < w.Position.X + unit * 4f || x > w.End.X - unit * 4f) x = _pos.X - side * far;
        }
        else x = _rng.RandfRange(w.Position.X + w.Size.X * 0.15f, w.End.X - w.Size.X * 0.15f);
        x = Mathf.Clamp(x, w.Position.X + unit * 4f, w.End.X - unit * 4f);
        float floor = w.End.Y;
        if (here && _platform is { } p && x > p.X0 + unit * 2f && x < p.X1 - unit * 2f) floor = p.Y;
        float y = kind == FoodKind.Mosca ? (here ? Mathf.Clamp(_pos.Y - R * 1.5f, w.Position.Y + unit * 5f, w.End.Y - unit * 5f) : w.End.Y - R * 4f) : floor;
        _food.Place(kind, new Vector2(x, y), unit, area.Monitor, _rng.Randf() * 6f);
        _huntT = 0f;
        _huntWait = _rng.RandfRange(0.7f, 1.2f);
        _napTimer = 0f;
        _foodCarry = false;
        if (here && _state == State.Idle) _hop.Vel += R * 3f;
        return true;
    }

    void DropFood(float next)
    {
        _food?.Hide();
        _foodCarry = false;
        _foodForced = false;
        _foodIn = next;
    }

    float NextFood() => _pet is { Hungry: true } ? _rng.RandfRange(50f, 120f) : _rng.RandfRange(180f, 420f);

    void UpdateFood(float dt)
    {
        if (_foodArg >= 0f && (_foodArg -= dt) <= 0f) { _foodArg = -1f; _foodAsk = true; }
        bool blocked = _hidden || _docked || _userHidden || _desk.GameRunning;
        if (blocked || FoodSeen && _desk.FullscreenOn(_food.Monitor))
        {
            if (_food is { Active: true } || _foodCarry) DropFood(60f);
            _foodAsk = false;
            return;
        }
        bool lmb = Win32.KeyDown(0x01);
        if (_food is not { Active: true })
        {
            if (_foodCarry) return;
            _foodIn -= dt;
            bool due = _foodIn <= 0f && !_calm && _eatT < 0f && _pet.Hunger >= FoodAt;
            if ((_foodAsk || due) && !lmb && _state != State.Held)
            {
                _foodForced = _foodAsk;
                _foodAsk = false;
                if (!SpawnFood()) _foodIn = 30f;
            }
            _foodLmb = lmb;
            return;
        }
        _foodAsk = false;
        _food.Step(dt);
        if (lmb && !_foodLmb && _food.Hit(_cursor))
        {
            _foodForced = true;
            _huntWait = 0f;
            _napTimer = 0f;
            _calm = false;
        }
        _foodLmb = lmb;
        if (_food.Age > 480f) { DropFood(NextFood()); return; }
        Hunt(dt, lmb);
    }

    void Hunt(float dt, bool lmb)
    {
        if (_state != State.Idle || _eatT >= 0f || _menuOpen || _chatOpen || _listening || _speaking || !_food.Landed) return;
        _huntT += dt;
        _jumpTimer = Mathf.Max(_jumpTimer, 1.5f);
        _actionTimer = Mathf.Max(_actionTimer, 1.5f);
        if (_huntWait > 0f) { _huntWait -= dt; return; }
        var f = _food.Pos;
        if (!FoodNear)
        {
            var goal = _desk.Areas.Find(a => a.Monitor == _food.Monitor);
            _huntWait = 0.6f;
            if (_huntT > 14f || !HopMonitor(goal.Work))
                if (!lmb) SpawnFood(_desk.AreaAt(_pos));
            return;
        }
        float reach = R * (4.5f + Mathf.Clamp((_huntT - 6f) * 0.6f, 0f, 9f));
        if (f.DistanceTo(Mouth()) <= reach)
        {
            _walkT = 0f;
            StartTongue(Grab.Food, f, IntPtr.Zero);
            return;
        }
        if (_huntT > 28f && !lmb) { SpawnFood(_desk.AreaAt(_pos)); return; }
        if (_walkT > 0f) return;
        float dx = f.X - _pos.X, stop = f.X - Mathf.Sign(dx) * R * 3.2f;
        if (_platform is { } p && Mathf.Abs(dx) < R * 11f && f.Y > p.Y - R * 5f && f.Y < p.Y + 4f && f.X > p.X0 && f.X < p.X1)
        {
            _walkDir = Mathf.Sign(dx);
            _walkSpeed = R * 3f;
            _walkT = Mathf.Max(0.2f, Mathf.Abs(stop - _pos.X) / _walkSpeed);
            return;
        }
        _huntWait = 0.25f;
        JumpTo(_desk.Floor(_desk.AreaAt(f)), stop, 0.25f);
    }

    void Swallow(FoodKind kind)
    {
        _bite = kind;
        _biteValue = FoodArt.Value(kind);
        _treat = kind;
        _eatT = 0.35f;
        _napTimer = 0f;
        _boredom = Mathf.Max(0f, _boredom - 0.2f);
        _croakCd = 0f;
        Croak("plop");
        DropFood(NextFood());
    }

    FoodKind? _treat;
    float _hotT, _shineT, _treatIn;
    FoodKind _treatArg;

    void Digest()
    {
        if (_treat is not { } kind) return;
        _treat = null;
        switch (kind)
        {
            case FoodKind.Mosca:
                _jumpTimer = 0f;
                _pet?.Boost(0.03f, 0f);
                break;
            case FoodKind.Fresa:
                _happy = 1.6f;
                _pet?.Boost(0f, 0.12f);
                break;
            case FoodKind.Manzana:
                _shineT = 1.8f;
                _pet?.Boost(0.15f, 0.02f);
                break;
            case FoodKind.Galleta:
                if (!_docked) StartDance();
                _pet?.Boost(0.05f, 0.06f);
                break;
            case FoodKind.Sushi:
                _hotT = 2.6f;
                _happy = 0f;
                _croakCd = 0f;
                Croak("sorpresa");
                break;
        }
    }

    void StepTreat(float dt)
    {
        if (_treatIn > 0f && (_treatIn -= dt) <= 0f) Swallow(_treatArg);
        bool hot = _hotT > 0f;
        _hotT = Mathf.Max(0f, _hotT - dt);
        _shineT = Mathf.Max(0f, _shineT - dt);
        if (hot && _hotT <= 0f) _happy = 1f;
    }

    IEnumerable<(Vector2 P, float S, float A)> Steam()
    {
        for (int i = 0; i < 6; i++)
        {
            float k = Mathf.PosMod(_time * 0.9f + i / 3f, 1f), side = i % 2 == 0 ? -1f : 1f;
            yield return (_pos - Origin + new Vector2(side * R * (1f + 0.7f * k), -R * (0.75f + 0.9f * k) - _hop.V), R * (0.1f + 0.16f * k), (1f - k) * Mathf.Min(1f, _hotT * 2f));
        }
    }

    void DrawTreat()
    {
        if (_hotT > 0f)
        {
            float glow = Mathf.Min(1f, _hotT);
            foreach (int side in new[] { -1, 1 }) DrawCircle(_pos - Origin + new Vector2(side * R * 0.62f, R * 0.02f - _hop.V), R * 0.2f, new Color(1f, 0.25f, 0.15f, 0.55f * glow), true, -1f, true);
            foreach (var (p, s, al) in Steam()) DrawCircle(p, s, new Color(1f, 1f, 1f, 0.75f * al), true, -1f, true);
        }
        if (_shineT <= 0f) return;
        for (int i = 0; i < 5; i++)
        {
            float k = 1f - _shineT / 1.8f, tw = Mathf.Abs(Mathf.Sin(k * 9f + i * 1.3f)) * Mathf.Min(1f, _shineT * 2f);
            var c = _pos - Origin + Vector2.Up.Rotated((i - 2) * 0.62f) * R * (1.55f + 0.25f * k);
            float s = R * 0.2f * tw;
            if (s < 1f) continue;
            var col = new Color(1f, 0.93f, 0.55f, tw);
            DrawColoredPolygon(new[] { c + new Vector2(0f, -s), c + new Vector2(s * 0.28f, -s * 0.28f), c + new Vector2(s, 0f), c + new Vector2(s * 0.28f, s * 0.28f), c + new Vector2(0f, s), c + new Vector2(-s * 0.28f, s * 0.28f), c + new Vector2(-s, 0f), c + new Vector2(-s * 0.28f, -s * 0.28f) }, col);
        }
    }

    void AddTreatRegion(List<Vector2> pts)
    {
        if (_hotT > 0f || _shineT > 0f) AddCircle(pts, _pos - Origin + new Vector2(0f, -R * 0.4f - _hop.V), R * 2.1f);
    }

    void DrawCarry()
    {
        if (_foodCarry && _tonguePhase >= 0) FoodArt.Draw(this, _bite, _tip - Origin, Mathf.Max(15f, R * 0.5f) * Mathf.Lerp(1f, 0.6f, _tonguePhase == 1 ? _tongueT : 0f), _time);
    }
}
