using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using Godot;

namespace Sapo;

public readonly record struct Win(IntPtr Hwnd, Rect2I Rect, bool Maximized);
public readonly record struct Platform(IntPtr Hwnd, int Y, int X0, int X1);
public readonly record struct MonitorArea(Rect2I Monitor, Rect2I Work, bool Primary);

public sealed class Desktop
{
    static readonly HashSet<string> ShellClasses = new()
    {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow"
    };

    static readonly HashSet<string> OverlayProcesses = new(StringComparer.OrdinalIgnoreCase)
    {
        "seelen-ui.exe", "Rainmeter.exe", "RocketDock.exe", "ObjectDock.exe", "Nexus.exe", "Winstep Nexus.exe", "TranslucentTB.exe", "Lively.exe", "wallpaper32.exe", "wallpaper64.exe", "PowerToys.MouseHighlighter.exe", "nvcontainer.exe", "NVIDIA Overlay.exe"
    };

    static readonly HashSet<string> GameProcesses = new(StringComparer.OrdinalIgnoreCase)
    {
        "FortniteClient-Win64-Shipping.exe", "FortniteClient-Win64-Shipping_EAC_EOS.exe", "RobloxPlayerBeta.exe", "VALORANT-Win64-Shipping.exe", "cs2.exe", "Minecraft.Windows.exe"
    };

    public readonly IntPtr Self;
    public readonly List<MonitorArea> Areas;
    public Rect2I Bounds;
    public readonly List<Win> Windows = new();
    public readonly List<Platform> Platforms = new();
    public readonly List<Platform> Bars = new();
    public bool GameRunning { get; private set; }
    public bool GameKnown { get; private set; }
    public static (int Mon, float From, float To)? FakeGame;
    static readonly long Born = System.Environment.TickCount64;
    public Rect2I? GameMonitor { get; private set; }
    readonly uint _selfPid;

    public Desktop(IntPtr self, List<MonitorArea> areas)
    {
        Self = self;
        Areas = areas;
        Bounds = Union(areas, new List<Rect2I>());
        Win32.GetWindowThreadProcessId(self, out _selfPid);
    }

    public static List<MonitorArea> Monitors()
    {
        var list = new List<MonitorArea>();
        Win32.EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (IntPtr h, IntPtr _, ref Win32.RECT _, IntPtr _) =>
        {
            var info = new Win32.MONITORINFO { cbSize = Marshal.SizeOf<Win32.MONITORINFO>() };
            if (Win32.GetMonitorInfo(h, ref info))
                list.Add(new MonitorArea(ToRect(info.rcMonitor), SafeArea(info.rcMonitor, info.rcWork), (info.dwFlags & 1) != 0));
            return true;
        }, IntPtr.Zero);
        return list;
    }

    public static Rect2I SafeArea(Win32.RECT mon, Win32.RECT work)
    {
        var w = work;
        for (uint edge = 0; edge < 4; edge++)
        {
            var d = new Win32.APPBARDATA { cbSize = Marshal.SizeOf<Win32.APPBARDATA>(), uEdge = edge, rc = mon };
            if (Win32.SHAppBarMessage(0xB, ref d) == IntPtr.Zero) continue;
            if (edge == 0) w.Left = Math.Max(w.Left, mon.Left + 2);
            if (edge == 1) w.Top = Math.Max(w.Top, mon.Top + 2);
            if (edge == 2) w.Right = Math.Min(w.Right, mon.Right - 2);
            if (edge == 3) w.Bottom = Math.Min(w.Bottom, mon.Bottom - 2);
        }
        return ToRect(w);
    }

    public bool AutoBarShown()
    {
        foreach (var b in Bars)
            foreach (var a in Areas)
                if (a.Monitor.End.Y - a.Work.End.Y <= 2 && b.X0 >= a.Monitor.Position.X && b.X0 < a.Monitor.End.X && b.Y > a.Monitor.Position.Y && b.Y < a.Monitor.End.Y) return true;
        return false;
    }

    public static Rect2I Reach(MonitorArea a)
    {
        var m = a.Monitor;
        var w = a.Work;
        int l = w.Position.X - m.Position.X <= 2 ? w.Position.X : m.Position.X;
        int t = w.Position.Y - m.Position.Y <= 2 ? w.Position.Y : m.Position.Y;
        int r = m.End.X - w.End.X <= 2 ? w.End.X : m.End.X;
        int b = m.End.Y - w.End.Y <= 2 ? w.End.Y : m.End.Y;
        return new Rect2I(l, t, r - l, b - t);
    }

    public bool InBarStrip(Vector2I p)
    {
        foreach (var a in Areas)
            if (a.Monitor.HasPoint(p)) return !a.Work.HasPoint(p);
        return false;
    }

    public bool SyncMonitors()
    {
        var now = Monitors();
        if (now.Count == 0 || System.Linq.Enumerable.SequenceEqual(now, Areas)) return false;
        Areas.Clear();
        Areas.AddRange(now);
        GD.Print($"monitores cambiaron: {string.Join(" ", now.ConvertAll(m => m.Work.ToString()))}");
        return true;
    }

    public void Refresh(int minTopGap)
    {
        Windows.Clear();
        Bars.Clear();
        Win32.EnumWindows((h, _) =>
        {
            var w = Describe(h);
            if (w.HasValue) Windows.Add(w.Value);
            else TryBar(h);
            return true;
        }, IntPtr.Zero);
        BuildPlatforms(minTopGap);
        DetectGame();
    }

    public List<Rect2I> Busy()
    {
        var list = new List<Rect2I>();
        foreach (var a in Areas)
            if (GameRunning && GameMonitor == a.Monitor || FullscreenOn(a.Monitor)) list.Add(a.Monitor);
        return list;
    }

    public static Rect2I Union(List<MonitorArea> areas, List<Rect2I> skip)
    {
        Rect2I? r = null;
        foreach (var a in areas)
        {
            if (skip.Contains(a.Monitor)) continue;
            r = r is { } u ? u.Merge(a.Work) : a.Work;
        }
        return r ?? new Rect2I();
    }

    public bool Allowed(MonitorArea a) => Bounds.Encloses(a.Work);

    public bool FullscreenOn(Rect2I mon)
    {
        foreach (var w in Windows)
        {
            if (!w.Rect.Intersects(mon)) continue;
            if (w.Maximized) return false;
            var r = w.Rect;
            bool covers = r.Position.X <= mon.Position.X && r.Position.Y <= mon.Position.Y && r.End.X >= mon.End.X && r.End.Y >= mon.End.Y;
            int overhang = Math.Max(Math.Max(mon.Position.X - r.Position.X, mon.Position.Y - r.Position.Y), Math.Max(r.End.X - mon.End.X, r.End.Y - mon.End.Y));
            if (covers && overhang <= 2) return true;
        }
        return false;
    }

    public MonitorArea AreaAt(Vector2 p)
    {
        MonitorArea best = Areas[0];
        float bd = float.MaxValue;
        foreach (var a in Areas)
        {
            if (!Allowed(a)) continue;
            var w = a.Work;
            float dx = Mathf.Max(0f, Mathf.Max(w.Position.X - p.X, p.X - w.End.X));
            float dy = Mathf.Max(0f, Mathf.Max(w.Position.Y - p.Y, p.Y - w.End.Y));
            float d = dx * dx + dy * dy;
            if (d < bd) { bd = d; best = a; }
        }
        return best;
    }

    public Platform Floor(MonitorArea a) => new(IntPtr.Zero, a.Work.End.Y, a.Work.Position.X, a.Work.End.X);

    public static Rect2I ToRect(Win32.RECT r) => new(r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top);

    public static Rect2I? BoundsOf(IntPtr h)
    {
        if (!Win32.IsWindow(h) || !Win32.IsWindowVisible(h) || Win32.IsIconic(h)) return null;
        if (Win32.DwmGetWindowAttribute(h, 9, out Win32.RECT r, Marshal.SizeOf<Win32.RECT>()) == 0) return ToRect(r);
        return Win32.GetWindowRect(h, out var g) ? ToRect(g) : null;
    }

    public static Vector2I? OuterPosition(IntPtr h) => Win32.GetWindowRect(h, out var r) ? new Vector2I(r.Left, r.Top) : null;

    public static string ClassOf(IntPtr h)
    {
        var sb = new StringBuilder(128);
        Win32.GetClassName(h, sb, sb.Capacity);
        return sb.ToString();
    }

    public static string ProcessName(IntPtr h)
    {
        Win32.GetWindowThreadProcessId(h, out var pid);
        var p = Win32.OpenProcess(0x1000, false, pid);
        if (p == IntPtr.Zero) return "";
        try
        {
            var sb = new StringBuilder(512);
            int size = sb.Capacity;
            return Win32.QueryFullProcessImageName(p, 0, sb, ref size) ? System.IO.Path.GetFileName(sb.ToString()) : "";
        }
        finally { Win32.CloseHandle(p); }
    }

    Win? Describe(IntPtr h)
    {
        if (h == Self || !Win32.IsWindowVisible(h) || Win32.IsIconic(h)) return null;
        Win32.GetWindowThreadProcessId(h, out var pid);
        if (pid == _selfPid) return null;
        if (Win32.DwmGetWindowAttribute(h, 14, out int cloaked, 4) == 0 && cloaked != 0) return null;
        long ex = (long)Win32.GetWindowLongPtr(h, Win32.GWL_EXSTYLE);
        if ((ex & Win32.WS_EX_TOOLWINDOW) != 0 && (ex & Win32.WS_EX_APPWINDOW) == 0) return null;
        if ((ex & 0x08000000L) != 0 && (ex & 0x8L) != 0) return null;
        if (OverlayProcesses.Contains(ProcessName(h))) return null;
        if (Win32.GetWindowTextLength(h) == 0) return null;
        if (ShellClasses.Contains(ClassOf(h))) return null;
        var r = BoundsOf(h);
        if (r is not { } rect || rect.Size.X < 120 || rect.Size.Y < 60) return null;
        return new Win(h, rect, Win32.IsZoomed(h));
    }

    public bool IsBar(IntPtr h)
    {
        foreach (var b in Bars) if (b.Hwnd == h) return true;
        return false;
    }

    void TryBar(IntPtr h)
    {
        if (!Win32.IsWindowVisible(h)) return;
        var cls = ClassOf(h);
        if (cls != "Shell_TrayWnd" && cls != "Shell_SecondaryTrayWnd") return;
        if (BoundsOf(h) is not { } r) return;
        foreach (var a in Areas)
        {
            var m = a.Monitor;
            if (!Allowed(a) || r.GetCenter().X < m.Position.X || r.GetCenter().X >= m.End.X) continue;
            if (r.Position.Y <= m.Position.Y + m.Size.Y / 2 || r.Position.Y >= m.End.Y - 4) continue;
            int x0 = Math.Max(r.Position.X, m.Position.X), x1 = Math.Min(r.End.X, m.End.X);
            if (x1 - x0 >= 60) Bars.Add(new Platform(h, r.Position.Y, x0, x1));
        }
    }

    void BuildPlatforms(int minTopGap)
    {
        Platforms.Clear();
        foreach (var a in Areas)
            if (Allowed(a)) Platforms.Add(Floor(a));
        Platforms.AddRange(Bars);
        for (int i = 0; i < Windows.Count; i++)
        {
            var w = Windows[i];
            int y = w.Rect.Position.Y;
            var area = AreaAt(new Vector2(w.Rect.Position.X + w.Rect.Size.X * 0.5f, y + 1));
            var Work = area.Work;
            if (!Allowed(area) || !Work.HasPoint(new Vector2I(Math.Clamp(w.Rect.Position.X + w.Rect.Size.X / 2, Work.Position.X, Work.End.X - 1), y))) continue;
            if (y < Work.Position.Y + minTopGap || y >= Work.End.Y - 4) continue;
            var segs = new List<(int a, int b)> { (Math.Max(w.Rect.Position.X, Work.Position.X), Math.Min(w.Rect.End.X, Work.End.X)) };
            for (int j = 0; j < i && segs.Count > 0; j++)
            {
                var o = Windows[j].Rect;
                if (o.Position.Y > y - 2 || o.End.Y < y - 2) continue;
                segs = Subtract(segs, o.Position.X, o.End.X);
            }
            foreach (var (a, b) in segs)
                if (b - a >= 60) Platforms.Add(new Platform(w.Hwnd, y, a, b));
        }
    }

    static List<(int a, int b)> Subtract(List<(int a, int b)> segs, int x0, int x1)
    {
        var res = new List<(int a, int b)>();
        foreach (var (a, b) in segs)
        {
            if (x1 <= a || x0 >= b) { res.Add((a, b)); continue; }
            if (x0 > a) res.Add((a, x0));
            if (x1 < b) res.Add((x1, b));
        }
        return res;
    }

    public bool PointCovered(Vector2I p, int uptoIndex)
    {
        for (int j = 0; j < uptoIndex && j < Windows.Count; j++)
            if (Windows[j].Rect.HasPoint(p)) return true;
        return false;
    }

    void DetectGame()
    {
        GameRunning = GameKnown = false;
        GameMonitor = null;
        if (FakeGame is { } fk)
        {
            float t = (System.Environment.TickCount64 - Born) / 1000f;
            if (t >= fk.From && t < fk.To && fk.Mon < Areas.Count)
            {
                GameRunning = GameKnown = true;
                GameMonitor = Areas[fk.Mon].Monitor;
            }
            return;
        }
        var fg = Win32.GetForegroundWindow();
        if (fg == IntPtr.Zero || fg == Self) return;
        if (ShellClasses.Contains(ClassOf(fg))) return;
        var mon = Win32.MonitorFromWindow(fg, 2);
        var info = new Win32.MONITORINFO { cbSize = Marshal.SizeOf<Win32.MONITORINFO>() };
        if (!Win32.GetMonitorInfo(mon, ref info)) return;
        bool known = GameProcesses.Contains(ProcessName(fg));
        bool fullscreen = false;
        if (Win32.GetWindowRect(fg, out var r))
        {
            var m = info.rcMonitor;
            bool covers = r.Left <= m.Left && r.Top <= m.Top && r.Right >= m.Right && r.Bottom >= m.Bottom;
            int overhang = Math.Max(Math.Max(m.Left - r.Left, m.Top - r.Top), Math.Max(r.Right - m.Right, r.Bottom - m.Bottom));
            fullscreen = !Win32.IsZoomed(fg) && covers && overhang <= 2;
        }
        fullscreen = fullscreen || Win32.FullscreenState();
        if (!known && !fullscreen) return;
        GameRunning = true;
        GameKnown = known;
        GameMonitor = ToRect(info.rcMonitor);
    }
}
