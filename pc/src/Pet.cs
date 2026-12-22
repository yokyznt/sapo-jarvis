using System;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public sealed class Pet
{
    const float Hour = 3600f;
    static readonly string FilePath = Path.Combine(Config.Dir, "mascota.json");

    public float Energy { get; private set; } = 0.8f;
    public float Mood { get; private set; } = 0.65f;
    public float Hunger { get; private set; } = 0.2f;
    public bool Asleep { get; private set; }
    public int HourNow => DateTime.Now.Hour;
    public bool Night => HourNow >= 23 || HourNow < 7;
    public bool Sleepy => Energy < 0.22f || (Night && Energy < 0.5f);
    public bool Hungry => Hunger > 0.7f;
    public bool Sad => Mood < 0.3f;
    public float BoredRate => Mathf.Lerp(1.7f, 0.7f, Mood);

    float _saveT = 60f;
    bool _dirty;
    readonly System.Diagnostics.Stopwatch _clock = System.Diagnostics.Stopwatch.StartNew();
    double _last;

    public static Pet Load()
    {
        var p = new Pet();
        try
        {
            if (!File.Exists(FilePath)) return p;
            if (JsonNode.Parse(File.ReadAllText(FilePath)) is not JsonObject o) return p;
            p.Energy = Clamp01(o["energy"]?.GetValue<float>() ?? p.Energy);
            p.Mood = Clamp01(o["mood"]?.GetValue<float>() ?? p.Mood);
            p.Hunger = Clamp01(o["hunger"]?.GetValue<float>() ?? p.Hunger);
            if (DateTime.TryParse(o["saved"]?.GetValue<string>(), null, System.Globalization.DateTimeStyles.RoundtripKind, out var saved))
            {
                float away = (float)Math.Clamp((DateTime.UtcNow - saved.ToUniversalTime()).TotalSeconds, 0, 48 * Hour);
                p.Energy = Clamp01(p.Energy + away / (2.5f * Hour));
                p.Hunger = Clamp01(p.Hunger + away / (10f * Hour));
                p.Mood = Mathf.Lerp(p.Mood, 0.55f, Mathf.Clamp(away / (12f * Hour), 0f, 1f));
            }
        }
        catch (Exception) { }
        return p;
    }

    public void Step(bool asleep, bool playing, float boredom)
    {
        double now = _clock.Elapsed.TotalSeconds;
        float dt = (float)Math.Min(now - _last, 12 * Hour);
        _last = now;
        if (dt > 5f) asleep = true;
        Asleep = asleep;
        if (asleep) Energy += dt / (2.5f * Hour);
        else Energy -= dt / ((Night ? 4f : 14f) * Hour);
        if (playing) Energy -= dt / (0.5f * Hour);
        Hunger += dt / (10f * Hour);
        float target = 0.68f - 0.35f * Hunger - 0.3f * Mathf.Max(0f, 0.4f - Energy) / 0.4f - 0.25f * boredom;
        Mood = Mathf.MoveToward(Mood, Mathf.Clamp(target, 0.05f, 0.9f), dt / (1.5f * Hour));
        Energy = Clamp01(Energy);
        Hunger = Clamp01(Hunger);
        Mood = Clamp01(Mood);
        _dirty = true;
        _saveT -= dt;
        if (_saveT <= 0f) Save();
    }

    public void On(string ev)
    {
        switch (ev)
        {
            case "petted": Mood += 0.1f; Energy += 0.01f; break;
            case "dancing": Mood += 0.06f; Energy -= 0.03f; break;
            case "thrown": Mood -= 0.05f; Energy -= 0.02f; break;
            case "ignored": Mood -= 0.04f; break;
            case "talked": Mood += 0.02f; break;
            default: return;
        }
        Energy = Clamp01(Energy);
        Hunger = Clamp01(Hunger);
        Mood = Clamp01(Mood);
        _dirty = true;
    }

    public void Boost(float energy, float mood)
    {
        Energy = Clamp01(Energy + energy);
        Mood = Clamp01(Mood + mood);
        _dirty = true;
    }

    public void Feed(float amount)
    {
        Mood = Clamp01(Mood + 0.04f + 0.1f * Hunger);
        Hunger = Clamp01(Hunger - amount);
        Energy = Clamp01(Energy + 0.02f);
        _dirty = true;
    }

    public void Save()
    {
        _saveT = 60f;
        if (!_dirty) return;
        try
        {
            Directory.CreateDirectory(Config.Dir);
            var o = new JsonObject
            {
                ["energy"] = MathF.Round(Energy, 4),
                ["mood"] = MathF.Round(Mood, 4),
                ["hunger"] = MathF.Round(Hunger, 4),
                ["saved"] = DateTime.UtcNow.ToString("o")
            };
            var tmp = FilePath + ".tmp";
            File.WriteAllText(tmp, o.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
            File.Move(tmp, FilePath, true);
            _dirty = false;
        }
        catch (Exception) { }
    }

    static float Clamp01(float v) => float.IsFinite(v) ? Mathf.Clamp(v, 0f, 1f) : 0.5f;
}

public partial class Frog
{
    Pet _pet;
    bool _petEating;
    float _petBubbleT;

    float PetBoredRate => _pet?.BoredRate ?? 1f;

    void SetupPet()
    {
        _pet = Sapo.Pet.Load();
        TreeExiting += () => _pet?.Save();
        GD.Print($"mascota: energia {_pet.Energy:0.00} animo {_pet.Mood:0.00} hambre {_pet.Hunger:0.00}");
    }

    void UpdatePet()
    {
        if (_pet == null) return;
        bool eating = _eatT >= 0f;
        if (eating && !_petEating) { _pet.Feed(_biteValue); _biteValue = 0.35f; }
        _petEating = eating;
        if (_bubbleT + 0.001f < _petBubbleT) _pet.On("talked");
        _petBubbleT = _bubbleT;
        bool asleep = _state == State.Sleep || _dormant || _calm;
        _pet.Step(asleep, _state is State.Dance or State.Held, _boredom);
    }
}
