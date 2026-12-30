using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using Godot;

namespace Sapo;

public static class NotchTools
{
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    [DllImport("user32.dll")] static extern bool LockWorkStation();
    [DllImport("user32.dll", EntryPoint = "PostMessageW")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);

    [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint flags);

    public static bool Awake { get; private set; }

    public static void KeepAwake(bool on)
    {
        if (SetThreadExecutionState(on ? 0x80000003u : 0x80000000u) != 0) Awake = on;
        NotchData.Rev++;
    }

    static void Keys(params byte[] vks)
    {
        foreach (var k in vks) keybd_event(k, 0, 0, UIntPtr.Zero);
        for (int i = vks.Length - 1; i >= 0; i--) keybd_event(vks[i], 0, 2, UIntPtr.Zero);
    }

    public static void Open(string target)
    {
        try { Process.Start(new ProcessStartInfo(target) { UseShellExecute = true }); }
        catch (Exception e) { GD.Print("notch: no pude abrir " + target + ": " + e.Message); }
    }

    public static void Run(string id, IntPtr window)
    {
        switch (id)
        {
            case "captura": Open("ms-screenclip:"); break;
            case "portapapeles": Keys(0x5B, 0x56); break;
            case "silenciar": Keys(0xAD); break;
            case "bajar": Keys(0xAE); break;
            case "subir": Keys(0xAF); break;
            case "escritorio": Keys(0x5B, 0x44); break;
            case "bloquear": LockWorkStation(); break;
            case "pantalla": PostMessage(window, 0x0112, (IntPtr)0xF170, (IntPtr)2); break;
            case "archivos": Open("explorer.exe"); break;
            case "tareas": Open("taskmgr.exe"); break;
            case "ajustes": Open("ms-settings:"); break;
        }
    }
}
