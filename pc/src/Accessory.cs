using System.Collections.Generic;
using System.Text.Json;
using Godot;

namespace Sapo;

public sealed record Accessory(string Id, string Name, Color Accent)
{
    public static readonly Accessory None = new("none", "Nada", Colors.White);

    public static List<Accessory> LoadAll()
    {
        var list = new List<Accessory> { None };
        if (!Godot.FileAccess.FileExists("res://accessories.json")) return list;
        using var doc = JsonDocument.Parse(Godot.FileAccess.GetFileAsString("res://accessories.json"));
        foreach (var e in doc.RootElement.EnumerateArray())
        {
            string S(string k, string d) => e.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : d;
            var id = S("id", "");
            if (id.Length == 0) continue;
            list.RemoveAll(a => a.Id == id);
            var hex = S("accent", "ffffff");
            list.Add(new Accessory(id, S("name", id), Color.HtmlIsValid(hex) ? new Color(hex) : Colors.White));
        }
        list.Sort((a, b) => a.Id == "none" ? -1 : b.Id == "none" ? 1 : 0);
        return list;
    }
}

public static class Palette
{
    public static readonly Color Body = new("7fd86a");
    public static readonly Color Outline = new("15110f");
    public static readonly Color Mouth = new("6a1f33");
    public static readonly Color Tongue = new("ff6f91");

    public enum Mood { Base, NoBrain, Sleep, Listening, Speaking, Thinking, Angry, Sad, Happy, Game, Bored, Furious, Scared }

    static readonly Color Starved = new("e2a23f"), Drowsy = new("7d8fb8"), Full = new("6fe06a");

    public static Color Feel(Color c, float hunger, float tired, float glad) =>
        c.Lerp(Full, 0.5f * glad).Lerp(Drowsy, 0.38f * tired).Lerp(Starved, 0.62f * hunger);

    public static Color For(Mood m) => m switch
    {
        Mood.NoBrain => Body.Lerp(new Color("8c8c86"), 0.6f),
        Mood.Sleep => Body.Lerp(new Color("2f5f8f"), 0.4f),
        Mood.Listening => Body.Lerp(new Color("3fd6e0"), 0.35f),
        Mood.Speaking => Body.Lightened(0.14f),
        Mood.Thinking => Body.Lerp(new Color("f2d040"), 0.35f),
        Mood.Angry => Body.Lerp(new Color("e2452e"), 0.4f),
        Mood.Sad => Body.Lerp(new Color("4f7fcf"), 0.35f),
        Mood.Happy => Body.Lerp(new Color("e8f040"), 0.25f),
        Mood.Game => Body.Lerp(new Color("a066f0"), 0.3f),
        Mood.Furious => Body.Lerp(new Color("e8261c"), 0.86f),
        Mood.Scared => Body.Lerp(new Color("dfe9d8"), 0.55f),
        Mood.Bored => Body.Lerp(new Color("a3a394"), 0.45f),
        _ => Body,
    };
}
