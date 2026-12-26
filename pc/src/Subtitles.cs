using System;
using System.Collections.Generic;

namespace Sapo;

public sealed class Subtitles
{
    public sealed class Line
    {
        public readonly List<string> Words = new();
        public readonly List<float> X = new(), At = new();
        public string Text = "";
        public float Width;
    }

    const float Lead = 0.06f, Linger = 1.3f, Pace = 0.062f;
    readonly Func<string, float> _measure;
    readonly float _wide;
    readonly Queue<string> _next = new();
    List<Line> _lines = new();
    float _t, _span;

    public Subtitles(Func<string, float> measure, float wide) => (_measure, _wide) = (measure, wide);

    public bool Voiced { get; private set; }
    public bool On => _lines.Count > 0;
    public bool Busy => On && _t < _span + 0.2f;
    public float Now => _t + Lead;

    public float Widest
    {
        get
        {
            float w = 0f;
            foreach (var l in _lines) w = Math.Max(w, l.Width);
            return w;
        }
    }

    public Line Current
    {
        get
        {
            for (int i = _lines.Count - 1; i > 0; i--) if (_lines[i].At[0] <= Now) return _lines[i];
            return On ? _lines[0] : null;
        }
    }

    public void Add(string text, float seconds)
    {
        text = (text ?? "").Trim();
        if (text.Length == 0) return;
        if (seconds > 0f)
        {
            _next.Clear();
            Start(text, seconds, true);
        }
        else if (On && !Voiced) _next.Enqueue(text);
        else if (On && Busy) _next.Enqueue(text);
        else Start(text, 0f, false);
    }

    public void Clear()
    {
        _next.Clear();
        _lines = new List<Line>();
        Voiced = false;
    }

    public void VoiceEnded()
    {
        if (!Voiced || _span - _t < 0.7f) return;
        foreach (var l in _lines)
            for (int i = l.At.Count - 1; i >= 0; i--)
                if (l.At[i] > Now) l.At[i] = float.MaxValue;
        _span = _t;
    }

    public void Step(float dt, bool talking)
    {
        if (!On) return;
        _t += dt;
        if (_next.Count > 0 && _t >= _span + 0.35f) Start(_next.Dequeue(), 0f, false);
        else if (_next.Count == 0 && !talking && _t >= _span + Linger) Clear();
    }

    static float Weight(string word)
    {
        char last = word[^1];
        return word.Length + 1f + (last is ',' or ';' or ':' ? 3f : last is '.' or '!' or '?' or '…' ? 5f : 0f);
    }

    void Start(string text, float seconds, bool voiced)
    {
        var words = text.Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
        float total = 0f, done = 0f;
        foreach (var w in words) total += Weight(w);
        _span = seconds > 0f ? seconds : Math.Max(1.2f, total * Pace);
        _t = 0f;
        Voiced = voiced;
        _lines = new List<Line>();
        Line line = null;
        foreach (var w in words)
        {
            var with = line == null ? w : line.Text + " " + w;
            if (line == null || _measure(with) > _wide)
            {
                line = new Line();
                _lines.Add(line);
                with = w;
            }
            line.X.Add(line.Text.Length == 0 ? 0f : _measure(line.Text + " "));
            line.At.Add(_span * done / total);
            line.Words.Add(w);
            line.Text = with;
            line.Width = _measure(with);
            done += Weight(w);
        }
    }
}
