using System.Collections.Generic;
using Godot;

namespace Sapo;

public partial class Frog
{
    static Vector2[] CirclePoly(Vector2 c, float r, int n = 32)
    {
        var p = new Vector2[n];
        for (int i = 0; i < n; i++)
        {
            float a = Mathf.Tau * i / n;
            p[i] = c + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * r;
        }
        return p;
    }

    static float PolyArea(Vector2[] p)
    {
        float a = 0f;
        for (int i = 0; i < p.Length; i++) a += p[i].Cross(p[(i + 1) % p.Length]);
        return Mathf.Abs(a) * 0.5f;
    }

    static Vector2[] Largest(Godot.Collections.Array<Vector2[]> polys)
    {
        Vector2[] best = null;
        float ba = 0f;
        foreach (var p in polys)
        {
            float a = PolyArea(p);
            if (a > ba) { ba = a; best = p; }
        }
        return best;
    }

    static Vector2[] Silhouette(Vector2[] body, Vector2 l, Vector2 r, float er)
    {
        var a = Largest(Geometry2D.MergePolygons(body, CirclePoly(l, er)));
        if (a == null) return null;
        var b = Largest(Geometry2D.MergePolygons(a, CirclePoly(r, er)));
        if (b == null || Geometry2D.TriangulatePolygon(b).Length == 0) return null;
        return b;
    }

    float _madT;
    Color _tint = Palette.Body;
    Palette.Mood? _argMood;

    enum Felt { None, Happy, Laugh, Annoyed, Angry, Sad, Scared, Sleepy }
    Felt _felt, _feltForced;
    float _feltT;

    static Felt FeltOf(string mood) => mood switch
    {
        "happy" => Felt.Happy,
        "laugh" => Felt.Laugh,
        "annoyed" => Felt.Annoyed,
        "angry" => Felt.Angry,
        "sad" => Felt.Sad,
        "scared" => Felt.Scared,
        "sleepy" => Felt.Sleepy,
        _ => Felt.None,
    };

    void Feel(string mood)
    {
        _felt = FeltOf(mood);
        _feltT = _felt == Felt.Angry ? 9f : 5f;
        if (_felt == Felt.None) return;
        _madT = _sadT = _laughT = 0f;
        if (_felt == Felt.Happy) _happy = Mathf.Max(_happy, 1.2f);
        if (_felt == Felt.Angry && Grounded && _state != State.Sleep) _hop.Vel += R * 6f;
    }

    void HoldFelt(float dt)
    {
        if (_feltForced != Felt.None) { _felt = _feltForced; _feltT = 5f; }
        if (_felt == Felt.None) return;
        if (_speaking || _streaming) _feltT = Mathf.Max(_feltT, _felt == Felt.Angry ? 5f : 1.5f);
        else _feltT -= dt;
        if (_feltT <= 0f || _state == State.Sleep) { _felt = Felt.None; return; }
        switch (_felt)
        {
            case Felt.Annoyed or Felt.Angry: _madT = Mathf.Max(_madT, 0.2f); break;
            case Felt.Sad: _sadT = Mathf.Max(_sadT, 0.2f); break;
            case Felt.Laugh: _laughT = Mathf.Max(_laughT, 0.2f); break;
        }
    }

    AnimPose FeltPose(AnimPose p)
    {
        if (_listening || _eatT >= 0f || _state is State.Held or State.Air) return p;
        float shake = Mathf.Sin(_time * Mathf.Tau * 9f);
        switch (_felt)
        {
            case Felt.Happy: return p with { Joy = Mathf.Max(p.Joy, _speaking ? 0.8f : p.Joy) };
            case Felt.Laugh:
                var laugh = FrogAnim.Pose(FrogState.Laugh, _animT, _time, R);
                return p with { Joy = 1f, Tilt = laugh.Tilt, Hop = laugh.Hop, Stretch = laugh.Stretch };
            case Felt.Angry: return p with { Joy = 0f, Frown = 1f, Tilt = p.Tilt + shake * 0.022f, Stretch = p.Stretch + 0.04f + 0.02f * Mathf.Sin(_time * 7f) };
            case Felt.Annoyed: return p with { Joy = 0f, Frown = 1f };
            case Felt.Sad: return p with { Joy = 0f, Sad = 1f, Frown = 1f, Stretch = -0.06f };
            case Felt.Scared: return p with { Joy = 0f, Wide = 1f, Tilt = p.Tilt + shake * 0.03f, Stretch = -0.07f };
        }
        return p;
    }

    Palette.Mood CurrentMood()
    {
        if (_argMood is { } forced) return forced;
        if (!_wsOpen) return Palette.Mood.NoBrain;
        if (_state == State.Sleep) return Palette.Mood.Sleep;
        if (_listening) return Palette.Mood.Listening;
        switch (_felt)
        {
            case Felt.Angry: return Palette.Mood.Furious;
            case Felt.Annoyed: return Palette.Mood.Angry;
            case Felt.Sad: return Palette.Mood.Sad;
            case Felt.Scared: return Palette.Mood.Scared;
            case Felt.Happy or Felt.Laugh: return Palette.Mood.Happy;
        }
        if (_speaking) return Palette.Mood.Speaking;
        if (_thinking) return Palette.Mood.Thinking;
        if (_madT > 0f) return Palette.Mood.Angry;
        if (_sadT > 0f || _pet is { Sad: true }) return Palette.Mood.Sad;
        if (_happy > 0f || _laughT > 0f) return Palette.Mood.Happy;
        if (_desk.GameRunning) return Palette.Mood.Game;
        if (_boredom > 0.85f) return Palette.Mood.Bored;
        return Palette.Mood.Base;
    }

    void UpdateTint(float dt)
    {
        _madT = Mathf.Max(0f, _madT - dt);
        var mood = CurrentMood();
        var goal = Palette.For(mood);
        if (mood is Palette.Mood.Base or Palette.Mood.Bored or Palette.Mood.Sad)
            goal = Palette.Feel(goal, Starving, Tired, _pet is { } p ? Mathf.SmoothStep(0.7f, 0.95f, p.Mood) : 0f);
        _tint = _tint.Lerp(goal, 1f - Mathf.Exp(-dt * 3f));
    }

    void Shape(Vector2[] poly, Color fill, Color edge, float width)
    {
        DrawColoredPolygon(poly, fill);
        var closed = new Vector2[poly.Length + 1];
        poly.CopyTo(closed, 0);
        closed[^1] = poly[0];
        DrawPolyline(closed, edge, width, true);
    }

    static Vector2[] Oval(Vector2 c, float rx, float ry, int n = 24)
    {
        var p = new Vector2[n];
        for (int i = 0; i < n; i++)
        {
            float a = Mathf.Tau * i / n;
            p[i] = c + new Vector2(Mathf.Cos(a) * rx, Mathf.Sin(a) * ry);
        }
        return p;
    }

    void DrawWearFront(Transform2D xf)
    {
        if (_acc.Id != "lentes") return;
        DrawSetTransformMatrix(xf);
        var frame = _acc.Accent;
        float rr = R * 0.27f, th = Mathf.Max(2.5f, R * 0.06f);
        var l = EyeOnSphere(-1).p;
        var r = EyeOnSphere(1).p;
        foreach (var e in new[] { l, r })
        {
            DrawCircle(e, rr, new Color(1f, 1f, 1f, 0.14f), true, -1f, true);
            DrawArc(e, rr, 0f, Mathf.Tau, 36, frame, th, true);
            DrawLine(e + new Vector2(-rr * 0.45f, -rr * 0.55f), e + new Vector2(-rr * 0.1f, -rr * 0.7f), new Color(1f, 1f, 1f, 0.7f), th * 0.6f, true);
        }
        var mid = (l + r) * 0.5f + new Vector2(0f, -rr * 0.25f);
        DrawPolyline(new[] { l + new Vector2(rr, 0f), mid, r - new Vector2(rr, 0f) }, frame, th, true);
        DrawLine(l - new Vector2(rr, 0f), l - new Vector2(rr * 1.9f, -rr * 0.15f), frame, th, true);
        DrawLine(r + new Vector2(rr, 0f), r + new Vector2(rr * 1.9f, rr * 0.15f), frame, th, true);
    }

    void DrawAccessory()
    {
        var acc = _acc.Accent;
        var edge = Palette.Outline;
        float lw = Mathf.Max(2f, R * 0.04f);
        switch (_acc.Id)
        {
            case "gorro":
                {
                    float sway = Mathf.Sin(_time * 1.6f) * 0.05f;
                    var xf = new Transform2D(0.12f + sway, new Vector2(R * 0.02f, -R * 0.8f));
                    var hat = new[] { xf * new Vector2(-R * 0.34f, 0f), xf * new Vector2(R * 0.02f, -R * 0.72f), xf * new Vector2(R * 0.34f, 0f) };
                    Shape(hat, acc, edge, lw);
                    for (int i = 0; i < 3; i++)
                    {
                        float k = 0.25f + i * 0.22f;
                        DrawCircle(xf * new Vector2((i - 1) * R * 0.09f * (1f - k), -R * 0.72f * k), R * 0.045f, Colors.White, true, -1f, true);
                    }
                    DrawLine(xf * new Vector2(-R * 0.34f, 0f), xf * new Vector2(R * 0.34f, 0f), Colors.White, R * 0.08f, true);
                    DrawCircle(xf * new Vector2(R * 0.02f, -R * 0.74f), R * 0.1f, Colors.White, true, -1f, true);
                    DrawArc(xf * new Vector2(R * 0.02f, -R * 0.74f), R * 0.1f, 0f, Mathf.Tau, 20, edge, lw * 0.8f, true);
                    break;
                }
            case "corona":
                {
                    float bob = Mathf.Sin(_time * 1.3f) * R * 0.015f;
                    var o = new Vector2(0f, -R * 0.8f + bob);
                    var crown = new[]
                    {
                        o + new Vector2(-R * 0.34f, 0f), o + new Vector2(-R * 0.38f, -R * 0.36f), o + new Vector2(-R * 0.17f, -R * 0.17f),
                        o + new Vector2(0f, -R * 0.44f), o + new Vector2(R * 0.17f, -R * 0.17f), o + new Vector2(R * 0.38f, -R * 0.36f), o + new Vector2(R * 0.34f, 0f),
                    };
                    Shape(crown, acc, acc.Darkened(0.45f), lw);
                    foreach (var tip in new[] { crown[1], crown[3], crown[5] }) DrawCircle(tip, R * 0.045f, acc.Lightened(0.4f), true, -1f, true);
                    DrawCircle(o + new Vector2(0f, -R * 0.12f), R * 0.06f, new Color("d71921"), true, -1f, true);
                    DrawCircle(o + new Vector2(-R * 0.2f, -R * 0.08f), R * 0.035f, new Color("4fb3ff"), true, -1f, true);
                    DrawCircle(o + new Vector2(R * 0.2f, -R * 0.08f), R * 0.035f, new Color("4fb3ff"), true, -1f, true);
                    break;
                }
            case "mono":
                {
                    var k = new Vector2(R * 0.66f, -R * 1.0f);
                    float flap = 1f + Mathf.Sin(_time * 2.2f) * 0.06f;
                    var wl = new[] { k, k + new Vector2(-R * 0.3f, -R * 0.17f) * flap, k + new Vector2(-R * 0.3f, R * 0.17f) * flap };
                    var wr = new[] { k, k + new Vector2(R * 0.3f, -R * 0.17f) * flap, k + new Vector2(R * 0.3f, R * 0.17f) * flap };
                    Shape(wl, acc, acc.Darkened(0.4f), lw);
                    Shape(wr, acc, acc.Darkened(0.4f), lw);
                    DrawCircle(k, R * 0.08f, acc.Darkened(0.1f), true, -1f, true);
                    DrawArc(k, R * 0.08f, 0f, Mathf.Tau, 20, acc.Darkened(0.4f), lw, true);
                    break;
                }
            case "audifonos":
                {
                    var band = new Color("2b2b2b");
                    DrawSetTransformMatrix(BaseXf() * new Transform2D(0f, new Vector2(1.32f, 1f), 0f, new Vector2(0f, -R * 0.42f)));
                    DrawArc(Vector2.Zero, R * 0.74f, Mathf.Pi * 1.06f, Mathf.Pi * 1.94f, 32, band, R * 0.08f, true);
                    DrawSetTransformMatrix(BaseXf());
                    foreach (int side in new[] { -1, 1 })
                    {
                        var c = new Vector2(side * R * 0.98f, -R * 0.42f);
                        Shape(Oval(c, R * 0.14f, R * 0.22f), acc, edge, lw);
                        DrawCircle(c + new Vector2(-side * R * 0.03f, -R * 0.06f), R * 0.04f, new Color(1f, 1f, 1f, 0.55f), true, -1f, true);
                    }
                    break;
                }
            case "leaf":
                {
                    var stem = new Vector2(R * 0.02f, -R * 0.84f);
                    var top = stem + new Vector2(R * 0.02f, -R * 0.28f);
                    DrawLine(stem, top, acc.Darkened(0.35f), 3.5f, true);
                    float sway = Mathf.Sin(_time * 1.4f) * 0.12f;
                    var pts = new List<Vector2>();
                    for (int i = 0; i <= 20; i++)
                    {
                        float t = i / 20f;
                        pts.Add(new Vector2(t * R * 0.8f, -Mathf.Sin(t * Mathf.Pi) * R * 0.26f));
                    }
                    for (int i = 19; i > 0; i--)
                    {
                        float t = i / 20f;
                        pts.Add(new Vector2(t * R * 0.8f, Mathf.Sin(t * Mathf.Pi) * R * 0.16f));
                    }
                    var xf = new Transform2D(-0.5f + sway, top);
                    var poly = new Vector2[pts.Count];
                    for (int i = 0; i < pts.Count; i++) poly[i] = xf * pts[i];
                    DrawColoredPolygon(poly, acc);
                    var closed = new Vector2[poly.Length + 1];
                    poly.CopyTo(closed, 0);
                    closed[^1] = poly[0];
                    DrawPolyline(closed, acc.Darkened(0.3f), 2.5f, true);
                    DrawLine(xf * new Vector2(R * 0.05f, 0), xf * new Vector2(R * 0.5f, -R * 0.02f), acc.Darkened(0.25f), 2.5f, true);
                    break;
                }
            case "drop":
                {
                    var c = new Vector2(R * 0.02f, -R * 1.0f + Mathf.Sin(_time * 1.8f) * R * 0.03f);
                    float r = R * 0.17f;
                    var pts = new List<Vector2>();
                    for (int i = 0; i <= 24; i++)
                    {
                        float a = Mathf.Lerp(-0.15f, 1.15f, i / 24f) * Mathf.Pi;
                        pts.Add(c + new Vector2(Mathf.Cos(a) * r, Mathf.Sin(a) * r));
                    }
                    pts.Add(c + new Vector2(0, -r * 2.3f));
                    var poly = pts.ToArray();
                    DrawColoredPolygon(poly, acc);
                    var closed = new Vector2[poly.Length + 1];
                    poly.CopyTo(closed, 0);
                    closed[^1] = poly[0];
                    DrawPolyline(closed, acc.Darkened(0.3f), 2.5f, true);
                    DrawCircle(c + new Vector2(-r * 0.35f, -r * 0.2f), r * 0.25f, Colors.White, true, -1f, true);
                    break;
                }
            case "moon":
                {
                    var c = new Vector2(R * 1.05f, -R * 1.25f + Mathf.Sin(_time * 1.2f) * R * 0.05f);
                    float r = R * 0.2f;
                    var moon = Largest(Geometry2D.ClipPolygons(CirclePoly(c, r), CirclePoly(c + new Vector2(r * 0.5f, -r * 0.3f), r * 0.85f)));
                    if (moon == null) break;
                    DrawColoredPolygon(moon, acc);
                    var closed = new Vector2[moon.Length + 1];
                    moon.CopyTo(closed, 0);
                    closed[^1] = moon[0];
                    DrawPolyline(closed, acc.Darkened(0.3f), 2f, true);
                    break;
                }
            case "sparkle":
                {
                    float tw = 0.75f + 0.25f * Mathf.Sin(_time * 3f);
                    Star(new Vector2(R * 1.1f, -R * 1.1f), R * 0.2f * tw, acc);
                    Star(new Vector2(-R * 1.15f, -R * 0.75f), R * 0.12f * (1.75f - tw), acc);
                    break;
                }
        }
    }

    void Star(Vector2 c, float r, Color col)
    {
        var p = new Vector2[8];
        for (int i = 0; i < 8; i++)
        {
            float a = Mathf.Tau * i / 8f - Mathf.Pi * 0.5f;
            float rr = i % 2 == 0 ? r : r * 0.32f;
            p[i] = c + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * rr;
        }
        DrawColoredPolygon(p, col);
        var closed = new Vector2[9];
        p.CopyTo(closed, 0);
        closed[8] = p[0];
        DrawPolyline(closed, col.Darkened(0.3f), 2f, true);
    }
}
