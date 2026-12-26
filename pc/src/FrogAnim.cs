using System;
using System.Collections.Generic;
using Godot;

namespace Sapo;

public enum FrogState { Idle, Walk, Jump, Sleep, Listening, Thinking, Speaking, Working, Music, Happy, Sad, Laugh, Eat, Dragged, Fall, Hide, Petted, Bored, Startled }

public readonly record struct AnimSignals(bool Held, bool Air, bool Falling, bool Crouch, bool Sleep, bool Listening, bool Thinking, bool Speaking, bool Working, bool Music, bool Happy, bool Sad, bool Laugh, bool Eat, bool Hide, bool Petted, bool Bored, bool Startled, bool Walk);

public readonly record struct AnimPose(float Stretch, float Tilt, float Hop, float Open, float Joy, float Sad, float Wide, float Frown, float? Mouth, float? Round);

public static class FrogAnim
{
    public const float YawnTime = 2.6f;

    public static FrogState Pick(in AnimSignals s, FrogState? forced)
    {
        if (forced is { } f) return f;
        if (s.Held) return FrogState.Dragged;
        if (s.Air || s.Crouch) return s.Falling ? FrogState.Fall : FrogState.Jump;
        if (s.Startled) return FrogState.Startled;
        if (s.Eat) return FrogState.Eat;
        if (s.Listening) return FrogState.Listening;
        if (s.Speaking) return FrogState.Speaking;
        if (s.Thinking) return FrogState.Thinking;
        if (s.Sleep) return FrogState.Sleep;
        if (s.Hide) return FrogState.Hide;
        if (s.Laugh) return FrogState.Laugh;
        if (s.Petted) return FrogState.Petted;
        if (s.Happy) return FrogState.Happy;
        if (s.Sad) return FrogState.Sad;
        if (s.Working) return FrogState.Working;
        if (s.Music) return FrogState.Music;
        if (s.Walk) return FrogState.Walk;
        if (s.Bored) return FrogState.Bored;
        return FrogState.Idle;
    }

    static float Pulse(float t, float len) => t >= len || t < 0f ? 0f : Mathf.Sin(Mathf.Pi * t / len);

    public static float Yawn(float t)
    {
        if (t < 0f || t >= YawnTime) return 0f;
        float u = t / YawnTime;
        return Mathf.SmoothStep(0f, 1f, Mathf.Min(1f, u / 0.35f)) * Mathf.SmoothStep(0f, 1f, Mathf.Min(1f, (1f - u) / 0.4f));
    }

    public static AnimPose Pose(FrogState st, float t, float time, float r)
    {
        var p = new AnimPose(0f, 0f, 0f, 1f, 0f, 0f, 0f, 0f, null, null);
        switch (st)
        {
            case FrogState.Walk:
            {
                float w = Mathf.Abs(Mathf.Sin(time * Mathf.Pi * 1.6f));
                return p with { Stretch = -0.03f + 0.05f * w, Tilt = Mathf.Sin(time * Mathf.Pi * 1.6f) * 0.06f, Hop = w * r * 0.06f };
            }
            case FrogState.Sleep:
                return p with { Open = 0f, Stretch = -0.04f, Tilt = Mathf.Sin(time * 0.5f) * 0.025f };
            case FrogState.Listening:
                return p with { Stretch = 0.03f, Wide = 0.35f };
            case FrogState.Thinking:
                return p with { Tilt = 0.06f + Mathf.Sin(time * 1.3f) * 0.02f, Frown = 0.3f };
            case FrogState.Working:
            {
                float k = Mathf.Abs(Mathf.Sin(time * Mathf.Pi * 2.2f));
                return p with { Stretch = -0.02f + 0.02f * k, Hop = k * r * 0.025f, Tilt = 0.04f };
            }
            case FrogState.Music:
            {
                float b = Mathf.Abs(Mathf.Sin(time * Mathf.Pi * 1.4f));
                return p with { Stretch = -0.06f + 0.12f * b, Hop = b * r * 0.22f, Tilt = Mathf.Sin(time * Mathf.Pi * 1.4f) * 0.1f, Joy = Mathf.SmoothStep(0.45f, 0.8f, b), Mouth = 0.3f + 0.35f * b };
            }
            case FrogState.Happy:
                return p with { Joy = 1f, Mouth = 0.55f, Hop = Pulse(t, 0.5f) * r * 0.25f, Stretch = Pulse(t, 0.5f) * 0.05f };
            case FrogState.Sad:
                return p with { Sad = 1f, Frown = 1f, Stretch = -0.05f, Tilt = Mathf.Sin(time * 0.6f) * 0.015f };
            case FrogState.Laugh:
            {
                float s = Mathf.Sin(time * Mathf.Tau * 4.5f);
                return p with { Joy = 1f, Mouth = 0.7f + 0.1f * s, Round = 0f, Tilt = s * 0.045f, Hop = Mathf.Abs(Mathf.Sin(time * Mathf.Tau * 2.25f)) * r * 0.06f, Stretch = s * 0.02f };
            }
            case FrogState.Dragged:
                return p with { Tilt = Mathf.Sin(time * Mathf.Tau * 2.2f) * 0.07f, Wide = 0.4f };
            case FrogState.Jump:
                return p with { Stretch = 0.1f, Hop = r * (0.5f + 0.15f * Mathf.Sin(time * 2f)), Mouth = 0.45f };
            case FrogState.Fall:
                return p with { Wide = 1f, Mouth = 0.7f, Round = 1f, Stretch = 0.1f, Hop = r * 0.45f };
            case FrogState.Hide:
                return p with { Open = 0f, Stretch = -0.24f + Mathf.Sin(time * 9f) * 0.006f };
            case FrogState.Petted:
                return p with { Joy = 1f, Stretch = -0.05f + Mathf.Sin(time * 2f) * 0.01f };
            case FrogState.Bored:
            {
                float e = Yawn(t);
                return p with { Open = 1f - e, Stretch = 0.07f * e - 0.03f * (1f - e), Tilt = -0.04f * e + Mathf.Sin(time * 0.45f) * 0.02f, Mouth = e > 0.02f ? e * 0.95f : null, Round = e > 0.02f ? 1f : null };
            }
            case FrogState.Startled:
                return p with { Wide = 1f, Mouth = 0.5f, Round = 1f, Hop = Pulse(t, 0.45f) * r * 0.3f, Stretch = Pulse(t, 0.45f) * 0.08f };
        }
        return p;
    }

    public static AnimPose Blend(in AnimPose a, in AnimPose b, float w)
    {
        if (w >= 1f) return b;
        w = w * w * (3f - 2f * w);
        var s = w < 0.5f ? a : b;
        return b with
        {
            Stretch = Mathf.Lerp(a.Stretch, b.Stretch, w),
            Tilt = Mathf.Lerp(a.Tilt, b.Tilt, w),
            Hop = Mathf.Lerp(a.Hop, b.Hop, w),
            Mouth = s.Mouth,
            Round = s.Round,
        };
    }
}

public partial class Frog
{
    FrogState _anim = FrogState.Idle;
    FrogState? _animForced;
    AnimPose _pose = new(0f, 0f, 0f, 1f, 0f, 0f, 0f, 0f, null, null);
    AnimPose _poseFrom;
    float _blendT = 1f;
    const float BlendTime = 0.28f;
    float _animT, _workT, _sadT, _laughT, _hideT, _petT, _hoverT, _petCd, _walkT, _walkDir, _walkSpeed, _yawnT = -1f, _wiggleT, _thinkA, _workA;
    int _wiggleSide = 1;
    readonly Spring _eyeJoy = new(), _eyeSad = new(), _eyeWide = new(), _frown = new();
    readonly Spring _lid = new(), _lidTilt = new(), _spark = new();
    StyleBoxFlat _lidStyle;


    bool Talking => _speaking || _animForced == FrogState.Speaking;
    bool ShowListen => _listening || _animForced == FrogState.Listening;
    bool ShowThink => (_thinking && !_streaming && _bubbleT >= _bubbleLife && _confirmId == null) || _animForced == FrogState.Thinking;

    void ParseAnimArg(string a)
    {
        if (a.StartsWith("--anim=") && Enum.TryParse<FrogState>(a[7..], true, out var st)) _animForced = st;
        if (a.StartsWith("--feel=")) _feltForced = FeltOf(a[7..]);
        if (a.StartsWith("--humor=")) SetHumor(a[8..], 3600f);
        if (a.StartsWith("--glow=") && float.TryParse(a[7..], System.Globalization.CultureInfo.InvariantCulture, out var glow)) _argGlow = glow;
    }

    void UpdateAnim(float dt)
    {
        HoldFelt(dt);
        _workT = Mathf.Max(0f, _workT - dt);
        _sadT = Mathf.Max(0f, _sadT - dt);
        _laughT = Mathf.Max(0f, _laughT - dt);
        _hideT = Mathf.Max(0f, _hideT - dt);
        _petT = Mathf.Max(0f, _petT - dt);
        _petCd = Mathf.Max(0f, _petCd - dt);
        if (_yawnT >= 0f && (_yawnT += dt) > FrogAnim.YawnTime) _yawnT = -1f;
        if (_walkT > 0f && _state != State.Idle) _walkT = 0f;
        UpdatePetting(dt);
        ForceAnim();
        var s = new AnimSignals(
            Held: _state == State.Held,
            Air: _state == State.Air,
            Falling: _vel.Y > 600f,
            Crouch: _state == State.Crouch,
            Sleep: _state == State.Sleep,
            Listening: _listening,
            Thinking: _thinking,
            Speaking: _speaking,
            Working: _workT > 0f,
            Music: _state == State.Dance,
            Happy: _happy > 0f,
            Sad: _sadT > 0f,
            Laugh: _laughT > 0f,
            Eat: _eatT >= 0f,
            Hide: _hideT > 0f,
            Petted: _petT > 0f,
            Bored: _yawnT >= 0f || (_boredom > 0.8f && _state == State.Idle),
            Startled: _scare > 0f,
            Walk: _walkT > 0f);
        var next = FrogAnim.Pick(s, _animForced);
        if (next != _anim)
        {
            _anim = next;
            _animT = 0f;
            _poseFrom = _pose;
            _blendT = 0f;
        }
        else _animT += dt;
        _blendT = Mathf.Min(1f, _blendT + dt / BlendTime);
        float t = _animForced != null ? Mathf.PosMod(_animT, 3f) : _animT;
        if (_anim == FrogState.Bored) t = _animForced != null ? Mathf.PosMod(_animT, 5f) : _yawnT >= 0f ? _yawnT : 99f;
        _pose = FrogAnim.Blend(_poseFrom, FrogAnim.Pose(_anim, t, _time, R), _blendT);
        if (_anim == FrogState.Petted) _pose = _pose with { Tilt = _pose.Tilt + Mathf.Clamp((_cursor.X - _pos.X) / (R * 4f), -1f, 1f) * 0.06f };
        if (_anim == FrogState.Dragged && (_wiggleT -= dt) <= 0f)
        {
            _wiggleT = 0.16f;
            _wiggleSide = -_wiggleSide;
            _jelly.Poke(new Vector2(_wiggleSide * R * 0.8f, R * 0.5f), R * 0.07f);
        }
        _pose = FeltPose(_pose);
        float joy = _scare > 0f || _eatT >= 0f ? 0f : _pose.Joy;
        _eyeJoy.To(joy, 260f, 26f, dt);
        _eyeWide.To(_pose.Wide, 200f, 22f, dt);
        bool awake = _state != State.Sleep && _eatT < 0f && _scare <= 0f;
        bool craving = awake && (FoodNear || _foodCarry);
        bool sore = awake && !craving && joy <= 0f;
        bool mad = awake && _madT > 0f || sore && _humor == Palette.Mood.Furious;
        bool gloomy = sore && _humor == Palette.Mood.Sad;
        _eyeSad.To(Mathf.Max(_pose.Sad, gloomy ? 0.85f : 0f), 120f, 20f, dt);
        _frown.To(Mathf.Max(_pose.Frown, mad || gloomy ? 1f : 0f), 120f, 20f, dt);
        _spark.To(craving ? 1f : 0f, 200f, 22f, dt);
        _lid.To(mad ? 0.3f : _felt == Felt.Sleepy && awake ? 0.45f : 0f, 160f, 22f, dt);
        _lidTilt.To(mad ? 1f : 0f, 160f, 22f, dt);
        _thinkA = Mathf.MoveToward(_thinkA, ShowThink ? 1f : 0f, dt * 3f);
        _workA = Mathf.MoveToward(_workA, _anim == FrogState.Working ? 1f : 0f, dt * 3f);
    }

    void ForceAnim()
    {
        if (_animForced is not { } f) return;
        _jumpTimer = Mathf.Max(_jumpTimer, 5f);
        _actionTimer = Mathf.Max(_actionTimer, 5f);
        switch (f)
        {
            case FrogState.Music:
                if (_state == State.Idle) StartDance();
                if (_state == State.Dance) _danceTimer = 99f;
                break;
            case FrogState.Eat:
                if (_eatT < 0f && _state == State.Idle) _eatT = 0f;
                break;
            case FrogState.Sleep:
                _napTimer = Mathf.Max(_napTimer, 60f);
                break;
            case FrogState.Happy:
                _happy = 1.6f - Mathf.PosMod(_animT, 1.6f);
                break;
            case FrogState.Startled:
                _scare = 0.6f;
                break;
        }
    }

    void UpdatePetting(float dt)
    {
        bool slow = _cursorVel.Length() < R * 16f && _time - _lastCursorMove < 0.25f;
        bool over = !_hidden && Grounded && _state != State.Tongue && !Win32.KeyDown(0x01) && !Win32.KeyDown(0x02) && OnFrog(_cursor);
        _hoverT = over && slow ? _hoverT + dt : over ? Mathf.Max(0f, _hoverT - dt * 0.5f) : 0f;
        if (_hoverT < 0.8f) return;
        _petT = 1.4f;
        if (_petCd > 0f) return;
        _petCd = 40f;
        _boredom = 0f;
        _ignored1 = _ignored2 = false;
        _happy = Mathf.Max(_happy, 1.6f);
        SendEvent("petted");
    }

    bool StartWalk()
    {
        if (_state != State.Idle || _platform is not { } p) return false;
        float lo = p.X0 + R * 1.3f, hi = p.X1 - R * 1.3f;
        if (hi <= lo) return false;
        float dir = _rng.Randf() < 0.5f ? -1f : 1f;
        float tx = Mathf.Clamp(_pos.X + dir * _rng.RandfRange(R * 1.2f, R * 2.6f), lo, hi);
        if (Mathf.Abs(tx - _pos.X) < R * 0.6f) tx = Mathf.Clamp(_pos.X - dir * _rng.RandfRange(R * 1.2f, R * 2.6f), lo, hi);
        if (Mathf.Abs(tx - _pos.X) < R * 0.6f) return false;
        _walkDir = Mathf.Sign(tx - _pos.X);
        _walkSpeed = R * 1.4f;
        _walkT = Mathf.Abs(tx - _pos.X) / _walkSpeed;
        return true;
    }

    bool StepWalk(float dt)
    {
        if (_walkT <= 0f) return false;
        _walkT -= dt;
        _pos.X += _walkDir * _walkSpeed * dt;
        if (_platform is { } p) _pos.X = Mathf.Clamp(_pos.X, p.X0 + R, p.X1 - R);
        return true;
    }

    bool StartYawn()
    {
        if (_state != State.Idle || _yawnT >= 0f) return false;
        _yawnT = 0f;
        return true;
    }

    bool AnimGaze(out Vector2 g)
    {
        g = Vector2.Zero;
        bool cursor = _time - _lastCursorMove < 1.8f;
        switch (_anim)
        {
            case FrogState.Thinking: g = new Vector2(0.55f, -0.75f); return true;
            case FrogState.Working: g = new Vector2(0.45f, 0.75f); return true;
            case FrogState.Walk: g = new Vector2(_walkDir * 0.8f, 0.15f); return true;
            case FrogState.Petted: g = Toward(_cursor) * 0.6f; return true;
            case FrogState.Sad: g = new Vector2(0f, 0.55f); return !cursor;
            case FrogState.Bored: g = new Vector2(Mathf.Sin(_time * 0.3f) * 0.3f, 0.45f); return !cursor;
        }
        return false;
    }

    float ForcedTalk() => 0.15f + 0.6f * Mathf.Abs(Mathf.Sin(_time * 9f)) * (0.7f + 0.3f * Mathf.Sin(_time * 2.3f));

    void ApplyCroakMood(string kind)
    {
        if (kind == "feliz") _happy = Mathf.Max(_happy, 1.2f);
        else if (kind == "grunon") _madT = Mathf.Max(_madT, 2.5f);
    }

    bool AnimAction(string name)
    {
        switch (name)
        {
            case "work": _workT = 12f; return true;
            case "laugh": _laughT = 1.8f; return true;
            case "happy": _happy = Mathf.Max(_happy, 1.4f); return true;
            case "sad": _sadT = 3f; return true;
            case "hide": _hideT = 4f; return true;
        }
        return false;
    }

    Vector2 ThinkDot(int i, out float size)
    {
        var c = _pos - Origin + new Vector2(0f, -_hop.V);
        size = R * (0.075f + i * 0.03f);
        return c + new Vector2(R * (0.8f + i * 0.33f), -R * (1.2f + i * 0.3f));
    }

    void DrawThinking()
    {
        if (_thinkA <= 0.01f) return;
        for (int i = 0; i < 3; i++)
        {
            var c = ThinkDot(i, out var s);
            float ph = _time * 2.2f - i * 0.7f;
            float k = 0.5f + 0.5f * Mathf.Sin(ph);
            float appear = Mathf.Clamp(_thinkA * 3f - i, 0f, 1f);
            var p = c + new Vector2(0f, Mathf.Sin(ph) * R * 0.07f);
            float r = s * (0.92f + 0.08f * k) * (0.6f + 0.4f * appear);
            float a = appear * (0.7f + 0.3f * k);
            DrawCircle(p, r + 2f, new Color(Ink, a), true, -1f, true);
            DrawCircle(p, r, new Color(1f, 1f, 1f, a), true, -1f, true);
            DrawCircle(p + new Vector2(-r * 0.3f, -r * 0.3f), r * 0.28f, new Color(1f, 1f, 1f, a), true, -1f, true);
        }
    }

    Rect2 LaptopRect()
    {
        float foot = _pos.Y + _jelly.Bottom - Origin.Y;
        float w = R * 0.95f, h = R * 0.5f;
        return new Rect2(_pos.X - Origin.X + R * 0.62f - w * 0.5f, foot - R * 0.06f - h, w, h);
    }

    void DrawLaptop()
    {
        if (_workA <= 0.01f) return;
        float a = _workA * _workA * (3f - 2f * _workA);
        var lid = LaptopRect();
        lid.Position += new Vector2(0f, (1f - a) * R * 0.12f);
        _lidStyle ??= new StyleBoxFlat { AntiAliasing = true };
        _lidStyle.SetCornerRadiusAll((int)Mathf.Max(3f, R * 0.08f));
        _lidStyle.SetBorderWidthAll(2);
        _lidStyle.BgColor = new Color(0.86f, 0.88f, 0.91f, a);
        _lidStyle.BorderColor = new Color(0.36f, 0.4f, 0.46f, a);
        DrawStyleBox(_lidStyle, lid);
        var shine = new Rect2(lid.Position + new Vector2(lid.Size.X * 0.12f, lid.Size.Y * 0.14f), new Vector2(lid.Size.X * 0.3f, lid.Size.Y * 0.1f));
        DrawRect(shine, new Color(1f, 1f, 1f, 0.55f * a), true);
        var logo = lid.GetCenter() + new Vector2(0f, lid.Size.Y * 0.06f);
        float lr = R * 0.075f;
        DrawCircle(logo, lr, new Color(Skin, a), true, -1f, true);
        DrawCircle(logo + new Vector2(-lr * 0.35f, -lr * 0.35f), lr * 0.35f, new Color(1f, 1f, 1f, 0.6f * a), true, -1f, true);
        float glow = 0.35f + 0.15f * Mathf.Sin(_time * 3.1f);
        DrawLine(lid.Position + new Vector2(lid.Size.X * 0.1f, -1.5f), new Vector2(lid.End.X - lid.Size.X * 0.1f, lid.Position.Y - 1.5f), new Color(0.55f, 0.9f, 1f, glow * a), 2.5f, true);
        var baseR = new Rect2(lid.Position.X - lid.Size.X * 0.06f, lid.End.Y - 1f, lid.Size.X * 1.12f, R * 0.07f);
        DrawRect(baseR, new Color(0.36f, 0.4f, 0.46f, a), true);
    }

    void DrawTear(Transform2D xf)
    {
        if (_eyeSad.V < 0.3f || _eyeOpen.V < 0.3f) return;
        var (p, _) = EyeOnSphere(1);
        float h = R * 46f * Jelly.Unit;
        float u = Mathf.PosMod(_time / 1.9f, 1f);
        var c = p + new Vector2(R * 0.12f, h * 0.5f + u * R * 0.32f);
        float a = Mathf.Clamp((_eyeSad.V - 0.3f) / 0.5f, 0f, 1f) * Mathf.Min(1f, (1f - u) * 3f) * Mathf.Min(1f, u * 6f);
        if (a <= 0.01f) return;
        float s = R * 0.06f * (0.7f + 0.3f * Mathf.Min(1f, u * 4f));
        var pts = new Vector2[14];
        for (int i = 0; i < 13; i++)
        {
            float ang = Mathf.DegToRad(-15f + 210f * i / 12f);
            pts[i] = c + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * s;
        }
        pts[13] = c + new Vector2(0f, -s * 2.1f);
        DrawSetTransformMatrix(xf);
        DrawColoredPolygon(pts, new Color(0.55f, 0.85f, 1f, 0.9f * a));
        DrawCircle(c + new Vector2(-s * 0.3f, -s * 0.15f), s * 0.3f, new Color(1f, 1f, 1f, 0.85f * a), true, -1f, true);
    }

    void AddAnimRegion(List<Vector2> pts)
    {
        if (_thinkA > 0.01f)
            for (int i = 0; i < 3; i++)
            {
                var c = ThinkDot(i, out var s);
                AddCircle(pts, c, s + R * 0.07f + 6f);
            }
        if (_workA > 0.01f)
        {
            var r = LaptopRect().Grow(4f);
            r = r.GrowSide(Side.Left, R * 0.08f).GrowSide(Side.Right, R * 0.08f).GrowSide(Side.Bottom, R * 0.12f + R * 0.1f);
            pts.Add(r.Position);
            pts.Add(new Vector2(r.End.X, r.Position.Y));
            pts.Add(new Vector2(r.Position.X, r.End.Y));
            pts.Add(r.End);
        }
        if (ShowListen) AddCircle(pts, _pos - Origin + new Vector2(0f, -_hop.V), R * 2.1f);
    }
}
