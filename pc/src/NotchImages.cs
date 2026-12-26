using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    sealed record Pic(ImageTexture Tex, string Title, string Link);
    sealed record Album(string About, List<(Image Img, string Title, string Link)> Rows);

    const float PicGap = 8f, PicPad = 14f;
    volatile Album _album;
    List<Pic> _pics = new();
    string _about = "";
    float _picsT, _picsAge;
    int _picsRev;

    public bool Pictures => _pics.Count > 0 && _picsT > 0f;

    int PicCols => _pics.Count <= 3 ? _pics.Count : _pics.Count is 5 or 6 ? 3 : 4;
    Vector2 PicSize => PicCols <= 3 ? new Vector2(204f, 136f) : new Vector2(162f, 108f);

    public void ShowPictures(JsonElement root)
    {
        static string S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
        if (!root.TryGetProperty("items", out var items) || items.ValueKind != JsonValueKind.Array) return;
        var about = S(root, "query");
        var rows = new List<(string File, string Title, string Link)>();
        foreach (var it in items.EnumerateArray())
            if (rows.Count < 8 && it.ValueKind == JsonValueKind.Object) rows.Add((S(it, "file"), S(it, "title"), S(it, "link")));
        Task.Run(() =>
        {
            var ready = new List<(Image, string, string)>();
            foreach (var (file, title, link) in rows)
            {
                try
                {
                    var img = new Image();
                    if (img.LoadJpgFromBuffer(System.IO.File.ReadAllBytes(file)) != Error.Ok) continue;
                    img.GenerateMipmaps();
                    ready.Add((img, title, link));
                }
                catch (Exception e) when (e is System.IO.IOException or UnauthorizedAccessException or ArgumentException) { }
            }
            if (ready.Count > 0) _album = new Album(about, ready);
        });
    }

    void DropPictures()
    {
        foreach (var p in _pics) p.Tex.Dispose();
        _pics = new List<Pic>();
    }

    void StepPictures(float dt)
    {
        var album = _album;
        if (album != null)
        {
            _album = null;
            DropPictures();
            foreach (var (img, title, link) in album.Rows)
            {
                _pics.Add(new Pic(ImageTexture.CreateFromImage(img), title, link));
                img.Dispose();
            }
            _about = album.About;
            _picsT = _in.Game ? 12f : 25f;
            _picsAge = 0f;
            _picsRev++;
        }
        if (_pics.Count == 0) return;
        if (_kind == NotchKind.Images)
        {
            _picsAge += dt;
            if (!_hover && _in.Under == NotchKind.Idle) _picsT -= dt;
        }
        else if (_picsT <= 0f) DropPictures();
    }

    Vector2 PicturesLayout()
    {
        int cols = Mathf.Max(1, PicCols), rows = Mathf.Max(1, (_pics.Count + cols - 1) / cols);
        float w = cols * PicSize.X + (cols - 1) * PicGap + PicPad * 2f;
        return new Vector2(Mathf.Clamp(w, 440f, W - 4f), Row + rows * (PicSize.Y + PicGap) + PicPad - PicGap);
    }

    void PaintPictures(Rect2 r, Vector2 c, float a)
    {
        var x = new Rect2(r.End.X - 34f, 6f, 28f, Row - 12f);
        var head = new Rect2(r.Position, new Vector2(r.Size.X - 34f, Row));
        switch (_in.Under)
        {
            case NotchKind.Listening: PaintListening(head, c, a); break;
            case NotchKind.Thinking: PaintThinking(head, c, a); break;
            case NotchKind.Speaking or NotchKind.Say: PaintText(head, c, a); break;
            default:
                Ico("image", c, 17f, new Color(Red, a));
                var count = _pics.Count == 1 ? "1 imagen" : _pics.Count + " imágenes";
                float cw = Width(count, 12, true);
                Mid(c.X + 20f, Row * 0.5f, Fit(_about, head.End.X - cw - 24f - c.X - 20f, 15), new Color(Colors.White, a), 15);
                Mid(head.End.X - cw - 6f, Row * 0.5f, count, new Color(Soft, a), 12, true);
                break;
        }
        Hit(x, () => _picsT = 0f, a, 8);
        Ico("x", x.GetCenter(), 15f, new Color(Soft, a));
        int cols = PicCols;
        var size = PicSize;
        for (int i = 0; i < _pics.Count; i++)
        {
            int row = i / cols, inRow = Mathf.Min(cols, _pics.Count - row * cols);
            float x0 = r.GetCenter().X - (inRow * size.X + (inRow - 1) * PicGap) * 0.5f;
            var box = new Rect2(new Vector2(x0 + (i % cols) * (size.X + PicGap), Row + row * (size.Y + PicGap)), size);
            var pic = _pics[i];
            bool hot = Hit(box, () => { if (pic.Link.StartsWith("https://")) NotchTools.Open(pic.Link); }, 0f);
            float t = Mathf.Clamp((_picsAge - 0.1f - i * 0.07f) / 0.34f, 0f, 1f);
            if (t <= 0f) continue;
            float u = t - 1f, pop = 1f + 2.4f * u * u * u + 1.4f * u * u;
            var at = new Rect2(box.GetCenter() - size * 0.5f * pop, size * pop);
            if (hot) at = at.Grow(3f);
            Photo(pic.Tex, at, 10f, a * Mathf.Min(1f, t * 2f));
            if (!hot) continue;
            var foot = new Rect2(at.Position.X, at.End.Y - 26f, at.Size.X, 26f);
            _mini.BgColor = new Color(0f, 0f, 0f, 0.78f * a);
            _mini.SetCornerRadiusAll(0);
            _mini.CornerRadiusBottomLeft = _mini.CornerRadiusBottomRight = 10;
            _c.DrawStyleBox(_mini, foot);
            _mini.SetCornerRadiusAll(7);
            Mid(foot.Position.X + 9f, foot.GetCenter().Y, Fit(pic.Title, foot.Size.X - 18f, 12), new Color(Colors.White, a), 12, true);
        }
    }

    readonly Vector2[] _photo = new Vector2[28], _photoUv = new Vector2[28];

    void Photo(Texture2D tex, Rect2 r, float round, float a)
    {
        if (r.Size.Y < 8f) return;
        round = Mathf.Min(round, r.Size.Y * 0.4f);
        for (int k = 0; k < 4; k++)
        {
            var mid = new Vector2(k is 0 or 3 ? r.Position.X + round : r.End.X - round, k < 2 ? r.Position.Y + round : r.End.Y - round);
            for (int i = 0; i < 7; i++)
            {
                float ang = Mathf.Pi * (1f + k * 0.5f) + Mathf.Pi * 0.5f * i / 6f;
                var p = mid + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * round;
                _photo[k * 7 + i] = p;
                _photoUv[k * 7 + i] = (p - r.Position) / r.Size;
            }
        }
        _c.DrawColoredPolygon(_photo, new Color(1f, 1f, 1f, a), _photoUv, tex);
    }
}
