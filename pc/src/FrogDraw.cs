using System;
using System.Collections.Generic;
using Godot;

namespace Sapo;

public partial class Frog
{
    static readonly Color Heart = new("ff4d6d");

    float DanceBounce => Mathf.Abs(Mathf.Sin(_danceT * Mathf.Pi * 1.4f));

    Vector2 Mouth() => Origin + BaseXf() * MouthLocal();

    Transform2D BaseXf()
    {
        float breath = _state == State.Sleep ? Mathf.Sin(_time * 1.6f) * 0.035f : Grounded ? Mathf.Sin(_time * 1.9f) * 0.016f : 0f;
        float s = _stretch.V + breath;
        var scale = new Vector2(1f - s * 0.6f, 1f + s);
        float b = _jelly.Bottom;
        var foot = _pos - Origin + new Vector2(0, b - _hop.V);
        return new Transform2D(_tilt.V, scale, 0f, foot) * new Transform2D(0f, new Vector2(0, -b));
    }

    void Animate(float dt)
    {
        UpdateAnim(dt);
        bool posed = _state is State.Idle or State.Sleep;
        float st = posed ? _pose.Stretch : 0f;
        if (_state == State.Air) st = Mathf.Clamp(Mathf.Abs(_vel.Y) / 3200f, 0f, 0.16f);
        else if (_state == State.Held) st = Mathf.Clamp(_cursorVel.Length() / 5000f, 0f, 0.12f);
        else if (_state == State.Crouch) st = -0.16f;
        else if (_state == State.Dance) st = -0.08f + 0.16f * DanceBounce;
        _stretch.To(st, 170f, 11f, dt);
        _shade = Mathf.MoveToward(_shade, _state is State.Air or State.Held ? 0f : 1f, dt * 7f);

        float tl = Mathf.Sin(_time * 0.7f) * 0.02f + (posed ? _pose.Tilt : 0f);
        if (_state == State.Air) tl = Mathf.Clamp(_vel.X * 0.00018f, -0.35f, 0.35f);
        else if (_state == State.Held) tl = Mathf.Clamp(_cursorVel.X * 0.00015f, -0.4f, 0.4f);
        else if (_state == State.Dance) tl = Mathf.Sin(_danceT * Mathf.Pi * 0.7f) * 0.16f;
        _tilt.To(tl, 100f, 10f, dt);

        float hop = _state == State.Dance ? DanceBounce * R * 0.28f : posed ? _pose.Hop : 0f;
        if (Talking && Grounded) hop += _mouthOpen.V * R * 0.05f;
        _hop.To(hop, 400f, 30f, dt);

        _gazeTimer -= dt;
        var toCursor = Toward(_cursor);
        if (_tonguePhase >= 0) _gazeTarget = Toward(_tip);
        else if (_state == State.Air) _gazeTarget = new Vector2(Mathf.Sign(_vel.X) * 0.6f, _vel.Y > 0 ? 0.6f : -0.5f);
        else if (_handOut) _gazeTarget = Toward(_handAt);
        else if (_attentT > 0f) _gazeTarget = Vector2.Zero;
        else if (ReactGaze(dt)) { }
        else if (AnimGaze(out var ag)) _gazeTarget = ag;
        else if (_lookAroundTimer > 0f)
        {
            _lookAroundTimer -= dt;
            if (_gazeTimer <= 0f)
            {
                _gazeTimer = _rng.RandfRange(0.25f, 0.6f);
                _gazeTarget = RandomGaze();
            }
        }
        else if (_time - _lastCursorMove < 1.8f) _gazeTarget = toCursor;
        else if (_gazeTimer <= 0f)
        {
            _gazeTimer = _rng.RandfRange(0.8f, 2.6f);
            _gazeTarget = _rng.Randf() < 0.4f ? Vector2.Zero : _rng.Randf() < 0.3f ? toCursor : RandomGaze();
        }
        _gaze.To(_gazeTarget, 200f, 26f, dt);

        _blinkTimer -= dt;
        if (_blinkTimer <= 0f)
        {
            _blinkHold = 0.08f;
            _blinkTimer = _rng.Randf() < 0.2f ? 0.22f : _rng.RandfRange(1.8f, 5.5f);
        }
        _blinkHold -= dt;
        _attentT = Mathf.Max(0f, _attentT - dt);
        _eyeOpen.To(_blinkHold > 0f ? 0f : _attentT > 0f ? 1.1f : Mathf.Min(1f, _pose.Open), 1100f, 55f, dt);

        float mo = 0f, mr = 0f;
        if (_tonguePhase >= 0) { mo = 1f; mr = 1f; }
        else if (_state == State.Dance) mo = 0.35f + 0.45f * DanceBounce;
        else if (_happy > 0f) mo = 0.6f;
        else if (_state == State.Held) { mo = 0.35f + Mathf.Clamp(_cursorVel.Length() / 3000f, 0f, 0.5f); mr = 1f; }
        else if (_state == State.Air)
        {
            if (_vel.Y > 700f) { mo = 0.7f; mr = 1f; }
            else if (_vel.Y < -300f) mo = 0.45f;
        }
        if (_pose.Mouth is { } pm && _tonguePhase < 0 && posed) { mo = pm; mr = _pose.Round ?? 0f; }
        ReactMouth(ref mo, ref mr);
        float talk = TalkMouth(dt);
        if (Talking && _tonguePhase < 0) { mo = _speaking ? talk : ForcedTalk(); mr = 0f; }
        _mouthOpen.To(mo, 320f, 24f, dt);
        _mouthRound.To(mr, 320f, 24f, dt);

        StepParticles(_notes, dt, 1f);
    }

    Vector2 Toward(Vector2 screen)
    {
        var d = screen - _pos;
        return d.Normalized() * Mathf.Min(1f, d.Length() / (R * 4f));
    }

    Vector2 RandomGaze()
    {
        float a = _rng.RandfRange(0f, Mathf.Tau);
        return new Vector2(Mathf.Cos(a), Mathf.Sin(a) * 0.7f) * _rng.RandfRange(0.4f, 1f);
    }

    static void StepParticles(List<Particle> list, float dt, float drag)
    {
        for (int i = list.Count - 1; i >= 0; i--)
        {
            var p = list[i];
            p.T += dt;
            p.P += p.V * dt;
            p.V *= drag;
            if (p.T >= p.Life) list.RemoveAt(i);
        }
    }

    (Vector2 l, Vector2 r, float er) Eyes()
    {
        var (l, _) = EyeOnSphere(-1);
        var (r, _) = EyeOnSphere(1);
        return (l, r, R * 0.3f);
    }

    void UpdateRegion()
    {
        var xf = BaseXf();
        var pts = new List<Vector2>();
        foreach (var p in _jelly.Outline(Vector2.Zero, Vector2.One, 1)) pts.Add(xf * (p * 1.14f));
        var sh = new Vector2(_pos.X, _pos.Y + _jelly.Bottom + 6f) - Origin;
        pts.Add(sh + new Vector2(-R * 1.15f, 0));
        pts.Add(sh + new Vector2(R * 1.15f, 0));
        pts.Add(sh + new Vector2(0, R * 0.3f));
        var (l, r, er) = Eyes();
        AddCircle(pts, xf * l, er + 7f);
        AddCircle(pts, xf * r, er + 7f);
        if (_tonguePhase >= 0) AddCircle(pts, _tip - Origin, _grab == Grab.Food ? Mathf.Max(20f, R * 0.64f) : R * 0.25f);
        var o = _pos - Origin;
        if (ShowListen) { AddCircle(pts, o + new Vector2(R * 1.25f, -R * 0.2f), R * 0.8f); AddCircle(pts, o + new Vector2(-R * 1.25f, -R * 0.2f), R * 0.8f); }
        if (_state is State.Sleep or State.Dance || _happy > 0f)
        {
            pts.Add(o + new Vector2(R * 2f, -R * 3.4f));
            pts.Add(o + new Vector2(-R * 1.4f, -R * 3.4f));
        }
        foreach (var p in _notes) AddCircle(pts, p.P - Origin + new Vector2(0, -p.Size * 2f), p.Size * 2.5f);
        if (BubbleRect(out var rect, out _, out _))
        {
            pts.Add(rect.Position - Vector2.One * 4f);
            pts.Add(new Vector2(rect.End.X + 4f, rect.Position.Y - 4f));
            pts.Add(new Vector2(rect.Position.X - 4f, rect.End.Y + 16f));
            pts.Add(new Vector2(rect.Position.X - 4f, rect.Position.Y - 4f));
            pts.Add(rect.End + new Vector2(4f, 16f));
        }
        AddMenuRegion(pts);
        AddReactionRegion(pts);
        AddAnimRegion(pts);
        if (_acc.Id != "none") AddCircle(pts, xf * new Vector2(R * 0.5f, -R * 1.35f), R * 0.75f);
        var o0 = Origin;
        FitWindow();
        var shift = o0 - Origin;
        float dt = (float)GetProcessDeltaTime();
        _openT = _state is State.Air or State.Held ? 0.25f : _openT - dt;
        bool open = _openT > 0f;
        bool through = open && _state != State.Held && !OnFrog(_cursor);
        if (through != _through)
        {
            _through = through;
            Win32.PassMouse(_hwnd, through);
        }
        if (open)
        {
            if (_region.Length == 0) return;
            _region = System.Array.Empty<Vector2>();
            DisplayServer.WindowSetMousePassthrough(_region);
            return;
        }
        for (int i = 0; i < pts.Count; i++) pts[i] += shift;
        var hull = Geometry2D.ConvexHull(pts.ToArray());
        _looseT = Covers(hull) && Area2(_region) > Area2(hull) * 1.9f ? _looseT + dt : 0f;
        if (Covers(hull) && _looseT < 0.6f) return;
        _looseT = 0f;
        var mid = Vector2.Zero;
        foreach (var p in hull) mid += p / hull.Length;
        for (int i = 0; i < hull.Length; i++) hull[i] += (hull[i] - mid).Normalized() * RegionSlack;
        _region = hull;
        DisplayServer.WindowSetMousePassthrough(hull);
    }

    const float RegionSlack = 12f;
    float _openT, _looseT, _shade = 1f;
    bool _through;

    bool Covers(Vector2[] h)
    {
        if (_region.Length < 3) return false;
        foreach (var p in h) if (!Geometry2D.IsPointInPolygon(p, _region)) return false;
        return true;
    }

    static float Area2(Vector2[] h)
    {
        float a = 0f;
        for (int i = 0; i < h.Length; i++) a += h[i].Cross(h[(i + 1) % h.Length]);
        return Mathf.Abs(a);
    }

    static void AddCircle(List<Vector2> pts, Vector2 c, float r)
    {
        for (int i = 0; i < 10; i++)
        {
            float a = Mathf.Tau * i / 10f;
            pts.Add(c + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * r);
        }
    }

    public override void _Draw()
    {
        if (_hidden) return;
        var xf = BaseXf();
        DrawSetTransformMatrix(xf);
        DrawSetTransformMatrix(Transform2D.Identity);
        DrawShadow();
        DrawSetTransformMatrix(xf);
        DrawSoftBody(_jelly.Outline(Vector2.Zero, Vector2.One, 3));
        DrawAccessory();
        DrawEye(xf, -1);
        DrawEye(xf, 1);
        DrawTear(xf);
        DrawWearFront(xf);
        DrawSetTransformMatrix(xf);
        if (_tonguePhase >= 0)
        {
            var tip = xf.AffineInverse() * (_tip - Origin);
            var m = MouthLocal();
            DrawLine(m, tip, TongueColor, R * 0.16f, true);
            DrawCircle(tip, R * 0.14f, TongueColor, true, -1f, true);
        }
        DrawSetTransformMatrix(Transform2D.Identity);
        DrawCarry();

        DrawSetTransformMatrix(Transform2D.Identity);
        var o = _pos - Origin;
        foreach (var n in _notes) DrawNote(n);
        if (_state == State.Sleep) DrawZ(o);
        if (_happy > 0f) DrawHearts(o);
        DrawLaptop();
        DrawThinking();
        DrawListening(o);
        DrawReactions();
        DrawBubble();
        DrawMenu();
    }

    void DrawNote(Particle n)
    {
        float k = n.T / n.Life;
        var col = new Color(n.Size > R * 0.16f ? Heart : new Color("4caf50"), 1f - k * k);
        var p = n.P - Origin + new Vector2(Mathf.Sin(n.T * 5f) * 6f, 0);
        float s = n.Size;
        DrawSetTransformMatrix(new Transform2D(-0.35f, new Vector2(1.25f, 0.9f), 0f, p));
        DrawCircle(Vector2.Zero, s * 0.55f, col, true, -1f, true);
        DrawSetTransformMatrix(Transform2D.Identity);
        DrawLine(p + new Vector2(s * 0.6f, 0), p + new Vector2(s * 0.6f, -s * 2f), col, 2.5f, true);
        DrawLine(p + new Vector2(s * 0.6f, -s * 2f), p + new Vector2(s * 1.3f, -s * 1.4f), col, 2.5f, true);
    }

    void DrawZ(Vector2 o)
    {
        var font = ThemeDB.FallbackFont;
        for (int i = 0; i < 3; i++)
        {
            float t = Mathf.PosMod(_time * 0.6f + i / 3f, 1f);
            var p = o + new Vector2(R * (0.7f + t * 0.8f), -R * (1.3f + t * 1.6f));
            DrawString(font, p, "z", HorizontalAlignment.Left, -1, (int)(R * (0.35f + t * 0.3f)), new Color(Ink, 1f - t));
        }
    }

    void DrawHearts(Vector2 o)
    {
        float t = 1f - _happy / 1.6f;
        for (int i = -1; i <= 1; i++)
        {
            var c = o + new Vector2(i * R * 0.7f, -R * (1.6f + t * 1.2f + Mathf.Abs(i) * 0.2f));
            float s = R * 0.16f * (1f - 0.3f * t);
            var col = new Color(Heart, 1f - t);
            DrawCircle(c + new Vector2(-s * 0.5f, 0), s * 0.55f, col, true, -1f, true);
            DrawCircle(c + new Vector2(s * 0.5f, 0), s * 0.55f, col, true, -1f, true);
            DrawColoredPolygon(new[] { c + new Vector2(-s * 1.02f, s * 0.15f), c + new Vector2(s * 1.02f, s * 0.15f), c + new Vector2(0, s * 1.2f) }, col);
        }
    }
}
