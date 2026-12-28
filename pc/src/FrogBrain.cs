using System.Collections.Generic;
using System.Text;
using System.Text.Json;
using Godot;

namespace Sapo;

public partial class Frog
{
    string BrainUrl = "ws://127.0.0.1:8765";
    WebSocketPeer _ws;
    bool _wsOpen;
    float _wsRetry;
    string _bubble = "", _owed = "";
    float _owedT;
    bool _voiceLinked;
    float _bubbleT = 99f, _bubbleLife;
    bool _thinking, _listening, _streaming;
    float _listenFrom;
    static readonly Color Ear = new("38d9ff");
    string _sayId, _hushedId;
    float _thinkWait, _attentT;
    bool _handOut;
    Vector2 _handAt;
    string _confirmId, _confirmText;
    float _confirmT, _confirmSecs = 30f;
    const float ButtonH = 30f;
    StyleBoxFlat _bubbleStyle;

    void SetupBubble()
    {
        _bubbleStyle = new StyleBoxFlat { BgColor = Colors.White, BorderColor = Ink };
        _bubbleStyle.SetBorderWidthAll(3);
        _bubbleStyle.SetCornerRadiusAll(14);
        _bubbleStyle.AntiAliasing = true;
    }

    void PollBrain(float dt)
    {
        _bubbleT += dt;
        if (_thinkWait > 0f && (_thinkWait -= dt) <= 0f) _thinking = false;
        if (_confirmId != null)
        {
            _confirmT = _notch is { Editing: true } ? 0f : _confirmT + dt;
            if (_confirmT > _confirmSecs) EndConfirm();
        }
        if (_ws == null)
        {
            _wsRetry -= dt;
            if (_wsRetry > 0f) return;
            _wsRetry = 5f;
            _ws = new WebSocketPeer();
            if (_ws.ConnectToUrl(BrainUrl) != Error.Ok) _ws = null;
            return;
        }
        _ws.Poll();
        var st = _ws.GetReadyState();
        if (st == WebSocketPeer.State.Open)
        {
            if (!_wsOpen)
            {
                _wsOpen = true;
                Send(new Dictionary<string, object> { ["type"] = "hello", ["version"] = 1 });
            }
            while (_ws.GetAvailablePacketCount() > 0) Handle(Encoding.UTF8.GetString(_ws.GetPacket()));
        }
        else if (st == WebSocketPeer.State.Closed)
        {
            _ws = null;
            _wsOpen = false;
            SetHumor("", 0f);
            _thinking = false;
            _quiet = false;
            _speaking = false;
            _voiceLinked = false;
            if (_streaming) EndStream();
            EndConfirm();
        }
    }

    void Send(Dictionary<string, object> msg)
    {
        if (_wsOpen) _ws.SendText(JsonSerializer.Serialize(msg));
    }

    void SendEvent(string name)
    {
        if (name is "petted" or "thrown") _pet?.Touch();
        Send(new Dictionary<string, object> { ["type"] = "event", ["name"] = name, ["boredom"] = _boredom });
    }

    void Handle(string raw)
    {
        try
        {
            using var doc = JsonDocument.Parse(raw);
            var root = doc.RootElement;
            switch (root.GetProperty("type").GetString())
            {
                case "say":
                    var text = root.GetProperty("text").GetString() ?? "";
                    if (text.Length == 0) return;
                    _streaming = false;
                    _bubble = text;
                    _bubbleT = 0f;
                    _bubbleLife = BubbleLife(text);
                    Owe(text);
                    _thinking = false;
                    _thinkWait = 0f;
                    ApplyMood(root);
                    break;
                case "say_start":
                    StartSay(SayId(root), root);
                    break;
                case "say_part":
                    var id = SayId(root);
                    if (id == _hushedId) break;
                    if (!_streaming || id != _sayId) StartSay(id, root);
                    AddPart(root.GetProperty("text").GetString() ?? "");
                    break;
                case "say_end":
                    var endId = SayId(root);
                    if (_streaming && endId == _sayId) EndStream();
                    if (endId != _hushedId && root.TryGetProperty("action", out var act) && act.GetString() is { } an && an != "none") DoAction(an);
                    break;
                case "action":
                    DoAction(root.GetProperty("name").GetString() ?? "none");
                    break;
                case "thinking":
                    _thinking = root.GetProperty("on").GetBoolean();
                    _thinkWait = 0f;
                    break;
                case "humor":
                    SetHumor(root.GetProperty("name").GetString() ?? "", root.GetProperty("seconds").GetSingle());
                    break;
                case "calla": Shut(); break;
                case "feed": AskFood(); break;
                case "prefs":
                    var tab = root.GetProperty("tab").GetString();
                    if (tab is "whatsapp" or "redes") OpenPrefs(tab);
                    break;
                case "hand":
                    bool held = _handOut;
                    _handOut = root.GetProperty("on").GetBoolean();
                    if (_handOut && root.TryGetProperty("x", out var hx) && root.TryGetProperty("y", out var hy)) _handAt = new Vector2(hx.GetSingle(), hy.GetSingle());
                    else if (_handOut) _handAt = _pos;
                    if (_handOut && !held)
                    {
                        Send(new Dictionary<string, object> { ["type"] = "hand", ["x"] = _pos.X, ["y"] = _pos.Y });
                        if (Grounded) _hop.Vel += R * 5f;
                    }
                    break;
                case "listening":
                    _voiceLinked = true;
                    bool was = _listening;
                    bool soft = root.TryGetProperty("soft", out var calm) && calm.ValueKind == JsonValueKind.True;
                    _listening = root.GetProperty("on").GetBoolean();
                    if (_listening && !was)
                    {
                        _gazeTarget = Vector2.Zero;
                        _gazeTimer = 1f;
                        _listenFrom = _time;
                        _attentT = 1.1f;
                        _blinkHold = 0f;
                        if (Grounded && !soft) _hop.Vel += R * 4f;
                    }
                    else if (was && !_listening && !soft) React(3f);
                    break;
                case "confirm":
                    var asking = Asking.Read(root);
                    _confirmId = asking.Id;
                    _confirmText = asking.Plain;
                    _confirmSecs = asking.Secs;
                    _confirmT = 0f;
                    _notch?.ShowAsk(asking);
                    _thinking = false;
                    break;
                case "speaking":
                    _speaking = root.GetProperty("on").GetBoolean();
                    _voiceLinked = true;
                    if (_speaking) _player?.Stop();
                    else
                    {
                        _mouthLevel = 0f;
                        _notch?.VoiceEnded();
                    }
                    break;
                case "caption":
                    _voiceLinked = true;
                    Caption(root.GetProperty("text").GetString() ?? "", root.GetProperty("seconds").GetSingle());
                    break;
                case "mouth":
                    if (_speaking) SetMouth(root.GetProperty("level").GetSingle());
                    break;
                case "quiet":
                    _quiet = root.GetProperty("on").GetBoolean();
                    if (_quiet) _player?.Stop();
                    break;
                case "croak":
                    var ck = root.GetProperty("kind").GetString() ?? "corto";
                    ApplyCroakMood(ck);
                    Croak(ck);
                    break;
                case "notch": NotchData.Read(root); break;
                case "notch_images": _notch?.ShowPictures(root); break;
                case "notch_file": _notch?.ShowFile(root); break;
                case "notch_alert": NotchAlert(root); break;
                case "confirm_reply":
                case "confirm_done":
                    if (root.TryGetProperty("id", out var done) && done.GetString() == _confirmId) EndConfirm();
                    break;
            }
        }
        catch (JsonException) { }
        catch (KeyNotFoundException) { }
        catch (System.InvalidOperationException) { }
        catch (System.FormatException) { }
    }

    static string SayId(JsonElement root) => root.TryGetProperty("id", out var v) ? v.ToString() : "";

    static float BubbleLife(string text) => Mathf.Clamp(2.5f + text.Length * 0.065f, 3f, 42f);

    void ApplyMood(JsonElement root)
    {
        if (!root.TryGetProperty("mood", out var mood) || mood.ValueKind != JsonValueKind.String) return;
        Feel(mood.GetString());
    }

    void StartSay(string id, JsonElement root)
    {
        _sayId = id;
        _streaming = true;
        _bubble = "";
        _bubbleT = 0f;
        _bubbleLife = 30f;
        _thinking = false;
        _thinkWait = 0f;
        ApplyMood(root);
    }

    void AddPart(string text)
    {
        text = text.Trim();
        if (text.Length == 0) return;
        _bubble = _bubble.Length == 0 ? text : _bubble + " " + text;
        _bubbleLife = _bubbleT + 30f;
        _thinking = false;
        Owe(text);
    }

    void Owe(string text)
    {
        if (_owed.Length == 0) _owedT = 0f;
        _owed = _owed.Length == 0 ? text : _owed + " " + text;
    }

    void Caption(string text, float seconds)
    {
        _owed = "";
        _notch?.Caption(text, seconds);
    }

    void EndStream()
    {
        _streaming = false;
        _bubbleLife = _bubble.Length == 0 ? Mathf.Min(_bubbleLife, _bubbleT) : _bubbleT + BubbleLife(_bubble);
    }

    void React(float wait = 12f)
    {
        _attentT = 1.1f;
        _blinkHold = 0f;
        _blinkTimer = Mathf.Max(_blinkTimer, 1.3f);
        if (Grounded && _state != State.Sleep) _hop.Vel += R * 5f;
        Mumble();
        if (_streaming) return;
        if (_confirmId == null) _bubbleLife = Mathf.Min(_bubbleLife, _bubbleT);
        if (!_wsOpen) return;
        _thinking = true;
        _thinkWait = wait;
    }

    void Hush()
    {
        Send(new Dictionary<string, object> { ["type"] = "hush" });
        Shut();
    }

    void Unlisten()
    {
        Send(new Dictionary<string, object> { ["type"] = "unlisten" });
        _listening = false;
        GD.Print("unlisten");
    }

    bool OnRing(Vector2 c) => _listening && c.DistanceTo(_pos + new Vector2(0f, -_hop.V - R * 0.1f)) <= R * 1.34f;

    void Shut()
    {
        _owed = "";
        _notch?.HushText();
        if (_streaming) _hushedId = _sayId;
        _streaming = false;
        _thinking = false;
        _thinkWait = 0f;
        if (_confirmId == null) _bubbleLife = Mathf.Min(_bubbleLife, _bubbleT + 0.2f);
        GD.Print("hush");
    }

    int BubbleFontSize => (int)Mathf.Max(13f, R * 0.34f);

    float BubbleWrap(string text) => Mathf.Min(R * (text.Length > 300 ? 11f : text.Length > 140 ? 8f : 5.5f), Area.Size.X - 60f);

    string Dots => new string('.', 1 + (int)(_time * 3f) % 3).PadRight(3);

    bool BubbleRect(out Rect2 rect, out string text, out float alpha)
    {
        rect = default;
        text = null;
        alpha = 0f;
        if (_hidden || _chatOpen) return false;
        bool confirm = _confirmId != null;
        if (NotchTalks) return false;
        if (confirm)
        {
            text = _confirmText;
            float fadeIn = Mathf.Clamp(_confirmT / 0.18f, 0f, 1f);
            alpha = 1f - (1f - fadeIn) * (1f - fadeIn);
        }
        else if (_bubbleT < _bubbleLife)
        {
            text = _streaming && _bubble.Length == 0 ? Dots : _bubble;
            float fadeIn = Mathf.Clamp(_bubbleT / 0.18f, 0f, 1f);
            float fadeOut = Mathf.Clamp((_bubbleLife - _bubbleT) / 0.2f, 0f, 1f);
            alpha = Mathf.Min(1f - (1f - fadeIn) * (1f - fadeIn), fadeOut);
        }
        else return false;
        var font = ThemeDB.FallbackFont;
        float maxW = BubbleWrap(text);
        var size = font.GetMultilineStringSize(text, HorizontalAlignment.Left, maxW, BubbleFontSize);
        float pad = 10f;
        var box = size + new Vector2(pad * 2f, pad * 2f + (confirm ? ButtonH + 8f : 0f));
        if (confirm) box.X = Mathf.Max(box.X, 170f);
        var o = _pos - Origin;
        var pos = new Vector2(o.X - box.X * 0.5f, o.Y - R * 1.45f - _hop.V - box.Y - 12f + (1f - alpha) * 6f);
        var area = Area;
        var lo = (Vector2)area.Position - Origin;
        var hi = (Vector2)area.End - Origin;
        if (pos.Y < lo.Y + 8f)
        {
            float left = o.X - R * 1.7f - box.X, right = o.X + R * 1.7f;
            pos.X = left >= lo.X + 8f || right + box.X > hi.X - 8f ? left : right;
            pos.Y = Mathf.Clamp(o.Y - R * 0.6f - _hop.V - box.Y * 0.5f, lo.Y + 8f, hi.Y - box.Y - 8f);
        }
        pos.X = Mathf.Clamp(pos.X, lo.X + 8f, hi.X - box.X - 8f);
        pos.Y = Mathf.Max(lo.Y + 8f, pos.Y);
        rect = new Rect2(pos, box);
        return true;
    }

    (Rect2 yes, Rect2 no) ConfirmButtons(Rect2 rect)
    {
        float w = (rect.Size.X - 30f) * 0.5f;
        float y = rect.End.Y - 10f - ButtonH;
        return (new Rect2(rect.Position.X + 10f, y, w, ButtonH), new Rect2(rect.Position.X + 20f + w, y, w, ButtonH));
    }

    bool ConfirmClick(Vector2 screen)
    {
        if (_confirmId == null || !BubbleRect(out var rect, out _, out _)) return false;
        var local = screen - Origin;
        var (yes, no) = ConfirmButtons(rect);
        bool? ok = yes.HasPoint(local) ? true : no.HasPoint(local) ? false : null;
        if (ok is null) return rect.HasPoint(local);
        Answer(ok.Value, null);
        return true;
    }

    void Answer(bool ok, string text)
    {
        if (_confirmId == null) return;
        var msg = new Dictionary<string, object> { ["type"] = "confirm_reply", ["id"] = _confirmId, ["ok"] = ok };
        if (text != null) msg["text"] = text;
        Send(msg);
        EndConfirm();
    }

    void EndConfirm()
    {
        _confirmId = null;
        _notch?.DropAsk();
    }

    void DrawListening(Vector2 o)
    {
        if (!ShowListen || _hidden) return;
        var body = o + new Vector2(0f, -_hop.V - R * 0.1f);
        float pop = Mathf.Clamp((_time - _listenFrom) / 0.35f, 0f, 1f);
        float grow = 1f - Mathf.Pow(1f - pop, 3f);
        float beat = 0.5f + 0.5f * Mathf.Sin((_time - _listenFrom) * 2.4f);
        float rr = R * (1.22f + 0.06f * beat) * grow;
        DrawCircle(body, rr, new Color(Ear, 0.07f + 0.05f * beat), true, -1f, true);
        for (int i = 3; i >= 1; i--) DrawArc(body, rr, 0f, Mathf.Tau, 64, new Color(Ear, (0.07f + 0.05f * beat) / i), 4f + i * 4f, true);
        DrawArc(body, rr, 0f, Mathf.Tau, 64, new Color(Ear, 0.9f), 3.5f, true);
        DrawArc(body, rr - 2.5f, Mathf.Pi * 1.1f, Mathf.Pi * 1.45f, 16, new Color(1f, 1f, 1f, 0.55f * grow), 2f, true);
        for (int i = 0; i < 2; i++)
        {
            float t = Mathf.PosMod((_time - _listenFrom) * 0.55f + i * 0.5f, 1f);
            float e = t * (2f - t);
            DrawArc(body, rr + R * e * 0.75f, 0f, Mathf.Tau, 64, new Color(Ear, (1f - t) * (1f - t) * 0.6f), 3f, true);
        }
        if (OnRing(_cursor))
        {
            var at = body + new Vector2(rr, -rr) * 0.72f;
            float half = R * 0.1f;
            DrawCircle(at, R * 0.28f, new Color(0.04f, 0.04f, 0.05f), true, -1f, true);
            DrawArc(at, R * 0.28f, 0f, Mathf.Tau, 40, Ear, 2.5f, true);
            DrawRect(new Rect2(at - Vector2.One * half, Vector2.One * half * 2f), Colors.White);
        }
        for (int s = -1; s <= 1; s += 2)
            for (int i = 0; i < 3; i++)
            {
                float t = Mathf.PosMod(_time * 1.1f + i / 3f, 1f);
                var c = body + new Vector2(s * R * 1.3f, -R * 0.1f);
                float a0 = s > 0 ? -0.3f * Mathf.Pi : 0.7f * Mathf.Pi;
                DrawArc(c, R * (0.3f + t * 0.6f), a0, a0 + 0.6f * Mathf.Pi, 12, new Color(Ear, (1f - t) * Mathf.Min(1f, t * 5f)), 4f, true);
            }
    }

    void DrawBubble()
    {
        if (!BubbleRect(out var rect, out var text, out var alpha)) return;
        var font = ThemeDB.FallbackFont;
        var bg = new Color(1f, 1f, 1f, alpha);
        var ink = new Color(Ink, alpha);
        _bubbleStyle.BgColor = bg;
        _bubbleStyle.BorderColor = ink;
        var f = _pos - Origin;
        Vector2 c, d;
        if (rect.End.Y <= f.Y - R)
        {
            c = new Vector2(rect.Size.X > 36f ? Mathf.Clamp(f.X, rect.Position.X + 18f, rect.End.X - 18f) : rect.GetCenter().X, rect.End.Y);
            d = Vector2.Down;
        }
        else
        {
            float ty = rect.Size.Y > 36f ? Mathf.Clamp(f.Y - R * 0.6f - _hop.V, rect.Position.Y + 18f, rect.End.Y - 18f) : rect.GetCenter().Y;
            bool left = rect.GetCenter().X < f.X;
            c = new Vector2(left ? rect.End.X : rect.Position.X, ty);
            d = left ? Vector2.Right : Vector2.Left;
        }
        var n = new Vector2(Mathf.Abs(d.Y), Mathf.Abs(d.X));
        var tail = new[] { c - n * 9f - d * 2f, c + n * 9f - d * 2f, c + d * 12f };
        DrawColoredPolygon(tail, ink);
        DrawStyleBox(_bubbleStyle, rect);
        DrawColoredPolygon(new[] { tail[0] + n * 3.5f - d * 3f, tail[1] - n * 3.5f - d * 3f, tail[2] - d * 5f }, bg);
        DrawMultilineString(font, rect.Position + new Vector2(10f, 10f + font.GetAscent(BubbleFontSize)), text, HorizontalAlignment.Left, BubbleWrap(text), BubbleFontSize, -1, ink);
        if (_confirmId == null) return;
        var (yes, no) = ConfirmButtons(rect);
        DrawPill(yes, "Sí", Skin, ink, alpha);
        DrawPill(no, "No", new Color(0.93f, 0.93f, 0.93f), ink, alpha);
    }

    void DrawPill(Rect2 r, string label, Color fill, Color ink, float alpha)
    {
        var st = new StyleBoxFlat { BgColor = new Color(fill, alpha), BorderColor = ink, AntiAliasing = true };
        st.SetBorderWidthAll(2);
        st.SetCornerRadiusAll((int)(ButtonH * 0.5f));
        DrawStyleBox(st, r);
        var font = ThemeDB.FallbackFont;
        int fs = BubbleFontSize;
        var sz = font.GetStringSize(label, HorizontalAlignment.Left, -1, fs);
        DrawString(font, r.Position + new Vector2((r.Size.X - sz.X) * 0.5f, (r.Size.Y + font.GetAscent(fs) - font.GetDescent(fs)) * 0.5f), label, HorizontalAlignment.Left, -1, fs, ink);
    }
}
