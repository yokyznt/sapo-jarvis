using System;
using Godot;

namespace Sapo;

public sealed class Jelly
{
    public const int N = 56;
    const float Stiffness = 230f;
    const float Damping = 11f;
    const float Inertia = 0.03f;

    public readonly Vector2[] Rest = new Vector2[N];
    readonly Vector2[] _off = new Vector2[N];
    readonly Vector2[] _vel = new Vector2[N];
    readonly Vector2[] _tmp = new Vector2[N];
    readonly float _r;

    public const float Unit = 1.04f / 108f;

    public Jelly(float r)
    {
        _r = r;
        float k = r * Unit;
        for (int i = 0; i < N; i++)
        {
            float a = Mathf.Tau * i / N;
            var d = new Vector2(Mathf.Cos(a), Mathf.Sin(a));
            float t = 0f;
            for (float u = 140f; u > 0f; u -= 0.25f)
                if (Inside(d * u)) { t = u; break; }
            Rest[i] = d * t * k;
        }
        Bottom = 78f * k;
    }

    static bool Inside(Vector2 p)
    {
        if (p.DistanceTo(new Vector2(-51f, -65f)) <= 43f || p.DistanceTo(new Vector2(51f, -65f)) <= 43f) return true;
        const float rr = 74f;
        var q = new Vector2(Mathf.Abs(p.X) - (108f - rr), Mathf.Abs(p.Y) - (78f - rr));
        return new Vector2(Mathf.Max(q.X, 0f), Mathf.Max(q.Y, 0f)).Length() <= rr;
    }

    public readonly float Bottom;

    public Vector2 Point(int i) => Rest[i] + _off[i];

    public void Step(float dt, Vector2 bodyAccel, float floorLocal)
    {
        bodyAccel = bodyAccel.LimitLength(60000f);
        const int sub = 2;
        float h = dt / sub;
        for (int s = 0; s < sub; s++)
        {
            for (int i = 0; i < N; i++)
            {
                var a = -Stiffness * _off[i] - Damping * _vel[i] - bodyAccel * Inertia;
                _vel[i] += a * h;
                _off[i] += _vel[i] * h;
            }
            for (int i = 0; i < N; i++)
            {
                var avg = (_off[(i + N - 1) % N] + _off[(i + 1) % N]) * 0.5f;
                _tmp[i] = _off[i].Lerp(avg, 0.12f).LimitLength(_r * 0.45f);
            }
            Array.Copy(_tmp, _off, N);
            if (float.IsFinite(floorLocal))
            {
                for (int i = 0; i < N; i++)
                {
                    float y = Rest[i].Y + _off[i].Y;
                    if (y <= floorLocal) continue;
                    float pen = y - floorLocal;
                    _off[i].Y -= pen;
                    _off[i].X += Mathf.Sign(Rest[i].X) * pen * 0.7f;
                    if (_vel[i].Y > 0) _vel[i].Y = 0;
                }
            }
        }
    }

    public void Squash(float amount)
    {
        for (int i = 0; i < N; i++)
        {
            if (Rest[i].Y < 0) _vel[i].Y += amount * 9f * (-Rest[i].Y / _r);
            _vel[i].X += Mathf.Sign(Rest[i].X) * amount * 3f;
        }
    }

    public void Poke(Vector2 local, float amount)
    {
        for (int i = 0; i < N; i++)
        {
            float d = Rest[i].DistanceTo(local);
            float w = Mathf.Max(0f, 1f - d / (_r * 1.2f));
            _vel[i] += -Rest[i].Normalized() * amount * w * 10f;
        }
    }

    public Vector2[] Outline(Vector2 center, Vector2 scale, int sub)
    {
        var pts = new Vector2[N * sub];
        for (int i = 0; i < N; i++)
        {
            var p0 = Point((i + N - 1) % N);
            var p1 = Point(i);
            var p2 = Point((i + 1) % N);
            var p3 = Point((i + 2) % N);
            for (int k = 0; k < sub; k++)
            {
                float t = (float)k / sub;
                float t2 = t * t, t3 = t2 * t;
                var p = 0.5f * (2f * p1 + (-p0 + p2) * t + (2f * p0 - 5f * p1 + 4f * p2 - p3) * t2 + (-p0 + 3f * p1 - 3f * p2 + p3) * t3);
                pts[i * sub + k] = center + p * scale;
            }
        }
        return pts;
    }

    public Vector2 Shift(Vector2 v)
    {
        if (v.LengthSquared() < 0.01f) return Vector2.Zero;
        float f = Mathf.PosMod(v.Angle(), Mathf.Tau) / Mathf.Tau * N;
        int i = (int)f % N, j = (i + 1) % N;
        float t = f - Mathf.Floor(f);
        float reach = Mathf.Lerp(Rest[i].Length(), Rest[j].Length(), t);
        return _off[i].Lerp(_off[j], t) * Mathf.Min(1f, v.Length() / Mathf.Max(1f, reach));
    }

    public Vector2 At(float angle)
    {
        float f = Mathf.PosMod(angle, Mathf.Tau) / Mathf.Tau * N;
        int i = (int)f % N;
        return Point(i).Lerp(Point((i + 1) % N), f - Mathf.Floor(f));
    }
}
