using System;
using System.Collections.Generic;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public partial class Frog
{
    enum Energy { Zen, Normal, Travieso }

    sealed class MenuItem
    {
        public string Id, Label;
        public Vector2 At;
        public Rect2 Disc, Tag;
        public float Hover;
    }

    static readonly float[] Sizes = { 0.8f, 1f, 1.25f };

    List<Accessory> _accs;
    Accessory _acc = Accessory.None;
    Energy _energy = Energy.Normal;
    int _sizeIdx = 1;
    float _baseR;
    bool _dropThrough, _prevRmb, _menuOpen;
    float _jumpTimer = 25f, _menuT, _menuIdle;
    readonly List<MenuItem> _menu = new();

    Color Skin => _tint;
    Color Ink => Palette.Outline;
    Color TongueColor => Palette.Tongue;
    Color MouthColor => Palette.Mouth;

    void LoadPrefs()
    {
        _accs = Accessory.LoadAll();
        var id = Config.GetString("accessory", "none");
        _acc = _accs.Find(s => s.Id == id) ?? _accs[0];
        _energy = Enum.TryParse<Energy>(Config.GetString("energy", "Normal"), out var e) ? e : Energy.Normal;
        _sizeIdx = Math.Clamp((int)Config.GetFloat("size", 1), 0, Sizes.Length - 1);
        ResetJumpTimer();
    }

    float SizeScale => Sizes[_sizeIdx];

    void ApplyConfig()
    {
        var oldSize = _sizeIdx;
        var oldEnergy = _energy;
        var id = Config.GetString("accessory", _acc.Id);
        _acc = _accs.Find(s => s.Id == id) ?? _acc;
        _energy = Enum.TryParse<Energy>(Config.GetString("energy", _energy.ToString()), out var e) ? e : _energy;
        _sizeIdx = Math.Clamp((int)Config.GetFloat("size", _sizeIdx), 0, Sizes.Length - 1);
        if (_sizeIdx != oldSize) ApplySize();
        if (_energy != oldEnergy) ResetJumpTimer();
        LoadSoundPrefs();
    }

    void ApplySize()
    {
        float foot = _pos.Y + (_jelly?.Bottom ?? 0f);
        R = _baseR * SizeScale;
        _jelly = new Jelly(R);
        if (_pos != Vector2.Zero) _pos.Y = foot - _jelly.Bottom;
    }

    void ResetJumpTimer()
    {
        var (a, b) = _energy switch
        {
            Energy.Zen => (60f, 180f),
            Energy.Normal => (20f, 60f),
            _ => (6f, 18f)
        };
        _jumpTimer = _rng.RandfRange(a, b);
    }

    bool Open(Vector2 p)
    {
        foreach (var a in _desk.Areas)
            if (_desk.Allowed(a) && a.Work.HasPoint((Vector2I)p.Round())) return true;
        return false;
    }

    bool HopMonitor(Rect2I? only = null)
    {
        if (_state != State.Idle) return false;
        var cur = _desk.AreaAt(_pos).Work;
        var opts = new List<(Rect2I w, int dir)>();
        foreach (var a in _desk.Areas)
        {
            if (!_desk.Allowed(a) || a.Work == cur || only is { } o && a.Work != o) continue;
            var w = a.Work;
            bool xo = w.Position.X < cur.End.X - R * 3 && w.End.X > cur.Position.X + R * 3;
            bool yo = w.Position.Y < cur.End.Y - R * 3 && w.End.Y > cur.Position.Y + R * 3;
            if (xo && Mathf.Abs(w.End.Y - cur.Position.Y) < 80) opts.Add((w, -1));
            else if (xo && Mathf.Abs(w.Position.Y - cur.End.Y) < 80) opts.Add((w, 1));
            else if (yo && (Mathf.Abs(w.Position.X - cur.End.X) < 80 || Mathf.Abs(w.End.X - cur.Position.X) < 80)) opts.Add((w, 0));
        }
        if (opts.Count == 0) return false;
        var (t, dir) = opts[_rng.RandiRange(0, opts.Count - 1)];
        float b = _jelly.Bottom;
        if (dir == 1)
        {
            _dropThrough = true;
            _jumpVel = new Vector2(_rng.RandfRange(-120f, 120f), -520f);
        }
        else if (dir == -1)
        {
            float lo = Mathf.Max(t.Position.X, cur.Position.X) + R * 2f, hi = Mathf.Min(t.End.X, cur.End.X) - R * 2f;
            if (lo > hi) lo = hi = (lo + hi) * 0.5f;
            float tx = Mathf.Clamp(_pos.X + _rng.RandfRange(-R * 6f, R * 6f), lo, hi);
            float apex = t.End.Y - b - R * 3f;
            float vy = -Mathf.Sqrt(2f * Gravity * Mathf.Max(R, _pos.Y - apex));
            float time = -vy / Gravity + Mathf.Sqrt(2f * R * 3f / Gravity);
            _jumpVel = new Vector2((tx - _pos.X) / time, vy);
        }
        else
        {
            float tx = t.Position.X > _pos.X ? t.Position.X + R * 4f : t.End.X - R * 4f;
            float ty = t.End.Y - b;
            float apex = Mathf.Min(_pos.Y, ty) - R * 3f;
            float vy = -Mathf.Sqrt(2f * Gravity * Mathf.Max(R, _pos.Y - apex));
            float time = -vy / Gravity + Mathf.Sqrt(2f * Mathf.Max(1f, ty - apex) / Gravity);
            _jumpVel = new Vector2(Mathf.Clamp((tx - _pos.X) / time, -2600f, 2600f), vy);
        }
        _state = State.Crouch;
        _crouchTimer = 0.28f;
        _jelly.Squash(R * 0.4f);
        return true;
    }

    void OpenMenu()
    {
        _menu.Clear();
        _menuOpen = true;
        _menuT = 0f;
        _menuIdle = 0f;
        Add("talk", "Hablarle");
        Add("cursor", _handOut ? "Detener" : "Cursor");
        Add("feed", "Comida");
        Add("prefs", "Ajustes");
        Add("quit", "Salir");
        LayoutMenu();
    }

    void Add(string id, string label) => _menu.Add(new MenuItem { Id = id, Label = label });

    float MenuUnit => _baseR / 36f;
    int MenuFont => Mathf.RoundToInt(13f * MenuUnit);

    void LayoutMenu()
    {
        var font = ThemeDB.FallbackFont;
        int fs = MenuFont;
        float u = MenuUnit, disc = 58f * u, tagH = 22f * u, extra = R - _baseR;
        var area = _desk.AreaAt(_pos).Work;
        float side = 150f * u + extra + disc * 0.5f + 8f * u;
        bool left = _pos.X - side < area.Position.X, right = _pos.X + side > area.End.X;
        float from = -162f, to = -18f, rx = 150f * u + extra, ry = 130f * u + extra;
        if (left != right)
        {
            (from, to) = left ? (-94f, -4f) : (-176f, -86f);
            rx = ry = 220f * u + extra;
        }
        bool below = _pos.Y - ry - disc < area.Position.Y;
        for (int i = 0; i < _menu.Count; i++)
        {
            float a = Mathf.DegToRad(Mathf.Lerp(from, to, i / (float)(_menu.Count - 1)));
            var at = _pos + new Vector2(Mathf.Cos(a) * rx, Mathf.Sin(a) * ry * (below ? -1f : 1f));
            at.X = Mathf.Clamp(at.X, area.Position.X + disc * 0.6f, area.End.X - disc * 0.6f);
            at.Y = Mathf.Clamp(at.Y, area.Position.Y + disc * 0.6f, area.End.Y - disc * 0.6f - tagH);
            float w = font.GetStringSize(_menu[i].Label, HorizontalAlignment.Left, -1, fs).X + 16f * u;
            _menu[i].At = at;
            _menu[i].Disc = new Rect2(at - Vector2.One * disc * 0.5f, Vector2.One * disc);
            _menu[i].Tag = new Rect2(at.X - w * 0.5f, at.Y + disc * 0.5f - 7f * u, w, tagH);
        }
    }

    static bool Hits(MenuItem it, Vector2 p) => it.Disc.GetCenter().DistanceTo(p) <= it.Disc.Size.X * 0.5f || it.Tag.HasPoint(p);

    void CloseMenu() => _menuOpen = false;

    void UpdateMenu(float dt)
    {
        if (!_menuOpen) return;
        _menuT += dt;
        bool any = false;
        foreach (var it in _menu)
        {
            bool h = Hits(it, _cursor);
            any |= h;
            it.Hover = Mathf.MoveToward(it.Hover, h ? 1f : 0f, dt / 0.12f);
        }
        _menuIdle = any ? 0f : _menuIdle + dt;
        if (_menuIdle > 7f) CloseMenu();
    }

    bool MenuClick(Vector2 c)
    {
        if (!_menuOpen) return false;
        if (_menuT < 0.25f) return true;
        foreach (var it in _menu)
        {
            if (!Hits(it, c)) continue;
            RunMenu(it.Id);
            return true;
        }
        CloseMenu();
        return OnFrog(c);
    }

    void RunMenu(string id)
    {
        CloseMenu();
        switch (id)
        {
            case "talk":
                _calm = false;
                OpenChat();
                break;
            case "cursor":
                CallCursor();
                break;
            case "feed":
                AskFood();
                break;
            case "prefs":
                RunTray("prefs");
                break;
            case "quit":
                GetTree().Quit();
                break;
        }
    }

    void CallCursor()
    {
        if (!_wsOpen)
        {
            Say("No tengo cerebro conectado para mover mi cursor.");
            return;
        }
        GD.Print(_handOut ? "cursor: detener" : "cursor: llamar");
        Send(new Dictionary<string, object> { ["type"] = "cursor" });
        if (!_handOut && !_voiceLinked && !_desk.GameRunning) OpenChat("¿Qué hago con mi cursor?");
    }

    void AddMenuRegion(List<Vector2> pts)
    {
        if (!_menuOpen) return;
        foreach (var it in _menu)
        {
            var r = it.Disc.Merge(it.Tag).Grow(8f);
            pts.Add(r.Position - Origin);
            pts.Add(new Vector2(r.End.X, r.Position.Y) - Origin);
            pts.Add(new Vector2(r.Position.X, r.End.Y) - Origin);
            pts.Add(r.End - Origin);
        }
    }

    void DrawMenu()
    {
        if (!_menuOpen) return;
        var font = ThemeDB.FallbackFont;
        int fs = MenuFont;
        float u = MenuUnit;
        for (int i = 0; i < _menu.Count; i++)
        {
            var it = _menu[i];
            float t = Mathf.Clamp((_menuT - i * 0.03f) / 0.2f, 0f, 1f);
            float e = 1f - (1f - t) * (1f - t) * (1f - t);
            if (e <= 0f) continue;
            float s = (0.6f + 0.4f * e) * (1f + it.Hover * 0.08f), rad = it.Disc.Size.X * 0.5f;
            var c = (_pos - Origin).Lerp(it.At - Origin, 0.35f + 0.65f * e);
            var (tint, art) = MenuArt.Get(it.Id, Mathf.CeilToInt(rad * 2.4f));
            DrawSetTransform(c, 0f, Vector2.One * s);
            DrawCircle(new Vector2(0f, 3f * u), rad, new Color(0f, 0f, 0f, 0.16f * e), true, -1f, true);
            DrawCircle(Vector2.Zero, rad, new Color(Ink, e), true, -1f, true);
            DrawCircle(Vector2.Zero, rad - 2.5f * u, new Color(tint.Lerp(Colors.White, 0.35f * (1f - it.Hover)), e), true, -1f, true);
            float lean = Mathf.Sin(it.Hover * Mathf.Pi) * 0.16f, size = rad * 1.42f;
            DrawSetTransform(c + new Vector2(0f, -4f * u * s), lean, Vector2.One * s);
            if (art != null) DrawTextureRect(art, new Rect2(-size * 0.5f, -size * 0.5f, size, size), false, new Color(1f, 1f, 1f, e));
            DrawSetTransform(Vector2.Zero);
            var tag = new Rect2(c + it.Tag.Position - it.At, it.Tag.Size);
            tag.Position += new Vector2(0f, rad * (s - 1f));
            var st = new StyleBoxFlat { BgColor = new Color(Colors.White.Lerp(Ink, it.Hover), e), BorderColor = new Color(Ink, e), AntiAliasing = true };
            st.SetBorderWidthAll(Mathf.Max(2, Mathf.RoundToInt(2f * u)));
            st.SetCornerRadiusAll((int)(tag.Size.Y * 0.5f));
            DrawStyleBox(st, tag);
            var tsz = font.GetStringSize(it.Label, HorizontalAlignment.Left, -1, fs);
            DrawString(font, tag.Position + new Vector2((tag.Size.X - tsz.X) * 0.5f, (tag.Size.Y + font.GetAscent(fs) - font.GetDescent(fs)) * 0.5f), it.Label, HorizontalAlignment.Left, -1, fs, new Color(Ink.Lerp(Colors.White, it.Hover), e));
        }
    }
}
