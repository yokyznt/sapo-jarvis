using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    readonly struct Glyph
    {
        public readonly string S;
        public readonly float X, From;
        public readonly int Row;
        public Glyph(string s, float x, int row, float from) { S = s; X = x; Row = row; From = from; }
    }

    sealed class Verse
    {
        public readonly List<Glyph> Glyphs = new();
        public readonly List<float> Wide = new();
        public float Most;
        public int Size;
    }

    const float LyricH = 150f, LyricLead = 0.3f, SungLead = 0.08f, StripStep = 26f, StripWide = 470f, StripSide = 48f, Hush = 6f, Wave = 0.24f;
    const int LyricSize = 22;
    int _stripSize = 18;
    string _lyricColor = "portada";
    float _lyricShift, _quietT;
    readonly Dictionary<(string, int, int, int), Verse> _verses = new();
    float _lyricY, _lyricV, _liveT;
    int _lyricAt = -1;
    float _songT;
    bool _lyricsUp, _live;
    string _coverKey = "?";
    Texture2D _cover;
    Color _tint;
    bool _tinted;
    Task<(Image Img, Color? Ink)> _coverJob;

    void ReadLyricOptions()
    {
        _live = Config.GetBool("notch_letra", false);
        _lyricColor = Config.GetString("notch_letra_color", "portada");
        _stripSize = Config.GetString("notch_letra_tam", "normal") switch { "chica" => 15, "grande" => 22, _ => 18 };
        _lyricShift = Mathf.Clamp(Config.GetFloat("notch_letra_ajuste", 0f), -1.5f, 1.5f);
    }

    Color LyricInk => _live ? Red.Lerp(Colors.White, 0.15f) : Soft;

    void LyricToggle()
    {
        _live = !_live;
        _quietT = 0f;
        Config.Set("notch_letra", JsonValue.Create(_live));
        if (!_live || !NotchData.HasLyrics || !NotchData.Playing) return;
        _hover = _detail = _clickOpen = false;
        _hoverT = -1e6f;
    }

    void LyricHint(float cx, float cy, float a)
    {
        if (!_live || !NotchData.Playing || NotchData.HasLyrics) return;
        var text = _quietT < 8f ? "Buscando la letra…" : "Esta canción no trae letra";
        Mid(cx - Width(text, 11, true) * 0.5f, cy, text, new Color(Soft, a), 11, true);
    }

    Color Ink => _lyricColor == "blanco" ? Colors.White : _tinted && _lyricColor != "notch" ? _tint : Red.Lerp(Colors.White, 0.25f);

    float LyricNow => _songT + LyricLead;

    void StepSong(float dt)
    {
        float real = NotchData.Position + _lyricShift, off = real - _songT;
        if (!NotchData.Playing || Mathf.Abs(off) > 0.7f) { _songT = real; return; }
        _songT += dt * Mathf.Clamp(1f + off * 2f, 0.6f, 1.6f);
    }

    static float Sung(int i)
    {
        var (at, text) = NotchData.Lyrics[i];
        float next = i + 1 < NotchData.Lyrics.Count ? NotchData.Lyrics[i + 1].At : at + Hush;
        float want = text.Length == 0 ? next - at : 0.8f + text.Length * 0.115f;
        return Mathf.Max(0.35f, Mathf.Min(want, next - at - LyricLead + SungLead));
    }

    bool Singing()
    {
        if (!_live || !NotchData.HasLyrics || !NotchData.Playing) return false;
        float now = LyricNow;
        int i = NotchData.LyricAt(now);
        if (i < 0) return false;
        var (at, text) = NotchData.Lyrics[i];
        float next = i + 1 < NotchData.Lyrics.Count ? NotchData.Lyrics[i + 1].At : at + Hush;
        return text.Length == 0 ? next - at < Hush : now < Mathf.Min(next, at + Sung(i) + Hush);
    }

    bool StripOn(float dt, bool busy)
    {
        if (busy || _hover || Peek || TimerOn || WatchOn || _autoHide || _moving)
        {
            _liveT = 0f;
            return false;
        }
        _liveT = Singing() ? 0.6f : _liveT - dt;
        return _liveT > 0f && NotchData.HasLyrics && _live;
    }

    void StepLyrics(float dt)
    {
        StepSong(dt);
        _quietT = NotchData.HasMusic && !NotchData.HasLyrics ? _quietT + dt : 0f;
        int now = NotchData.HasLyrics ? NotchData.LyricAt(LyricNow) : -1;
        bool up = _lyricsUp && _kind is NotchKind.Detail or NotchKind.Lyric;
        _lyricsUp = false;
        if (!up || Mathf.Abs(now - _lyricY) > 3f) { _lyricY = now; _lyricV = 0f; }
        else if (_lyricY != now || _lyricV != 0f) Spring(ref _lyricY, ref _lyricV, now, 2.1f, 1f, dt);
        if (Mathf.Abs(now - _lyricY) < 0.004f && Mathf.Abs(_lyricV) < 0.05f) { _lyricY = now; _lyricV = 0f; }
        _lyricAt = now;
    }

    bool LyricRolling => _lyricY != _lyricAt;
    bool LyricLit => NotchData.HasLyrics && NotchData.Playing && _kind == NotchKind.Detail && Has(_page, "letra");

    bool Lighting => NotchData.Playing && _lyricAt >= 0 && _lyricAt < NotchData.Lyrics.Count && (NotchData.Lyrics[_lyricAt].Text.Length == 0 || LitOf(_lyricAt) < 1f + Wave);

    int LyricKey => HashCode.Combine(_lyricAt, Mathf.RoundToInt(_lyricY * 60f), _coverJob != null, _tinted, Lighting);

    static bool Joined(string text)
    {
        foreach (char ch in text) if (ch >= '\u0590' && ch < '\u1100') return true;
        return false;
    }

    static float Beat(string s) => s[0] switch { ' ' => 0.5f, ',' or ';' or ':' => 2.5f, '.' or '!' or '?' or '…' => 3f, _ => 1f };

    Verse VerseOf(string text, int size, float wide, int rows)
    {
        var key = (text, size, Mathf.RoundToInt(wide), rows);
        if (_verses.TryGetValue(key, out var hit)) return hit;
        List<string> cut;
        int least = Mathf.Max(12, size - 6);
        while (true)
        {
            cut = Split(text, size, wide, rows);
            if (size <= least || cut.TrueForAll(l => Width(l, size) <= wide)) break;
            size--;
        }
        var v = new Verse { Size = size };
        float total = 0f;
        var beats = new List<float>();
        for (int row = 0; row < cut.Count; row++)
        {
            var line = Fit(cut[row], wide, size);
            float w = Width(line, size);
            v.Wide.Add(w);
            v.Most = Mathf.Max(v.Most, w);
            if (Joined(line))
            {
                v.Glyphs.Add(new Glyph(line, 0f, row, total));
                total += line.Length;
                continue;
            }
            foreach (int at in StringInfo.ParseCombiningCharacters(line))
            {
                var s = StringInfo.GetNextTextElement(line, at);
                if (s != " ") v.Glyphs.Add(new Glyph(s, at == 0 ? 0f : Width(line[..(at + s.Length)], size) - Width(s, size), row, total));
                total += Beat(s);
            }
            total += 0.5f;
        }
        for (int i = 0; i < v.Glyphs.Count; i++)
        {
            var g = v.Glyphs[i];
            v.Glyphs[i] = new Glyph(g.S, g.X, g.Row, g.From / Mathf.Max(1f, total));
        }
        if (_verses.Count > 60) _verses.Clear();
        return _verses[key] = v;
    }

    List<string> Split(string text, int size, float wide, int rows)
    {
        if (rows < 2 || Width(text, size) <= wide) return new List<string> { text };
        int best = -1;
        float least = float.MaxValue;
        for (int i = text.IndexOf(' '); i > 0; i = text.IndexOf(' ', i + 1))
        {
            float w = Mathf.Max(Width(text[..i], size), Width(text[(i + 1)..], size));
            if (w >= least) continue;
            least = w;
            best = i;
        }
        return best < 0 ? new List<string> { text } : new List<string> { text[..best], text[(best + 1)..] };
    }

    void PaintVerse(Verse v, Vector2 at, float ax, float k, float scale, float lit, float a, float edge, float roll = 0f)
    {
        float step = Mathf.Round(v.Size * 1.24f), top = Mathf.Round(-(v.Wide.Count - 1) * step * 0.5f + v.Size * 0.36f), gone = Mathf.Min(1f, Mathf.Abs(roll));
        var ink = Ink;
        var basis = _rise;
        foreach (var g in v.Glyphs)
        {
            float x = g.X - v.Wide[g.Row] * ax, y = top + g.Row * step;
            float see = edge == float.MaxValue ? 1f : Mathf.Clamp((edge - at.X - x * scale) / 18f, 0f, 1f);
            if (see <= 0f) continue;
            float left = 0f;
            if (gone > 0f)
            {
                left = Mathf.Clamp(roll > 0f ? gone * 1.6f - (1f - g.From) * 0.6f : gone * 1.6f - g.From * 0.6f, 0f, 1f);
                left = left * left * (3f - 2f * left);
                see *= 1f - left;
                if (see <= 0.004f) continue;
            }
            float on = Mathf.Clamp((lit - g.From) / Wave, 0f, 1f), hop = 4f * on * (1f - on) * k;
            on = on * on * (3f - 2f * on);
            var p = new Vector2(x, 0f);
            _c.DrawSetTransform(basis + at + new Vector2(0f, (y - hop * 2f) * scale + left * Mathf.Sign(roll) * StripStep), 0f, Vector2.One * scale);
            if (hop > 0.03f)
                for (int glow = 5; glow <= 15; glow += 5) _c.DrawStringOutline(_font, p, g.S, HorizontalAlignment.Left, -1, v.Size, glow, new Color(ink, 0.07f * hop * a * see));
            var col = Colors.White.Lerp(ink, Mathf.Max(hop, (1f - on) * 0.4f));
            col.A = a * see * Mathf.Lerp(0.42f, 1f, on);
            _c.DrawString(_font, p, g.S, HorizontalAlignment.Left, -1, v.Size, col);
        }
        _c.DrawSetTransform(basis);
    }

    void PaintRest(Vector2 at, float lit, float a, float k)
    {
        for (int j = 0; j < 3; j++)
        {
            float on = Mathf.Clamp(lit * 3f - j, 0f, 1f), wave = 0.5f + 0.5f * Mathf.Sin(_time * 3.4f - j * 0.9f);
            _c.DrawCircle(at + new Vector2(j * 13f * k, -wave * 1.6f * k), (2.6f + on * 1.1f) * k, new Color(Colors.White.Lerp(Ink, on), a * Mathf.Lerp(0.34f, 1f, on)), true, -1f, true);
        }
    }

    float LitOf(int i) => i < _lyricAt ? 1f + Wave : i > _lyricAt ? 0f : (_songT + SungLead - NotchData.Lyrics[i].At) / Sung(i) * (1f + Wave);

    void PaintLyrics(Rect2 r, float a)
    {
        _lyricsUp = true;
        ReadCover();
        Card(r, a);
        Round(r, 12, new Color(Ink, 0.1f * a));
        var mid = r.GetCenter().Round();
        int rows = r.Size.Y >= 140f ? 2 : 1;
        float step = Mathf.Round(r.Size.Y / 3f), w = r.Size.X - 40f;
        for (int i = Mathf.Max(0, Mathf.FloorToInt(_lyricY) - 1); i <= Mathf.Min(NotchData.Lyrics.Count - 1, Mathf.CeilToInt(_lyricY) + 1); i++)
        {
            float d = i - _lyricY, far = Mathf.Abs(d);
            if (far >= 1.5f) continue;
            float k = Mathf.Clamp(1f - far, 0f, 1f);
            k = k * k * (3f - 2f * k);
            float scale = Mathf.Lerp(0.62f, 1f, k), show = a * Mathf.Lerp(0.62f, 1f, k) * Mathf.Clamp((1.5f - far) / 0.45f, 0f, 1f);
            var (at, text) = NotchData.Lyrics[i];
            float y = mid.Y + d * step, lit = LitOf(i);
            if (text.Length == 0) PaintRest(new Vector2(mid.X - 13f * scale, y), lit, show, scale);
            else PaintVerse(VerseOf(text, LyricSize, w, rows), new Vector2(mid.X, y), 0.5f, k, scale, lit, show, float.MaxValue);
            if (far > 0.1f && far < 1.1f) _hits.Add(new HitBox(new Rect2(r.Position.X, y - step * 0.5f, r.Size.X, step), () => { float to = Mathf.Max(0f, at - _lyricShift); NotchData.Seek(to); Tell("seek", null, to); }));
        }
    }

    Verse StripVerse(int i) => VerseOf(NotchData.Lyrics[i].Text, _stripSize, StripWide, 1);

    Vector2 StripLayout()
    {
        if (_lyricAt < 0 || _lyricAt >= NotchData.Lyrics.Count) return new Vector2(120f, Row);
        float w = NotchData.Lyrics[_lyricAt].Text.Length == 0 ? 30f : StripVerse(_lyricAt).Most;
        return new Vector2(Mathf.Ceil(Mathf.Max(110f, w + StripSide + 20f) * 0.5f) * 2f, Row);
    }

    void PaintStrip(Rect2 r, Vector2 c, float a)
    {
        _lyricsUp = true;
        ReadCover();
        if (_in.Docked) SlotIcon(c, a);
        else Cover(new Rect2(c - new Vector2(13f, 13f), new Vector2(26f, 26f)), a);
        float x = r.Position.X + StripSide, cy = Row * 0.5f;
        for (int i = Mathf.Max(0, Mathf.FloorToInt(_lyricY)); i <= Mathf.Min(NotchData.Lyrics.Count - 1, Mathf.CeilToInt(_lyricY)); i++)
        {
            float d = i - _lyricY, k = Mathf.Clamp(1f - Mathf.Abs(d), 0f, 1f);
            if (k <= 0f) continue;
            if (NotchData.Lyrics[i].Text.Length == 0) PaintRest(new Vector2(x + 4f, cy + d * StripStep), LitOf(i), a * k * k, 1f);
            else PaintVerse(StripVerse(i), new Vector2(x, cy), 0f, 1f, 1f, LitOf(i), a, r.End.X - 6f, d);
        }
    }

    void ReadCover()
    {
        if (_coverKey != NotchData.CoverPath && _coverJob == null)
        {
            var path = _coverKey = NotchData.CoverPath;
            _coverJob = Task.Run(() => LoadCover(path));
        }
        if (_coverJob is not { IsCompleted: true }) return;
        var (img, ink) = _coverJob.Result;
        _coverJob = null;
        _cover = img == null ? null : ImageTexture.CreateFromImage(img);
        _tinted = ink != null;
        _tint = ink ?? default;
    }

    void Cover(Rect2 r, float a)
    {
        ReadCover();
        if (_cover != null)
        {
            _c.DrawTextureRect(_cover, r, false, new Color(1f, 1f, 1f, a));
            return;
        }
        Round(r, Mathf.RoundToInt(r.Size.X * 0.2f), new Color(1f, 1f, 1f, 0.12f * a));
        Ico("music", r.GetCenter(), r.Size.X * 0.55f, new Color(Soft, a));
    }

    static Color? InkOf(Image img)
    {
        float x = 0f, y = 0f, sum = 0f, sat = 0f;
        for (int i = 4; i < img.GetWidth(); i += 8)
            for (int j = 4; j < img.GetHeight(); j += 8)
            {
                var c = img.GetPixel(i, j);
                float w = c.S * c.S * c.V;
                x += Mathf.Cos(c.H * Mathf.Tau) * w;
                y += Mathf.Sin(c.H * Mathf.Tau) * w;
                sat += c.S * w;
                sum += w;
            }
        if (sum < 12f) return null;
        return Color.FromHsv(Mathf.PosMod(Mathf.Atan2(y, x) / Mathf.Tau, 1f), Mathf.Clamp(sat / sum * 0.75f, 0.3f, 0.62f), 1f);
    }

    static (Image, Color?) LoadCover(string path)
    {
        try
        {
            if (path.Length == 0 || !File.Exists(path)) return (null, null);
            var raw = File.ReadAllBytes(path);
            if (raw.Length < 12) return (null, null);
            var img = new Image();
            var err = raw[0] == 0x89 ? img.LoadPngFromBuffer(raw) : raw[0] == 0xFF ? img.LoadJpgFromBuffer(raw) : raw[0] == 'B' ? img.LoadBmpFromBuffer(raw) : img.LoadWebpFromBuffer(raw);
            if (err != Error.Ok || img.GetWidth() < 2 || img.GetHeight() < 2) return (null, null);
            int side = Math.Min(img.GetWidth(), img.GetHeight());
            img = img.GetRegion(new Rect2I((img.GetWidth() - side) / 2, (img.GetHeight() - side) / 2, side, side));
            img.Convert(Image.Format.Rgba8);
            const int n = 192;
            const float rad = 28f;
            img.Resize(n, n, Image.Interpolation.Lanczos);
            var ink = InkOf(img);
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float dx = Mathf.Max(0f, Mathf.Max(rad - x - 0.5f, x + 0.5f - (n - rad))), dy = Mathf.Max(0f, Mathf.Max(rad - y - 0.5f, y + 0.5f - (n - rad)));
                    if (dx <= 0f || dy <= 0f) continue;
                    var c = img.GetPixel(x, y);
                    c.A *= Mathf.Clamp(rad - Mathf.Sqrt(dx * dx + dy * dy) + 0.5f, 0f, 1f);
                    img.SetPixel(x, y, c);
                }
            img.GenerateMipmaps();
            return (img, ink);
        }
        catch (Exception) { return (null, null); }
    }
}
