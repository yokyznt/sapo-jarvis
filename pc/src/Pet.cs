using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public sealed class Pet
{
    const float Rest = 1800f, Fade = 12600f, Longest = 60f;
    static readonly string FilePath = Path.Combine(Config.Dir, "mascota.json");

    public float Glow { get; private set; } = 1f;

    float _idle, _saveT = 60f;
    bool _dirty;
    readonly System.Diagnostics.Stopwatch _clock = System.Diagnostics.Stopwatch.StartNew();
    double _last;

    public static Pet Load()
    {
        var p = new Pet();
        try
        {
            if (File.Exists(FilePath) && JsonNode.Parse(File.ReadAllText(FilePath)) is JsonObject o && o["glow"] is { } glow) p.Glow = Clamp01(glow.GetValue<float>());
        }
        catch (Exception) { }
        return p;
    }

    public void Step(bool away)
    {
        double now = _clock.Elapsed.TotalSeconds;
        float dt = (float)Math.Min(now - _last, Longest);
        _last = now;
        if (away) return;
        _idle += dt;
        if (_idle > Rest && Glow > 0f)
        {
            Glow = Clamp01(Glow - dt / Fade);
            _dirty = true;
        }
        _saveT -= dt;
        if (_saveT <= 0f) Save();
    }

    public void Touch() => _idle = 0f;

    public void Feed()
    {
        _idle = 0f;
        Glow = 1f;
        _dirty = true;
        Save();
    }

    public void Save()
    {
        _saveT = 60f;
        if (!_dirty) return;
        try
        {
            Directory.CreateDirectory(Config.Dir);
            var tmp = FilePath + ".tmp";
            File.WriteAllText(tmp, new JsonObject { ["glow"] = MathF.Round(Glow, 4) }.ToJsonString());
            File.Move(tmp, FilePath, true);
            _dirty = false;
        }
        catch (Exception) { }
    }

    static float Clamp01(float v) => float.IsFinite(v) ? Mathf.Clamp(v, 0f, 1f) : 1f;
}

public partial class Frog
{
    Pet _pet;
    Palette.Mood _humor = Palette.Mood.Base;
    float _humorLeft, _humorAll = 1f, _argGlow = -1f;
    bool _given;

    float Glow => _argGlow >= 0f ? _argGlow : _pet?.Glow ?? 1f;
    float HumorForce => _humor == Palette.Mood.Base ? 0f : Mathf.Clamp(2f * _humorLeft / _humorAll, 0f, 1f);

    void SetupPet()
    {
        _pet = Sapo.Pet.Load();
        _foodIn = NextFood();
        TreeExiting += () => _pet?.Save();
    }

    void UpdatePet(float dt)
    {
        if (_humor != Palette.Mood.Base && (_humorLeft -= dt) <= 0f) _humor = Palette.Mood.Base;
        if (_pet == null) return;
        if (_listening || _thinking || _chatOpen || _state == State.Held) _pet.Touch();
        _pet.Step(_desk.GameRunning || _userHidden);
    }

    void SetHumor(string name, float seconds)
    {
        _humor = name switch { "angry" => Palette.Mood.Furious, "sad" => Palette.Mood.Sad, "scared" => Palette.Mood.Scared, "love" => Palette.Mood.Love, _ => Palette.Mood.Base };
        _humorLeft = _humorAll = Mathf.Max(1f, seconds);
    }

    void Fed()
    {
        _pet?.Feed();
        SetHumor("", 0f);
        _felt = Felt.None;
        _madT = _sadT = 0f;
        SendEvent("fed");
    }
}
