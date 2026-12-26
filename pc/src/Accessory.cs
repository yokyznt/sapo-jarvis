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

    public enum Mood { Base, NoBrain, Sleep, Angry, Furious, Sad, Scared, Laugh, Love }

    static readonly Color Dull = new("62695c");

    public static Color Skin(float glow) => Body.Lerp(Dull, 0.88f * (1f - Mathf.Clamp(glow, 0f, 1f)));

    public static Color Paint(Color skin, Mood m, float force = 1f)
    {
        var (ink, amount) = m switch
        {
            Mood.NoBrain => (new Color("8c8c86"), 0.6f),
            Mood.Sleep => (new Color("15241a"), 0.28f),
            Mood.Angry => (new Color("f0702c"), 0.7f),
            Mood.Furious => (new Color("e8261c"), 0.88f),
            Mood.Sad => (new Color("3f78dc"), 0.8f),
            Mood.Scared => (new Color("dfe9d8"), 0.6f),
            Mood.Laugh => (new Color("f2e23c"), 0.5f),
            Mood.Love => (new Color("ff7fb0"), 0.68f),
            _ => (skin, 0f),
        };
        return skin.Lerp(ink, amount * Mathf.Clamp(force, 0f, 1f));
    }
}
