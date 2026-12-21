using System;
using System.Runtime.InteropServices;
using System.Threading;

namespace Sapo;

public static class SysStats
{
    public static volatile int Cpu = -1, Gpu = -1, Ram = -1, Battery = -1;
    public static volatile bool Charging;
    static long _wanted;
    static Thread _thread;
    static readonly AutoResetEvent _wake = new(false);

    [StructLayout(LayoutKind.Sequential)]
    struct MEMORYSTATUSEX { public uint dwLength, dwMemoryLoad; public ulong a, b, c, d, e, f, g; }

    [StructLayout(LayoutKind.Sequential)]
    struct SYSTEM_POWER_STATUS { public byte AC, Flag, Percent, Saver; public int Life, Full; }

    [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle, out long kernel, out long user);
    [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX m);
    [DllImport("kernel32.dll")] static extern bool GetSystemPowerStatus(out SYSTEM_POWER_STATUS s);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhOpenQueryW(string src, IntPtr user, out IntPtr q);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhAddEnglishCounterW(IntPtr q, string path, IntPtr user, out IntPtr c);
    [DllImport("pdh.dll")] static extern uint PdhCollectQueryData(IntPtr q);
    [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhGetFormattedCounterArrayW(IntPtr c, uint fmt, ref uint size, out uint count, IntPtr buf);

    public static TimeSpan Uptime => TimeSpan.FromMilliseconds(Environment.TickCount64);

    public static void Want()
    {
        if (Environment.TickCount64 - Interlocked.Exchange(ref _wanted, Environment.TickCount64) > 15000) _wake.Set();
        if (_thread != null) return;
        _thread = new Thread(Loop) { IsBackground = true, Priority = ThreadPriority.BelowNormal, Name = "sapo-stats" };
        _thread.Start();
    }

    static void Loop()
    {
        IntPtr q = IntPtr.Zero, gpu = IntPtr.Zero;
        try
        {
            if (PdhOpenQueryW(null, IntPtr.Zero, out q) != 0 || PdhAddEnglishCounterW(q, @"\GPU Engine(*engtype_3D)\Utilization Percentage", IntPtr.Zero, out gpu) != 0) gpu = IntPtr.Zero;
            else PdhCollectQueryData(q);
        }
        catch (Exception) { gpu = IntPtr.Zero; }
        GetSystemTimes(out long i0, out long k0, out long u0);
        while (true)
        {
            Thread.Sleep(1500);
            if (Environment.TickCount64 - Interlocked.Read(ref _wanted) > 15000)
            {
                _wake.WaitOne();
                continue;
            }
            if (GetSystemTimes(out long i1, out long k1, out long u1))
            {
                long total = k1 - k0 + (u1 - u0), idle = i1 - i0;
                if (total > 0) Cpu = (int)Math.Clamp(Math.Round(100.0 * (total - idle) / total), 0, 100);
                i0 = i1; k0 = k1; u0 = u1;
            }
            var m = new MEMORYSTATUSEX { dwLength = (uint)Marshal.SizeOf<MEMORYSTATUSEX>() };
            if (GlobalMemoryStatusEx(ref m)) Ram = (int)m.dwMemoryLoad;
            if (GetSystemPowerStatus(out var p))
            {
                bool has = p.Flag != 128 && p.Flag != 255 && p.Percent <= 100;
                Battery = has ? p.Percent : -1;
                Charging = p.AC == 1;
            }
            if (gpu != IntPtr.Zero) Gpu = ReadGpu(q, gpu);
        }
    }

    static int ReadGpu(IntPtr q, IntPtr c)
    {
        if (PdhCollectQueryData(q) != 0) return -1;
        uint size = 0;
        PdhGetFormattedCounterArrayW(c, 0x200 | 0x8000, ref size, out _, IntPtr.Zero);
        if (size == 0) return 0;
        var buf = Marshal.AllocHGlobal((int)size);
        try
        {
            if (PdhGetFormattedCounterArrayW(c, 0x200 | 0x8000, ref size, out uint n, buf) != 0) return -1;
            double sum = 0;
            int step = IntPtr.Size + 16;
            for (int i = 0; i < n; i++)
            {
                var item = buf + i * step;
                if (Marshal.ReadInt32(item + IntPtr.Size) != 0) continue;
                double v = BitConverter.Int64BitsToDouble(Marshal.ReadInt64(item + IntPtr.Size + 8));
                if (v > 0 && !double.IsNaN(v)) sum += v;
            }
            return (int)Math.Clamp(Math.Round(sum), 0, 100);
        }
        finally { Marshal.FreeHGlobal(buf); }
    }
}
