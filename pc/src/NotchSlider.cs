using System;
using System.Collections.Generic;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    readonly List<(Rect2 R, float Gap, float Edge, Action<float, bool> Set)> _sliders = new();
    (Rect2 R, float Gap, float Edge, Action<float, bool> Set) _held;
    bool _sliding;
    float _slideV, _slideSent, _slideAt;

    void Slider(Rect2 r, float gap, Action<float, bool> set, float edge = 0f) => _sliders.Add((r, gap, edge, set));

    bool Grab(Vector2 local)
    {
        var found = _sliders.FindIndex(s => s.R.HasPoint(local));
        if (found < 0) return false;
        _held = _sliders[found];
        _sliding = true;
        _slideSent = -1f;
        _slideAt = -9f;
        return true;
    }

    void Slide(Vector2 local, bool lmb)
    {
        if (lmb) _slideV = Mathf.Clamp((local.X - _held.R.Position.X - _held.Edge) / (_held.R.Size.X - _held.Edge * 2f), 0f, 1f);
        bool send = !lmb || _held.Gap > 0f && Mathf.Abs(_slideV - _slideSent) >= 0.01f && _time - _slideAt >= _held.Gap;
        _held.Set(_slideV, send);
        if (send) (_slideSent, _slideAt) = (_slideV, _time);
        _paintKey = 0;
        _sliding = lmb;
    }
}
