using System;
using System.Runtime.InteropServices;
using System.Threading;
using Godot;

namespace Sapo;

public static class Pipette
{
    delegate IntPtr Proc(int code, IntPtr w, IntPtr l);

    [StructLayout(LayoutKind.Sequential)]
    struct MSG { public IntPtr Hwnd; public uint Id; public IntPtr W, L; public uint Time; public int X, Y; public uint Extra; }

    [DllImport("user32.dll")] static extern IntPtr SetWindowsHookExW(int id, Proc f, IntPtr module, uint thread);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr h, int code, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern int GetMessageW(out MSG m, IntPtr h, uint lo, uint hi);
    [DllImport("user32.dll")] static extern UIntPtr SetTimer(IntPtr h, UIntPtr id, uint ms, IntPtr f);
    [DllImport("user32.dll")] static extern bool KillTimer(IntPtr h, UIntPtr id);
    [DllImport("user32.dll")] static extern void PostQuitMessage(int code);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
    [DllImport("gdi32.dll")] static extern uint GetPixel(IntPtr dc, int x, int y);
    [DllImport("kernel32.dll")] static extern IntPtr GetModuleHandleW(IntPtr name);

    const int Patience = 20000;
    static int _busy;
    static volatile bool _stop, _took;
    static volatile int _rgb = 0x3DDC84;
    static Proc _keep;

    public static bool On => Volatile.Read(ref _busy) == 1;
    public static int Rgb => _rgb;
    public static bool Took => _took;

    public static void Stop() => _stop = true;

    public static void Start()
    {
        if (Interlocked.CompareExchange(ref _busy, 1, 0) != 0) return;
        _stop = _took = false;
        new Thread(Work) { IsBackground = true, Name = "gotero" }.Start();
    }

    static void See()
    {
        if (!Win32.GetCursorPos(out var p)) return;
        var dc = GetDC(IntPtr.Zero);
        uint c = GetPixel(dc, p.X, p.Y);
        ReleaseDC(IntPtr.Zero, dc);
        if (c != 0xFFFFFFFF) _rgb = (int)((c & 0xFF) << 16 | c & 0xFF00 | c >> 16 & 0xFF);
    }

    static void Work()
    {
        bool down = false, chose = false;
        long start = System.Environment.TickCount64;
        _keep = (code, w, l) =>
        {
            int msg = (int)w;
            if (code < 0) return CallNextHookEx(IntPtr.Zero, code, w, l);
            if (msg is 0x201 or 0x204)
            {
                down = true;
                chose = msg == 0x201;
                return 1;
            }
            if (!down || msg is not (0x202 or 0x205)) return CallNextHookEx(IntPtr.Zero, code, w, l);
            PostQuitMessage(0);
            return 1;
        };
        var hook = SetWindowsHookExW(14, _keep, GetModuleHandleW(IntPtr.Zero), 0);
        var timer = SetTimer(IntPtr.Zero, UIntPtr.Zero, 30, IntPtr.Zero);
        try
        {
            See();
            while (hook != IntPtr.Zero && GetMessageW(out _, IntPtr.Zero, 0, 0) > 0)
            {
                if (down) continue;
                if (_stop || Win32.KeyDown(0x1B) || System.Environment.TickCount64 - start > Patience) return;
                See();
            }
            if (!chose) return;
            See();
            _took = true;
        }
        finally
        {
            KillTimer(IntPtr.Zero, timer);
            if (hook != IntPtr.Zero) UnhookWindowsHookEx(hook);
            Volatile.Write(ref _busy, 0);
        }
    }
}

public sealed partial class Notch
{
    bool _picking;
    float _pickT;

    void StepPick(float dt, ref NotchInput input)
    {
        if (Pipette.On)
        {
            _picking = true;
            if (_through || input.Kind == NotchKind.Ask) Pipette.Stop();
        }
        else if (_picking)
        {
            _picking = false;
            if (Pipette.Took)
            {
                DisplayServer.ClipboardSet(Hex(Pipette.Rgb));
                _pickT = 1.8f;
            }
        }
        _pickT -= dt;
        if ((_picking || _pickT > 0f) && input.Kind != NotchKind.Ask) input.Kind = NotchKind.Pick;
    }

    static string Hex(int rgb) => "#" + rgb.ToString("X6");

    void PaintPick(Rect2 r, Vector2 c, float a)
    {
        int rgb = Pipette.Rgb;
        var col = new Color((rgb >> 16 & 255) / 255f, (rgb >> 8 & 255) / 255f, (rgb & 255) / 255f, a);
        _c.DrawCircle(c, 10f, new Color(1f, 1f, 1f, 0.35f * a), true, -1f, true);
        _c.DrawCircle(c, 8.5f, col, true, -1f, true);
        Mid(c.X + 20f, Row * 0.5f, Hex(rgb), new Color(Colors.White, a), 15);
        bool done = !_picking && _pickT > 0f;
        Right(r.End.X - 14f, Row * 0.5f, done ? "Copiado" : "clic copia, Esc cancela", new Color(done ? Tummy : Soft, a), 12, true);
    }
}
