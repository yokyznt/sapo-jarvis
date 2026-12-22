using System;
using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public sealed record NotchNotice(long Id, string App, string Title, string Text, DateTime At);

public sealed record NotchReminder(string Id, string Text, DateTime Due, string Repeat);

public sealed record NotchHour(string At, int Temp, int Rain, string Icon);

public sealed record NotchSky(string Place, int Temp, int Feels, int Humidity, int Wind, string Sky, string Icon, int Max, int Min, int Rain, List<NotchHour> Hours);

public static class NotchData
{
    public static string Title = "", Artist = "", App = "", CoverPath = "";
    public static bool Playing;
    public static float Length;
    public static NotchSky Sky;
    public static List<NotchNotice> Notices = new();
    public static List<NotchReminder> Reminders = new();
    public static int Rev;
    static float _pos;
    static ulong _at;

    public static bool HasMusic => Title.Length > 0;
    public static float Position => Mathf.Min(Length > 0f ? Length : float.MaxValue, _pos + (Playing ? (Time.GetTicksMsec() - _at) / 1000f : 0f));

    static string S(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";
    static float N(JsonElement e, string k) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetSingle() : 0f;
    static int I(JsonElement e, string k) => Mathf.RoundToInt(N(e, k));
    static DateTime D(JsonElement e, string k) => DateTime.TryParse(S(e, k), out var d) ? d : DateTime.Now;

    public static void SetMusic(string title, string artist, string app, bool playing, float pos, float len, string cover)
    {
        (Title, Artist, App, Playing, _pos, Length, CoverPath) = (title, artist, app, playing, pos, len, cover);
        _at = Time.GetTicksMsec();
        Rev++;
    }

    public static void Seek(float to)
    {
        _pos = to;
        _at = Time.GetTicksMsec();
        Rev++;
    }

    public static void Read(JsonElement root)
    {
        if (root.TryGetProperty("music", out var m))
        {
            if (m.ValueKind == JsonValueKind.Object) SetMusic(S(m, "title"), S(m, "artist"), S(m, "app"), m.TryGetProperty("playing", out var p) && p.ValueKind == JsonValueKind.True, N(m, "pos"), N(m, "len"), S(m, "cover"));
            else SetMusic("", "", "", false, 0f, 0f, "");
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
        Rev++;
    }

    public static void Demo()
    {
        var now = DateTime.Now;
        SetMusic("Canción de ejemplo", "Artista", "Spotify", true, 74f, 212f, "");
        Notices = new()
        {
            new(1, "Correo", "Entrega del viernes", "Ya quedó la versión final, revísala cuando puedas.", now.AddMinutes(-3)),
            new(2, "Discord", "Equipo", "¿Entramos a las 8?", now.AddMinutes(-18)),
            new(3, "Calendario", "Revisión de proyecto", "Hoy, 6:00 pm", now.AddHours(-1)),
            new(4, "Tienda", "Tu pedido va en camino", "Llega mañana entre 10 y 2.", now.AddHours(-3)),
        };
        Reminders = new() { new("a", "Tomar agua", now.AddMinutes(12), "no"), new("b", "Junta con el equipo", now.AddHours(3), "semanal"), new("c", "Respaldar el proyecto", now.AddDays(1), "diario") };
        var hours = new List<NotchHour>();
        var icons = new[] { "sun", "cloud-sun", "cloud", "cloud-rain", "moon" };
        for (int i = 0; i < 5; i++) hours.Add(new(((now.Hour + i + 1) % 24).ToString("00") + ":00", 24 - i, i * 15, icons[i]));
        Sky = new("Querétaro", 24, 25, 48, 12, "algo nublado", "cloud-sun", 27, 13, 20, hours);
        Rev++;
    }
}
