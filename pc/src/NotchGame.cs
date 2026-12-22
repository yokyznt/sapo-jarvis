using System;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    const float GameH = 220f, GameLong = 30f;

    struct Bug
    {
        public Vector2 P, V;
        public float Phase, Wait;
        public int Kind;
    }

    readonly Bug[] _bugs = new Bug[5];
    readonly RandomNumberGenerator _luck = new();
    float _gameT, _lickT = 1f, _popT = 1f;
    int _score, _combo, _best = -1;
    bool _playing, _over;
    Vector2 _lickAt, _popAt;
    string _popText = "";

    public int Caught { get; private set; }

    bool GameOn => _playing && _kind == NotchKind.Detail && _page == "juego";

    Rect2 Arena => new(Open(_size).Position.X + 14f, PageTop, _size.X - 28f, GameH);

    Vector2 FrogMouth => new(Arena.GetCenter().X, Arena.End.Y - 30f);

    void StartGame()
    {
        _playing = true;
        _over = false;
        _gameT = GameLong;
        _score = _combo = 0;
        _lickT = _popT = 1f;
        for (int i = 0; i < _bugs.Length; i++) Hatch(i, i * 0.25f);
    }

    void Hatch(int i, float wait)
    {
        var r = Arena;
        bool left = _luck.Randf() < 0.5f;
        int kind = i == 0 ? 2 : _luck.Randf() < 0.14f ? 1 : 0;
        float speed = (kind == 1 ? 170f : 85f) + (GameLong - _gameT) * 2.5f;
        _bugs[i] = new Bug
        {
            P = new Vector2(left ? r.Position.X + 14f : r.End.X - 14f, r.Position.Y + _luck.RandfRange(38f, 140f)),
            V = new Vector2(left ? speed : -speed, _luck.RandfRange(-40f, 40f)),
            Phase = _luck.Randf() * Mathf.Tau,
            Wait = wait,
            Kind = kind,
        };
    }

    void StepGame(float dt)
    {
        _lickT = Mathf.Min(1f, _lickT + dt / 0.22f);
        _popT = Mathf.Min(1f, _popT + dt / 0.7f);
        if (!GameOn) return;
        _gameT -= dt;
        if (_gameT <= 0f) { EndGame(); return; }
        var r = Arena;
        for (int i = 0; i < _bugs.Length; i++)
        {
            ref var b = ref _bugs[i];
            if (b.Wait > 0f) { b.Wait -= dt; continue; }
            b.Phase += dt * (b.Kind == 1 ? 9f : 5f);
            b.V.Y += Mathf.Sin(b.Phase) * 260f * dt;
            b.V.Y = Mathf.Clamp(b.V.Y, -90f, 90f);
            b.P += b.V * dt;
            if (b.P.X < r.Position.X + 12f || b.P.X > r.End.X - 12f) { b.V.X = -b.V.X; b.P.X = Mathf.Clamp(b.P.X, r.Position.X + 12f, r.End.X - 12f); }
            if (b.P.Y < r.Position.Y + 36f || b.P.Y > r.End.Y - 66f) { b.V.Y = -b.V.Y; b.P.Y = Mathf.Clamp(b.P.Y, r.Position.Y + 36f, r.End.Y - 66f); }
        }
    }

    void EndGame()
    {
        _playing = false;
        _over = true;
        Caught = Math.Max(0, _score);
        if (_score > Best) { _best = _score; Config.Set("moscas_record", JsonValue.Create(_best)); }
        _event = NotchEvent.Game;
    }

    int Best => _best >= 0 ? _best : _best = Math.Max(0, Mathf.RoundToInt(Config.GetFloat("moscas_record", 0f)));

    bool GameTap(Vector2 local)
    {
        if (!GameOn || !Arena.HasPoint(local)) return false;
        if (_lickT < 0.6f) return true;
        int hit = -1;
        float near = 24f;
        for (int i = 0; i < _bugs.Length; i++)
        {
            float d = _bugs[i].P.DistanceTo(local);
            if (_bugs[i].Wait <= 0f && d < near) (near, hit) = (d, i);
        }
        _lickT = 0f;
        _lickAt = hit >= 0 ? _bugs[hit].P : local;
        if (hit < 0) { _combo = 0; return true; }
        int kind = _bugs[hit].Kind;
        _combo = kind == 2 ? 0 : _combo + 1;
        int won = kind == 2 ? -3 : (kind == 1 ? 3 : 1) + (_combo >= 5 ? 1 : 0);
        _score = Math.Max(0, _score + won);
        _popText = won > 0 ? "+" + won : won.ToString();
        _popAt = _lickAt;
        _popT = 0f;
        Hatch(hit, _luck.RandfRange(0.2f, 0.7f));
        return true;
    }

    void PageGame(float x0, float w, float a)
    {
        var r = new Rect2(x0, PageTop, w, GameH);
        Round(r, 12, new Color(new Color("2f5a6e"), a));
        _c.DrawRect(new Rect2(r.Position.X + 12f, r.End.Y - 14f, w - 24f, 3f), new Color(new Color("4f8a5b"), a));
        float top = PageTop + 18f;
        Mid(x0 + 14f, top, _score + (_score == 1 ? " punto" : " puntos"), new Color(Colors.White, a), 14);
        Right(r.End.X - 14f, top, "Récord " + Best, new Color(1f, 1f, 1f, 0.75f * a), 12, true);
        var mouth = FrogMouth;
        if (_playing)
        {
            Rail(new Rect2(x0 + w * 0.3f, top - 2f, w * 0.4f, 4f), _gameT / GameLong, _gameT < 6f ? Warn : Red, a);
            foreach (var b in _bugs)
            {
                if (b.Wait > 0f) continue;
                if (b.Kind == 2) Wasp(b, a);
                else
                {
                    if (b.Kind == 1) _c.DrawCircle(b.P, 15f, new Color(Sun, 0.3f * a), true, -1f, true);
                    FoodArt.Draw(_c, FoodKind.Mosca, _rise + b.P, 12f, _time + b.Phase, a);
                    _c.DrawSetTransform(_rise);
                }
            }
        }
        FrogIn(new Rect2(mouth.X - 34f, r.End.Y - 58f, 68f, 46f), a, 3f);
        if (_lickT < 1f)
        {
            float k = Mathf.Sin(_lickT * Mathf.Pi);
            var tip = mouth.Lerp(_lickAt, k);
            var pink = new Color(new Color("ff7a8a"), a);
            _c.DrawLine(mouth, tip, pink, 5f, true);
            _c.DrawCircle(tip, 5f, pink, true, -1f, true);
        }
        if (_popT < 1f) Mid(_popAt.X - 8f, _popAt.Y - 14f - 16f * _popT, _popText, new Color(_popText[0] == '+' ? Tummy : Warn, a * (1f - _popT)), 15);
        if (_playing) return;
        var head = !_over ? "Atrapa moscas con la lengua" : _score > 0 && _score >= Best ? "¡Récord nuevo!" : _score == 0 ? "Ni una mosca" : "Se acabó el tiempo";
        Centered(new Rect2(x0, PageTop + 44f, w, 20f), head, new Color(Colors.White, a), 16);
        Centered(new Rect2(x0, PageTop + 66f, w, 18f), "La dorada vale 3. La avispa quita 3.", new Color(1f, 1f, 1f, 0.8f * a), 12, true);
        Chip(new Rect2(x0 + w * 0.5f - 55f, PageTop + 98f, 110f, 32f), _over ? "Otra vez" : "Jugar", true, a, StartGame);
    }

    void Wasp(Bug b, float a)
    {
        float dir = b.V.X < 0f ? -1f : 1f, flap = Mathf.Sin(_time * 60f) * 3f;
        _c.DrawCircle(b.P + new Vector2(-2f * dir, -8f + flap * 0.4f), 5f, new Color(1f, 1f, 1f, 0.45f * a), true, -1f, true);
        _c.DrawCircle(b.P + new Vector2(3f * dir, -8f - flap * 0.4f), 4f, new Color(1f, 1f, 1f, 0.45f * a), true, -1f, true);
        var ink = new Color(new Color("15110f"), a);
        for (int i = -2; i <= 2; i++) _c.DrawCircle(b.P + new Vector2(i * 4f * dir, 0f), 6.5f - Mathf.Abs(i) * 0.9f, i % 2 == 0 ? new Color(Sun, a) : ink, true, -1f, true);
        _c.DrawLine(b.P + new Vector2(-12f * dir, 0f), b.P + new Vector2(-17f * dir, 1f), ink, 2f, true);
        _c.DrawCircle(b.P + new Vector2(10f * dir, -1f), 1.6f, ink, true, -1f, true);
    }
}
