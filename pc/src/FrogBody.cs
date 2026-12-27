using System.Collections.Generic;
using Godot;

namespace Sapo;

public partial class Frog
{
    const int Rings = 6;

    float Rx => R * 1.04f;
    float Ry => _jelly.Bottom;
    float Yaw => Mathf.Clamp(_gaze.V.X, -1f, 1f) * 0.3f;
    float Pitch => -Mathf.Clamp(_gaze.V.Y, -1f, 1f) * 0.2f;
    Vector2 Look => new(Mathf.Sin(Yaw) * Rx * 0.55f, -Mathf.Sin(Pitch) * Ry * 0.45f);

    (Vector2 p, Vector2 f) EyeOnSphere(int side)
    {
        var p = new Vector2(side * R * 50f * Jelly.Unit, -R * 57f * Jelly.Unit);
        p += _jelly.Shift(p) + Look;
        float fx = Mathf.Clamp(1f - Mathf.Abs(Mathf.Sin(Yaw)) * 0.35f * (Mathf.Sign(Yaw) == side ? 1.3f : 0.7f), 0.6f, 1f);
        return (p, new Vector2(fx, 1f));
    }

    Vector2 MouthLocal() => new Vector2(0, -R * 22f * Jelly.Unit) + Look * 0.95f;

    Vector2 OnSkin(float x, float y)
    {
        var p = new Vector2(x, y) * R * Jelly.Unit;
        return p + _jelly.Shift(p);
    }

    static readonly Vector2 GradDir = new(-0.643f, 0.766f);

    Color BodyAt(Vector2 v, float s)
    {
        var top = Color.FromHsv(Skin.H, Skin.S * 0.85f, Mathf.Min(1f, Skin.V * 1.08f));
        var bottom = Color.FromHsv(Skin.H, Mathf.Min(1f, Skin.S * 1.15f), Skin.V * 0.8f);
        var rim = Color.FromHsv(Skin.H, Mathf.Min(1f, Skin.S * 1.3f), Skin.V * 0.58f);
        float t = Mathf.Clamp(0.5f + v.Dot(GradDir) / (R * 2.1f), 0f, 1f);
        var c = top.Lerp(bottom, t);
        c = c.Lerp(rim, Mathf.SmoothStep(0.72f, 1f, s) * 0.42f);
        c = c.Lerp(rim, Mathf.SmoothStep(0.35f, 1f, v.Y / Ry) * 0.16f);
        var h = new Vector2(R * 0.48f, -R * 0.47f);
        float hl = Mathf.Max(0f, 1f - v.DistanceTo(h) / (R * 0.34f));
        c = c.Lerp(Colors.White, 0.45f * hl * hl);
        float sheen = Mathf.Max(0f, 1f - v.DistanceTo(new Vector2(R * 0.15f, -R * 0.62f)) / (R * 0.9f));
        c = c.Lerp(Colors.White, 0.1f * sheen * sheen);
        c.A = 1f;
        return c;
    }

    void DrawSoftBody(Vector2[] outline)
    {
        int n = outline.Length;
        var center = new Vector2(0, Ry * 0.05f);
        var pts = new Vector2[1 + n * Rings];
        var cols = new Color[pts.Length];
        pts[0] = center;
        cols[0] = BodyAt(center, 0f);
        for (int k = 1; k <= Rings; k++)
        {
            float s = k / (float)Rings;
            for (int i = 0; i < n; i++)
            {
                var v = center + (outline[i] - center) * s;
                int idx = 1 + (k - 1) * n + i;
                pts[idx] = v;
                cols[idx] = BodyAt(v, s);
            }
        }
        var ind = new List<int>(n * 3 * (2 * Rings - 1));
        for (int i = 0; i < n; i++)
        {
            ind.Add(0);
            ind.Add(1 + i);
            ind.Add(1 + (i + 1) % n);
        }
        for (int k = 1; k < Rings; k++)
            for (int i = 0; i < n; i++)
            {
                int a = 1 + (k - 1) * n + i, b = 1 + (k - 1) * n + (i + 1) % n;
                int c = a + n, d = b + n;
                ind.Add(a); ind.Add(c); ind.Add(d);
                ind.Add(a); ind.Add(d); ind.Add(b);
            }
        RenderingServer.CanvasItemAddTriangleArray(GetCanvasItem(), ind.ToArray(), pts, cols);
        DrawBelly(outline);
        var edge = new Vector2[n + 1];
        for (int i = 0; i <= n; i++) edge[i] = outline[i % n];
        var line = Color.FromHsv(Skin.H, Mathf.Min(1f, Skin.S * 1.25f), Skin.V * 0.62f);
        DrawPolyline(edge, line, 2f, true);
        DrawSetTransformMatrix(BaseXf() * new Transform2D(-0.6f, new Vector2(1f, 0.55f), 0f, OnSkin(79f, -80f)));
        DrawCircle(Vector2.Zero, R * 0.055f, new Color(1f, 1f, 1f, 0.5f), true, -1f, true);
        DrawCircle(Vector2.Zero, R * 0.08f, new Color(1f, 1f, 1f, 0.12f), true, -1f, true);
        DrawSetTransformMatrix(BaseXf() * new Transform2D(-0.35f, new Vector2(1f, 0.55f), 0f, OnSkin(-34f, -92f)));
        DrawCircle(Vector2.Zero, R * 0.06f, new Color(1f, 1f, 1f, 0.45f), true, -1f, true);
        DrawSetTransformMatrix(BaseXf());
    }

    void DrawBelly(Vector2[] outline)
    {
        float u = R * Jelly.Unit;
        var c = new Vector2(0f, 30f * u);
        var e = new Vector2[40];
        for (int i = 0; i < e.Length; i++)
        {
            float a = Mathf.Tau * i / e.Length;
            e[i] = c + new Vector2(Mathf.Cos(a) * 66f * u, Mathf.Sin(a) * 38f * u);
            e[i] += _jelly.Shift(e[i]);
        }
        var b = Largest(Geometry2D.IntersectPolygons(e, outline));
        if (b == null) return;
        var col = Color.FromHsv(Skin.H, Skin.S * 0.42f, Mathf.Min(1f, Skin.V * 1.1f + 0.06f));
        DrawColoredPolygon(b, col);
        var loop = new Vector2[b.Length + 1];
        b.CopyTo(loop, 0);
        loop[^1] = b[0];
        DrawPolyline(loop, col, 1.5f, true);
    }

    void DrawShadow()
    {
        if (_shade <= 0.01f) return;
        var c = new Vector2(_pos.X, _pos.Y + _jelly.Bottom + 3f) - Origin;
        float lift = Mathf.Clamp(_hop.V / (R * 1.2f), 0f, 1f);
        float w = R * 1.0f * (1f + _stretch.V * -0.5f) * (1f - 0.3f * lift);
        DrawSetTransformMatrix(new Transform2D(0f, new Vector2(1f, Mathf.Min(0.12f, 4.4f / Mathf.Max(1f, w))), 0f, c));
        for (int i = 0; i < 7; i++)
        {
            float k = 1.08f - i * 0.12f;
            DrawCircle(Vector2.Zero, w * k, new Color(0f, 0f, 0f, 0.034f * _shade * (1f - 0.5f * lift)), true, -1f, true);
        }
        DrawSetTransformMatrix(Transform2D.Identity);
    }

    void DrawCapsule(float w, float h, Color col)
    {
        float r = w * 0.5f, half = h * 0.5f - r;
        const int n = 12;
        var pts = new Vector2[2 * n + 2];
        for (int i = 0; i <= n; i++)
        {
            float a = Mathf.Pi + Mathf.Pi * i / n;
            pts[i] = new Vector2(Mathf.Cos(a) * r, -half + Mathf.Sin(a) * r);
            float b = Mathf.Pi * i / n;
            pts[n + 1 + i] = new Vector2(Mathf.Cos(b) * r, half + Mathf.Sin(b) * r);
        }
        DrawColoredPolygon(pts, col);
        var loop = new Vector2[pts.Length + 1];
        pts.CopyTo(loop, 0);
        loop[^1] = pts[0];
        DrawPolyline(loop, col, 1.2f, true);
    }

    void DrawLidded(float w, float h, float cut, float skew)
    {
        float r = w * 0.5f, half = h * 0.5f - r;
        const int n = 16;
        var eye = new Vector2[2 * n + 2];
        for (int i = 0; i <= n; i++)
        {
            float a = Mathf.Pi + Mathf.Pi * i / n, b = Mathf.Pi * i / n;
            eye[i] = new Vector2(Mathf.Cos(a) * r, -half + Mathf.Sin(a) * r);
            eye[n + 1 + i] = new Vector2(Mathf.Cos(b) * r, half + Mathf.Sin(b) * r);
        }
        var keep = new[] { new Vector2(-w, cut - skew * 2f), new Vector2(w, cut + skew * 2f), new Vector2(w, h), new Vector2(-w, h) };
        var shape = Largest(Geometry2D.IntersectPolygons(eye, keep));
        if (shape == null || Geometry2D.TriangulatePolygon(shape).Length == 0) { DrawCapsule(w, h, Ink); return; }
        DrawColoredPolygon(shape, Ink);
        var loop = new Vector2[shape.Length + 1];
        shape.CopyTo(loop, 0);
        loop[^1] = shape[0];
        DrawPolyline(loop, Ink, 1.5f, true);
    }

    void DrawSpark(Vector2 c, float r)
    {
        var p = new Vector2[32];
        for (int i = 0; i < p.Length; i++)
        {
            float a = Mathf.Tau * i / p.Length, k = Mathf.Pow(Mathf.Abs(Mathf.Cos(2f * a)), 1.6f);
            p[i] = c + new Vector2(Mathf.Cos(a), Mathf.Sin(a)) * r * (0.36f + 0.64f * k);
        }
        DrawColoredPolygon(p, Colors.White);
    }

    void DrawEye(Transform2D xf, int side)
    {
        var (p, f) = EyeOnSphere(side);
        float big = EyeScale * (1f + 0.1f * _eyeWide.V + 0.1f * _spark.V);
        float w = R * 39f * Jelly.Unit * big, h = R * 57f * Jelly.Unit * big * (1f - 0.1f * _eyeSad.V);
        bool closed = _scare <= 0f && (_state == State.Sleep || _eyeOpen.V < 0.3f);
        bool happy = !closed && _scare <= 0f && _eatT < 0f && (_happy > 0f || _eyeJoy.V > 0.5f || (_state == State.Dance && DanceBounce > 0.5f));
        DrawSetTransformMatrix(xf * new Transform2D(0f, f, 0f, p));
        if (closed)
        {
            DrawArc(new Vector2(0, -h * 0.2f), w * 0.58f, 0.18f * Mathf.Pi, 0.82f * Mathf.Pi, 14, Ink, 4.4f, true);
            return;
        }
        if (happy)
        {
            DrawArc(new Vector2(0, h * 0.25f), w * 0.58f, 1.18f * Mathf.Pi, 1.82f * Mathf.Pi, 14, Ink, 4.4f, true);
            return;
        }
        float k = Mathf.Clamp(_eyeOpen.V, 0.25f, 1.05f) * (1f - 0.3f * Mathf.Clamp(_eyeJoy.V * 2f, 0f, 1f)) * (Talking ? 1f - 0.14f * Mathf.Clamp(_mouthOpen.V, 0f, 1f) : 1f);
        DrawSetTransformMatrix(xf * new Transform2D(side * 0.14f * _eyeSad.V, new Vector2(f.X, f.Y * k), 0f, p));
        float lid = Mathf.Clamp(_lid.V, 0f, 0.6f), slant = _lidTilt.V;
        float cut = -h * 0.5f + h * lid;
        if (lid > 0.02f) DrawLidded(w, h, cut, -side * slant * w * 0.3f);
        else DrawCapsule(w, h, Ink);
        float u = w / 30f, soft = _eyeSad.V;
        float top = Mathf.Max(-10.5f * u, cut + 9.5f * u + Mathf.Abs(slant) * w * 0.12f);
        if (_spark.V > 0.3f) DrawSpark(new Vector2(3.5f * u, top + 1.5f * u), 10.5f * u * _spark.V);
        else DrawCircle(new Vector2(4.5f * u, top), 6.8f * u * (_scare > 0f ? 1.4f : 1f) * (1f + 0.3f * soft), Colors.White, true, -1f, true);
        if (_spark.V <= 0.3f && lid < 0.2f) DrawCircle(new Vector2(-2f * u, -2.5f * u), 2.2f * u, new Color(1f, 1f, 1f, 0.8f), true, -1f, true);
        DrawCircle(new Vector2(-4.5f * u, h * 0.22f), 2.6f * u * (1f + 0.5f * soft), new Color(1f, 1f, 1f, 0.45f + 0.35f * soft), true, -1f, true);
        if (_flash > 0f) DrawCircle(new Vector2(-w * 0.1f, -h * 0.12f), h * 0.32f * (_flash / 0.55f), new Color(1f, 1f, 1f, _flash / 0.55f), true, -1f, true);
        DrawSetTransformMatrix(xf);
    }

    void DrawMouth(Transform2D xf)
    {
        var m = MouthLocal();
        float r = R * 0.2f;
        float open = _mouthOpen.V;
        float sx = Mathf.Max(0.35f, Mathf.Cos(Yaw));
        DrawSetTransformMatrix(xf * new Transform2D(0f, new Vector2(sx, 1f), 0f, m));
        if (Talking && _tonguePhase < 0 && open >= 0.08f)
        {
            float o = Mathf.Clamp(open, 0f, 1f);
            float ew = r * (0.62f - 0.12f * o), eh = r * (0.18f + 0.62f * o);
            DrawSetTransformMatrix(xf * new Transform2D(0f, new Vector2(sx * ew / eh, 1f), 0f, m + new Vector2(0, eh * 0.25f)));
            DrawCircle(Vector2.Zero, eh, MouthColor, true, -1f, true);
            if (o > 0.35f) DrawCircle(new Vector2(0, eh * 0.45f), eh * 0.45f, TongueColor, true, -1f, true);
        }
        else if (_mouthRound.V > 0.5f && open >= 0.08f)
        {
            float rr = r * (0.3f + 0.3f * Mathf.Clamp(open, 0f, 1f));
            DrawSetTransformMatrix(xf * new Transform2D(0f, new Vector2(sx * 0.85f, 1f), 0f, m));
            DrawCircle(Vector2.Zero, rr, MouthColor, true, -1f, true);
        }
        else if (open < 0.08f && _happy <= 0f && _state != State.Dance)
        {
            float ar = R * 18f * Jelly.Unit;
            float fy = Mathf.Lerp(1f, -0.75f, _frown.V);
            DrawSetTransformMatrix(xf * new Transform2D(0f, new Vector2(sx, 14f / 18f * fy), 0f, m + new Vector2(0f, ar * 0.75f * _frown.V)));
            DrawArc(Vector2.Zero, ar, Mathf.DegToRad(20f), Mathf.DegToRad(160f), 16, MouthColor, R * 7f * Jelly.Unit * 18f / 14f, true);
        }
        else
        {
            float o = Mathf.Clamp(open, 0f, 1f);
            float w = r * (_happy > 0f ? 0.78f : 0.62f);
            float depth = r * (0.55f + 0.55f * o);
            const int n = 16;
            var pts = new Vector2[n + 1];
            for (int i = 0; i <= n; i++)
            {
                float a = Mathf.Pi * i / n;
                pts[i] = new Vector2(Mathf.Cos(a) * w, Mathf.Sin(a) * depth);
            }
            DrawColoredPolygon(pts, MouthColor);
            var tongue = new Vector2[24];
            float tr = w * 0.58f;
            for (int i = 0; i < 24; i++)
            {
                float a = Mathf.Tau * i / 24f;
                tongue[i] = new Vector2(Mathf.Cos(a) * tr, depth * 1.02f + Mathf.Sin(a) * tr * 0.9f);
            }
            var clip = Geometry2D.IntersectPolygons(tongue, pts);
            foreach (var poly in clip) DrawColoredPolygon(poly, TongueColor);
            DrawLine(new Vector2(-w, 0), new Vector2(w, 0), MouthColor, 2.4f, true);
        }
        DrawSetTransformMatrix(xf);
    }
}
