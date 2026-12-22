using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Sapo;

public static class Config
{
    public static readonly string Dir = Environment.GetEnvironmentVariable("SAPO_HOME") is { Length: > 0 } h ? h : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Sapo");
    static readonly string FilePath = Path.Combine(Dir, "config.json");
    static JsonObject _root;
    static DateTime _mtime;
    static bool _broken;

    public static bool Reload()
    {
        DateTime m;
        try { m = File.Exists(FilePath) ? File.GetLastWriteTimeUtc(FilePath) : DateTime.MinValue; }
        catch (Exception) { return false; }
        if (m == _mtime) return false;
        _mtime = m;
        _root = null;
        return true;
    }

    static JsonObject Root
    {
        get
        {
            if (_root != null) return _root;
            _broken = false;
            try
            {
                if (File.Exists(FilePath))
                {
                    _root = JsonNode.Parse(File.ReadAllText(FilePath)) as JsonObject;
                    _broken = _root == null;
                }
            }
            catch (Exception) { _root = null; _broken = true; }
            if (_broken) Godot.GD.Print($"config: {FilePath} no es JSON válido, uso valores por defecto y no lo sobrescribo");
            _root ??= new JsonObject();
            return _root;
        }
    }

    public static bool TourPending()
    {
        string Text(string section, string key)
        {
            try { return Root[section]?[key]?.GetValue<string>() ?? ""; }
            catch (Exception) { return ""; }
        }
        var tour = Text("startup", "tour");
        if (tour == "listo") return false;
        if (tour == "empezado") return true;
        if (Text("brain", "provider") == "ollama" || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("GEMINI_API_KEY"))) return false;
        try { return JsonNode.Parse(File.ReadAllText(Path.Combine(Dir, "secrets.json")))?["gemini_api_key"] == null; }
        catch (Exception) { return true; }
    }

    static JsonObject Pc
    {
        get
        {
            if (Root["pc"] is JsonObject o) return o;
            var n = new JsonObject();
            Root["pc"] = n;
            return n;
        }
    }

    public static string GetString(string key, string def)
    {
        try { return Pc[key]?.GetValue<string>() ?? def; }
        catch (Exception) { return def; }
    }

    public static JsonNode GetNode(string key)
    {
        try { return Pc[key]; }
        catch (Exception) { return null; }
    }

    public static float GetFloat(string key, float def)
    {
        try { return Pc[key]?.GetValue<float>() ?? def; }
        catch (Exception) { return def; }
    }

    public static bool GetBool(string key, bool def)
    {
        try { return Pc[key]?.GetValue<bool>() ?? def; }
        catch (Exception) { return def; }
    }

    public static (float x, float y)? GetPin()
    {
        try
        {
            if (Pc["pin"] is not JsonObject p) return null;
            return (p["x"].GetValue<float>(), p["y"].GetValue<float>());
        }
        catch (Exception) { return null; }
    }

    public static void Set(string key, JsonNode value)
    {
        Pc[key] = value;
        Save();
    }

    public static void SetPin((float x, float y)? pin)
    {
        Pc["pin"] = pin is { } p ? new JsonObject { ["x"] = p.x, ["y"] = p.y } : null;
        Save();
    }

    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";

    public static string Launcher(string godot, string project, string bin)
    {
        var vbs = Path.Combine(Dir, "iniciar.vbs");
        if (string.IsNullOrEmpty(bin) || !File.Exists(godot)) return File.Exists(vbs) ? $"wscript.exe \"{vbs}\"" : null;
        var text = string.Join("\r\n",
            "Set sh = CreateObject(\"WScript.Shell\")",
            $"sh.Environment(\"Process\")(\"SAPO_BIN\") = \"{bin}\"",
            "sh.Environment(\"Process\")(\"PYTHONUTF8\") = \"1\"",
            $"sh.Run \"\"\"{godot}\"\" --path \"\"{project.TrimEnd('\\', '/')}\"\"\", 0, False",
            "");
        try
        {
            if (!File.Exists(vbs) || File.ReadAllText(vbs) != text)
            {
                Directory.CreateDirectory(Dir);
                File.WriteAllText(vbs, text);
            }
        }
        catch (Exception) { }
        return File.Exists(vbs) ? $"wscript.exe \"{vbs}\"" : null;
    }

    public static bool CommandOk(string command)
    {
        if (string.IsNullOrWhiteSpace(command)) return false;
        var parts = new System.Collections.Generic.List<string>();
        foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(command.Trim(), "\"([^\"]*)\"|(\\S+)"))
            parts.Add(m.Groups[1].Success ? m.Groups[1].Value : m.Groups[2].Value);
        if (parts.Count == 0) return false;
        var exe = parts[0];
        var name = Path.GetFileName(exe).ToLowerInvariant();
        if (name is "wscript.exe" or "wscript") return parts.Count > 1 && File.Exists(parts[^1]);
        if (File.Exists(exe)) return true;
        return !Path.IsPathRooted(exe) && File.Exists(Path.Combine(Environment.SystemDirectory, exe));
    }

    public static string SyncStartup(string fallback)
    {
        if (!OperatingSystem.IsWindows()) return null;
        Reload();
        try
        {
            using var key = Microsoft.Win32.Registry.CurrentUser.CreateSubKey(RunKey);
            var reg = key?.GetValue("Sapo") as string;
            if (Root["startup"] is not JsonObject st)
            {
                st = new JsonObject();
                Root["startup"] = st;
            }
            string cur = null;
            bool on = reg != null;
            try { cur = st["command"]?.GetValue<string>(); }
            catch (Exception) { }
            var cmd = CommandOk(cur) ? cur.Trim() : CommandOk(fallback) ? fallback : CommandOk(reg) ? reg : null;
            bool dirty = false;
            if (cmd != null && cur != cmd) { st["command"] = cmd; dirty = true; }
            if (st["autostart"]?.GetValueKind() != JsonValueKind.True == on) { st["autostart"] = on; dirty = true; }
            if (on && cmd != null && reg != cmd) key.SetValue("Sapo", cmd);
            if (dirty) Save();
            return on ? cmd : null;
        }
        catch (Exception) { return null; }
    }

    static void Save()
    {
        var root = Root;
        if (_broken) return;
        try
        {
            Directory.CreateDirectory(Dir);
            var tmp = FilePath + ".tmp";
            File.WriteAllText(tmp, root.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
            File.Move(tmp, FilePath, true);
            _mtime = File.GetLastWriteTimeUtc(FilePath);
        }
        catch (Exception) { }
    }
}
