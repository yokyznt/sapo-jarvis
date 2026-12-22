using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using Godot;

namespace Sapo;

public partial class Frog
{
    const string ReleaseApi = "https://api.github.com/repos/yokyznt/sapo-jarvis/releases/latest";
    float _updT = 90f;
    volatile string _updReady;
    volatile bool _updBusy;

    static string UpdateDir => Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.LocalApplicationData), "Sapo", "updates");

    static Version CurrentVersion()
    {
        foreach (var a in OS.GetCmdlineUserArgs())
            if (a.StartsWith("--as-version=") && ParseTag(a[13..]) is { } forced) return forced;
        try
        {
            var v = FileVersionInfo.GetVersionInfo(OS.GetExecutablePath()).ProductVersion;
            if (Version.TryParse(v, out var p)) return Norm(p);
        }
        catch (Exception) { }
        return new Version(0, 0, 0);
    }

    static Version Norm(Version v) => new(v.Major, v.Minor, Math.Max(0, v.Build));

    public static Version ParseTag(string tag) => Version.TryParse((tag ?? "").Trim().TrimStart('v', 'V').Split('-', '+')[0], out var v) ? Norm(v) : null;

    public static bool IsNewer(Version remote, Version local) => remote != null && local != null && remote > local;

    void TickUpdate(float dt)
    {
        if (!Exported || !Config.GetBool("auto_update", true)) return;
        if (_updReady != null)
        {
            if (!_desk.GameRunning && !_speaking && !_chatOpen && !_menuOpen && _state != State.Held) ApplyUpdate();
            return;
        }
        _updT -= dt;
        if (_updT > 0f || _updBusy) return;
        _updT = 6f * 3600f;
        _updBusy = true;
        var cur = CurrentVersion();
        var dir = UpdateDir;
        Task.Run(() => CheckUpdate(cur, dir));
    }

    async Task CheckUpdate(Version cur, string dir)
    {
        try
        {
            using var http = new System.Net.Http.HttpClient { Timeout = TimeSpan.FromMinutes(15) };
            http.DefaultRequestHeaders.UserAgent.ParseAdd("Sapo-Jarvis/" + cur);
            var rel = JsonNode.Parse(await http.GetStringAsync(ReleaseApi));
            var tag = ParseTag((string)rel?["tag_name"]);
            if (!IsNewer(tag, cur) || rel["assets"] is not JsonArray assets) return;
            foreach (var a in assets)
            {
                var name = (string)a?["name"] ?? "";
                var url = (string)a?["browser_download_url"];
                if (url == null || !name.StartsWith("Sapo-Setup-", StringComparison.OrdinalIgnoreCase) || !name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) continue;
                long size = (long?)a["size"] ?? -1;
                Directory.CreateDirectory(dir);
                foreach (var old in Directory.GetFiles(dir))
                    if (Path.GetFileName(old) != name) try { File.Delete(old); } catch (IOException) { }
                var path = Path.Combine(dir, name);
                if (!File.Exists(path) || new FileInfo(path).Length != size)
                {
                    var part = path + ".part";
                    await using (var s = await http.GetStreamAsync(url))
                    await using (var f = File.Create(part))
                        await s.CopyToAsync(f);
                    if (size > 0 && new FileInfo(part).Length != size) { File.Delete(part); return; }
                    File.Move(part, path, true);
                }
                if (!DigestOk(path, (string)a["digest"])) { File.Delete(path); return; }
                GD.Print($"actualización: lista la {tag}");
                _updReady = path;
                return;
            }
        }
        catch (Exception e) { GD.Print("actualización: " + e.Message); }
        finally { _updBusy = false; }
    }

    static bool DigestOk(string path, string digest)
    {
        if (string.IsNullOrEmpty(digest) || !digest.StartsWith("sha256:")) return false;
        using var f = File.OpenRead(path);
        return Convert.ToHexString(SHA256.HashData(f)).Equals(digest[7..], StringComparison.OrdinalIgnoreCase);
    }

    void ApplyUpdate()
    {
        var path = _updReady;
        _updReady = null;
        try
        {
            Process.Start(new ProcessStartInfo(path, "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE=1") { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.GetDirectoryName(path) });
            GD.Print("actualización: instalando " + Path.GetFileName(path));
            StopCore();
            GetTree().Quit();
        }
        catch (Exception e) { GD.Print("actualización: no pude instalar: " + e.Message); }
    }
}
