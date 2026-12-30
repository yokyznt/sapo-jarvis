using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public sealed record NotchNotice(long Id, string App, string Title, string Text, DateTime At);

public sealed record NotchReminder(string Id, string Text, DateTime Due, string Repeat);

public sealed record NotchHour(string At, int Temp, int Rain, string Icon);

public sealed record NotchSky(string Place, int Temp, int Feels, int Humidity, int Wind, string Sky, string Icon, int Max, int Min, int Rain, List<NotchHour> Hours);

public sealed record NotchClip(string Id, string Text, int Size, DateTime At);

public sealed record NotchApp(string Id, string Name, bool Active, int Volume, bool Muted, string Output, bool Pinned = false, bool Own = false);

public sealed record NotchOut(string Id, string Name, bool Default, string Label = "")
{
    public string Short => Label.Length > 0 ? Label : Name;
}

public readonly record struct NotchLine(float At, string Text);

public sealed record NotchNote(string Id, string Text, bool Long, DateTime At);

public sealed record NotchBattery(string Name, int Level, string Kind);

public static class NotchData
{
    public static string Title = "", Artist = "", App = "", CoverPath = "";
    public static bool Playing;
    public static float Length;
    public static NotchSky Sky;
    public static List<NotchNotice> Notices = new();
    public static List<NotchReminder> Reminders = new();
    public static List<NotchClip> Clips = new();
    public static bool ClipsOff, HasAudio;
    public static List<NotchApp> Apps = new();
    public static List<NotchOut> Outs = new();
    public static List<NotchBattery> Batteries = new();
    public static List<NotchLine> Lyrics = new();
    public static List<NotchNote> Notes = new();
    public static bool MicOff;
    public static int Bright = -1;
    public static int DayTotal;
    public static List<(string Name, int Min)> DayApps = new(), Week = new();
    static string _lyricsOf = "";
    public static int Rev;
    static float _pos;
    static ulong _at;

    public static bool HasMusic => Title.Length > 0;
    public static bool HasLyrics => Lyrics.Count > 0 && _lyricsOf == Title + "|" + Artist;
    public static bool Player => App is not ("" or "Chrome" or "Edge" or "Firefox" or "Brave" or "Opera" or "YouTube");

    public static int LyricAt(float pos)
    {
        int lo = 0, hi = Lyrics.Count;
        while (lo < hi)
        {
            int mid = (lo + hi) / 2;
            if (Lyrics[mid].At <= pos) lo = mid + 1;
            else hi = mid;
        }
        return lo - 1;
    }

    public static float Position => Mathf.Min(Length > 0f ? Length : float.MaxValue, _pos + (Playing ? (float)((Time.GetTicksUsec() - _at) / 1e6) : 0f));

    static string S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
    static float N(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetSingle() : 0f;
    static bool B(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.True;
    static int I(JsonElement e, string k) => Mathf.RoundToInt(N(e, k));
    static DateTime D(JsonElement e, string k) => DateTime.TryParse(S(e, k), out var d) ? d : DateTime.Now;

    public static void SetMusic(string title, string artist, string app, bool playing, float pos, float len, string cover)
    {
        (Title, Artist, App, Playing, _pos, Length, CoverPath) = (title, artist, app, playing, pos, len, cover);
        _at = Time.GetTicksUsec();
        Rev++;
    }

    public static void Seek(float to)
    {
        _pos = to;
        _at = Time.GetTicksUsec();
        Rev++;
    }

    public static void Read(JsonElement root)
    {
        if (root.TryGetProperty("music", out var m))
        {
            if (m.ValueKind == JsonValueKind.Object) SetMusic(S(m, "title"), S(m, "artist"), S(m, "app"), m.TryGetProperty("playing", out var p) && p.ValueKind == JsonValueKind.True, N(m, "pos"), N(m, "len"), S(m, "cover"));
            else SetMusic("", "", "", false, 0f, 0f, "");
        }
        if (root.TryGetProperty("day", out var dy))
        {
            bool has = dy.ValueKind == JsonValueKind.Object;
            DayTotal = has && dy.TryGetProperty("total", out var tt) ? tt.GetInt32() : 0;
            DayApps = Pairs(dy, "apps");
            Week = Pairs(dy, "week");
        }
        if (root.TryGetProperty("lyrics", out var ly))
        {
            var list = new List<NotchLine>();
            _lyricsOf = ly.ValueKind == JsonValueKind.Object ? S(ly, "song") : "";
            if (ly.ValueKind == JsonValueKind.Object && ly.TryGetProperty("lines", out var rows) && rows.ValueKind == JsonValueKind.Array)
                foreach (var l in rows.EnumerateArray())
                    if (l.ValueKind == JsonValueKind.Array && l.GetArrayLength() == 2) list.Add(new NotchLine(l[0].GetSingle(), l[1].GetString() ?? ""));
            Lyrics = list;
        }
        if (root.TryGetProperty("notices", out var ns) && ns.ValueKind == JsonValueKind.Array)
        {
            var list = new List<NotchNotice>();
            foreach (var n in ns.EnumerateArray()) list.Add(new NotchNotice(n.TryGetProperty("id", out var id) && id.TryGetInt64(out var l) ? l : 0, S(n, "app"), S(n, "title"), S(n, "text"), D(n, "at")));
            Notices = list;
        }
        if (root.TryGetProperty("reminders", out var rs) && rs.ValueKind == JsonValueKind.Array)
        {
            var list = new List<NotchReminder>();
            foreach (var r in rs.EnumerateArray()) list.Add(new NotchReminder(S(r, "id"), S(r, "text"), D(r, "due"), S(r, "repeat")));
            Reminders = list;
        }
        if (root.TryGetProperty("weather", out var w) && w.ValueKind == JsonValueKind.Object)
        {
            var hours = new List<NotchHour>();
            if (w.TryGetProperty("hours", out var hs) && hs.ValueKind == JsonValueKind.Array)
                foreach (var h in hs.EnumerateArray()) hours.Add(new NotchHour(S(h, "at"), I(h, "temp"), I(h, "rain"), S(h, "icon")));
            Sky = new NotchSky(S(w, "place"), I(w, "temp"), I(w, "feels"), I(w, "humidity"), I(w, "wind"), S(w, "sky"), S(w, "icon"), I(w, "max"), I(w, "min"), I(w, "rain"), hours);
        }
        if (root.TryGetProperty("clips", out var cs))
        {
            var list = new List<NotchClip>();
            ClipsOff = cs.ValueKind != JsonValueKind.Array;
            if (!ClipsOff)
                foreach (var c in cs.EnumerateArray()) list.Add(new NotchClip(S(c, "id"), S(c, "text"), I(c, "size"), c.TryGetProperty("at", out var at) && at.TryGetInt64(out var unix) ? DateTimeOffset.FromUnixTimeSeconds(unix).LocalDateTime : DateTime.Now));
            Clips = list;
        }
        if (root.TryGetProperty("audio", out var au))
        {
            var apps = new List<NotchApp>();
            var outs = new List<NotchOut>();
            HasAudio = au.ValueKind == JsonValueKind.Object;
            if (HasAudio && au.TryGetProperty("apps", out var aps) && aps.ValueKind == JsonValueKind.Array)
                foreach (var p in aps.EnumerateArray()) apps.Add(new NotchApp(S(p, "id"), S(p, "name"), B(p, "active"), I(p, "volume"), B(p, "muted"), S(p, "output"), B(p, "pinned"), B(p, "own")));
            if (HasAudio && au.TryGetProperty("outputs", out var ous) && ous.ValueKind == JsonValueKind.Array)
                foreach (var o in ous.EnumerateArray()) outs.Add(new NotchOut(S(o, "id"), S(o, "name"), B(o, "default"), S(o, "label")));
            (Apps, Outs) = (apps, outs);
        }
        if (root.TryGetProperty("notes", out var nt) && nt.ValueKind == JsonValueKind.Array)
        {
            var list = new List<NotchNote>();
            foreach (var n in nt.EnumerateArray()) list.Add(new NotchNote(S(n, "id"), S(n, "text"), B(n, "long"), n.TryGetProperty("at", out var at) && at.TryGetInt64(out var unix) ? DateTimeOffset.FromUnixTimeSeconds(unix).LocalDateTime : DateTime.Now));
            Notes = list;
        }
        if (root.TryGetProperty("mic", out var mc)) MicOff = mc.ValueKind == JsonValueKind.True;
        if (root.TryGetProperty("bright", out var br)) Bright = br.ValueKind == JsonValueKind.Number ? Mathf.RoundToInt(br.GetSingle()) : -1;
        if (root.TryGetProperty("batteries", out var bs) && bs.ValueKind == JsonValueKind.Array)
        {
            var list = new List<NotchBattery>();
            foreach (var b in bs.EnumerateArray()) list.Add(new NotchBattery(S(b, "name"), I(b, "level"), S(b, "kind")));
            Batteries = list;
        }
        Rev++;
    }

    static List<(string, int)> Pairs(JsonElement of, string key)
    {
        var list = new List<(string, int)>();
        if (of.ValueKind == JsonValueKind.Object && of.TryGetProperty(key, out var rows) && rows.ValueKind == JsonValueKind.Array)
            foreach (var l in rows.EnumerateArray())
                if (l.ValueKind == JsonValueKind.Array && l.GetArrayLength() == 2) list.Add((l[0].GetString() ?? "", l[1].GetInt32()));
        return list;
    }

    public static void Demo()
    {
        DayTotal = 382;
        DayApps = new() { ("Minecraft", 171), ("Visual Studio Code", 124), ("Chrome", 58), ("Discord", 21) };
        Week = new() { ("L", 210), ("M", 0), ("M", 455), ("J", 320), ("V", 95), ("S", 610), ("D", 382) };
        var now = DateTime.Now;
        SetMusic("Canción de ejemplo", "Artista", "Spotify", true, 74f, 212f, "");
        _lyricsOf = Title + "|" + Artist;
        Lyrics = new();
        var verses = new[] { "Se me fue la tarde", "mirando la lluvia caer", "y el charco me dijo quédate", "que aquí nunca es tarde para volver", "", "Croac, croac, ya salió la luna" };
        for (int i = 0; i < 60; i++) Lyrics.Add(new(60f + i * 2.6f, verses[i % verses.Length]));
        Notices = new()
        {
            new(1, "Correo", "Entrega del viernes", "Ya quedó la versión final, revísala cuando puedas.", now.AddMinutes(-3)),
            new(2, "Discord", "Equipo", "¿Entramos a las 8?", now.AddMinutes(-18)),
            new(3, "Calendario", "Revisión de proyecto", "Hoy, 6:00 pm", now.AddHours(-1)),
            new(4, "Tienda", "Tu pedido va en camino", "Llega mañana entre 10 y 2.", now.AddHours(-3)),
        };
        Reminders = new() { new("a", "Tomar agua", now.AddMinutes(12), "no"), new("b", "Junta con el equipo", now.AddHours(3), "semanal"), new("c", "Respaldar el proyecto", now.AddDays(1), "diario") };
        Clips = new()
        {
            new("1", "https://github.com/yokyznt/sapo-jarvis", 38, now),
            new("2", "Nos vemos a las 6 en la entrada, yo llevo los cables y la extensión.", 68, now.AddMinutes(-4)),
            new("3", "npm run build", 13, now.AddMinutes(-21)),
        };
        Notes = new()
        {
            new("1", "Lista del súper: leche, huevos, tortillas y café", false, now.AddMinutes(-6)),
            new("2", "Ideas para el video\n- abrir con el sapo\n- cerrar con la pregunta", false, now.AddHours(-2)),
            new("3", "Apuntes de la clase de redes", true, now.AddDays(-1)),
        };
        Bright = 70;
        HasAudio = true;
        Outs = new() { new("a", "Bocinas (Realtek)", true, "Bocinas"), new("b", "Audífonos (USB)", false, "Audífonos"), new("c", "Tele de la sala (HDMI)", false, "Tele de la sala"), new("d", "Cable virtual (VB-Audio)", false, "Cable virtual"), new("e", "Monitor (DisplayPort)", false, "Monitor") };
        Apps = new() { new("spotify", "Spotify", true, 70, false, "a"), new("discord", "Discord", true, 45, false, "b"), new("chrome", "Chrome", false, 100, true, "a"), new("juego", "Juego", true, 55, false, "c", true), new("obs", "OBS", false, 100, false, "d", true), new("steam", "Steam", false, 80, false, "a"), new("vlc", "VLC", false, 65, false, "e", true) };
        Batteries = new() { new("Audífonos", 64, "bluetooth"), new("Control 1", 20, "control") };
        var hours = new List<NotchHour>();
        var icons = new[] { "sun", "cloud-sun", "cloud", "cloud-rain", "moon" };
        for (int i = 0; i < 5; i++) hours.Add(new(((now.Hour + i + 1) % 24).ToString("00") + ":00", 24 - i, i * 15, icons[i]));
        Sky = new("Querétaro", 24, 25, 48, 12, "algo nublado", "cloud-sun", 27, 13, 20, hours);
        Rev++;
    }
}
