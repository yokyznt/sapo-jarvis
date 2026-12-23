using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Godot;

namespace Sapo;

public sealed class Spots
{
    public static readonly Vector2[] Points = { new(0f, 0f), new(0.5f, 0f), new(1f, 0f), new(0f, 0.5f), new(1f, 0.5f), new(0f, 1f), new(0.5f, 1f), new(1f, 1f) };
    const float Inset = 26f;

    readonly List<(IntPtr Hwnd, Vector2I At, float Scale)> _dots = new();
    int _on = -1;
    Color _accent;

    public static Vector2 At(Rect2I mon, int point) => (Vector2)mon.Position + Vector2.One * Inset + ((Vector2)mon.Size - Vector2.One * Inset * 2f) * Points[point];

    public static (int Area, int Point) Nearest(List<MonitorArea> areas, Vector2 cur)
    {
        int area = -1, point = 0;
        float best = float.MaxValue;
        for (int i = 0; i < areas.Count; i++)
        {
            var m = areas[i].Monitor;
            float d = cur.DistanceSquaredTo(cur.Clamp((Vector2)m.Position, (Vector2)m.End - Vector2.One));
            if (d < best) { best = d; area = i; }
        }
        if (area < 0) return (area, point);
        best = float.MaxValue;
        for (int i = 0; i < Points.Length; i++)
        {
            float d = cur.DistanceSquaredTo(At(areas[area].Monitor, i));
            if (d < best) { best = d; point = i; }
        }
        return (area, point);
    }

    public void Show(List<MonitorArea> areas, Vector2 cur, Color accent)
    {
        if (_dots.Count == 0)
        {
            _on = -1;
            _accent = accent;
            foreach (var a in areas)
                for (int i = 0; i < Points.Length; i++)
                {
                    float scale = Mathf.Max(1f, a.Monitor.Size.Y / 1080f);
                    var h = CreateWindowExW(0x80 | 0x08000000 | 0x80000 | 0x28, "STATIC", null, 0x80000000, 0, 0, 1, 1, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
                    _dots.Add((h, (Vector2I)At(a.Monitor, i).Round(), scale));
                    Paint(_dots.Count - 1, false);
                    Win32.ShowWindow(h, Win32.SW_SHOWNOACTIVATE);
                }
        }
        var (area, point) = Nearest(areas, cur);
        int on = area < 0 ? -1 : area * Points.Length + point;
        if (on == _on || on >= _dots.Count) return;
        if (_on >= 0) Paint(_on, false);
        if (on >= 0) Paint(on, true);
        _on = on;
    }

    public void Hide()
    {
        foreach (var d in _dots) DestroyWindow(d.Hwnd);
        _dots.Clear();
    }

    void Paint(int index, bool on)
    {
        var (hwnd, at, scale) = _dots[index];
        float radius = (on ? 11f : 5f) * scale, ring = 2f * scale;
        int side = Mathf.CeilToInt((radius + ring) * 2f) + 2;
        var fill = on ? _accent : new Color(1f, 1f, 1f, 0.9f);
        var px = new int[side * side];
        for (int y = 0; y < side; y++)
            for (int x = 0; x < side; x++)
            {
                float d = new Vector2(x + 0.5f - side * 0.5f, y + 0.5f - side * 0.5f).Length();
                float core = Mathf.Clamp(radius - d + 0.5f, 0f, 1f) * fill.A;
                float a = core + Mathf.Clamp(radius + ring - d + 0.5f, 0f, 1f) * 0.45f * (1f - core);
                px[y * side + x] = (int)((uint)(a * 255f) << 24 | (uint)(fill.R * core * 255f) << 16 | (uint)(fill.G * core * 255f) << 8 | (uint)(fill.B * core * 255f));
            }
        var info = new BITMAPINFOHEADER { biSize = 40, biWidth = side, biHeight = -side, biPlanes = 1, biBitCount = 32 };
        var dc = CreateCompatibleDC(IntPtr.Zero);
        var bmp = CreateDIBSection(dc, ref info, 0, out var bits, IntPtr.Zero, 0);
        if (bmp != IntPtr.Zero)
        {
            Marshal.Copy(px, 0, bits, px.Length);
            var old = SelectObject(dc, bmp);
            var to = new Win32.POINT { X = at.X - side / 2, Y = at.Y - side / 2 };
            var size = new Win32.POINT { X = side, Y = side };
            var from = new Win32.POINT();
            uint blend = 0x01FF0000;
            UpdateLayeredWindow(hwnd, IntPtr.Zero, ref to, ref size, dc, ref from, 0, ref blend, 2);
            SelectObject(dc, old);
            DeleteObject(bmp);
        }
        DeleteDC(dc);
    }

    [StructLayout(LayoutKind.Sequential)]
    struct BITMAPINFOHEADER
    {
        public int biSize, biWidth, biHeight;
        public short biPlanes, biBitCount;
        public int biCompression, biSizeImage, biXPelsPerMeter, biYPelsPerMeter, biClrUsed, biClrImportant, colors;
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateWindowExW(uint ex, string cls, string title, uint style, int x, int y, int w, int h, IntPtr parent, IntPtr menu, IntPtr inst, IntPtr param);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr screen, ref Win32.POINT to, ref Win32.POINT size, IntPtr dc, ref Win32.POINT from, uint key, ref uint blend, uint flags);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr dc, ref BITMAPINFOHEADER info, uint usage, out IntPtr bits, IntPtr section, uint offset);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
}
