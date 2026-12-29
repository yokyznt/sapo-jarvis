using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using Godot;

namespace Sapo;

public sealed partial class Notch
{
    const float PageTop = 80f;
    static readonly string[] AllPages = { "inicio", "musica", "avisos", "agenda", "tiempo", "sistema", "herramientas", "portapapeles", "notas", "volumen", "juego", "ia" };
    static readonly Dictionary<string, (string Icon, string Name)> PageInfo = new()
    {
        ["inicio"] = ("layout-grid", "Inicio"), ["musica"] = ("music", "Música"), ["avisos"] = ("bell", "Avisos"), ["agenda"] = ("calendar-days", "Agenda"),
        ["tiempo"] = ("timer", "Tiempo"), ["sistema"] = ("activity", "Sistema"), ["herramientas"] = ("sparkles", "Herramientas"), ["ia"] = ("gauge", "Uso de IA"),
        ["portapapeles"] = ("clipboard", "Portapapeles"), ["volumen"] = ("volume-2", "Volumen"), ["juego"] = ("bug", "Moscas"), ["notas"] = ("sticky-note", "Notas"),
    };
    static readonly (string Id, string Icon, string Name)[] Tools =
    {
        ("captura", "camera", "Captura"), ("portapapeles", "clipboard", "Portapapeles"), ("silenciar", "volume-x", "Silenciar"), ("bajar", "chevron-down", "Bajar volumen"), ("subir", "chevron-up", "Subir volumen"), ("escritorio", "square", "Escritorio"),
        ("bloquear", "lock", "Bloquear"), ("pantalla", "monitor-off", "Pantalla"), ("archivos", "folder", "Archivos"), ("tareas", "activity", "Tareas"), ("chat", "message-square", "Chat"), ("cursor", "mouse-pointer-2", "Cursor"), ("calma", "moon", "Calma"), ("comida", "apple", "Darle comida"), ("micro", "mic-off", "Apagar micro"), ("color", "pipette", "Copiar color"), ("despierta", "coffee", "No dormir"),
    };
    static readonly Dictionary<string, string> Blocks = new()
    {
        ["reproductor"] = "reproductor", ["letra"] = "letra", ["lista_avisos"] = "avisos", ["calendario"] = "calendario", ["clima_horas"] = "horas", ["lista_recordatorios"] = "pendientes",
        ["panel_temporizador"] = "panel", ["panel_cronometro"] = "panel", ["panel_foco"] = "panel", ["dia"] = "dia",
        ["g_cpu"] = "grafica", ["g_gpu"] = "grafica", ["g_ram"] = "grafica", ["g_red"] = "grafica", ["b_disco"] = "barra", ["b_bateria"] = "barra", ["b_brillo"] = "barra", ["baterias"] = "baterias",
        ["t_captura"] = "herramienta", ["t_portapapeles"] = "herramienta", ["t_silenciar"] = "herramienta", ["t_bajar"] = "herramienta", ["t_subir"] = "herramienta", ["t_escritorio"] = "herramienta",
        ["t_bloquear"] = "herramienta", ["t_pantalla"] = "herramienta", ["t_archivos"] = "herramienta", ["t_tareas"] = "herramienta", ["t_chat"] = "herramienta", ["t_cursor"] = "herramienta", ["t_calma"] = "herramienta", ["t_comida"] = "herramienta", ["t_micro"] = "herramienta", ["t_color"] = "herramienta", ["t_despierta"] = "herramienta",
        ["lista_copiados"] = "copiados", ["lista_notas"] = "notas", ["apps_audio"] = "apps", ["moscas"] = "juego", ["cuentas_ia"] = "cuentas",
    };
    static readonly Dictionary<string, string[]> DefContent = new()
    {
        ["musica"] = new[] { "reproductor", "letra" }, ["avisos"] = new[] { "lista_avisos" }, ["agenda"] = new[] { "calendario", "clima_horas", "lista_recordatorios" },
        ["tiempo"] = new[] { "panel_temporizador", "panel_cronometro", "panel_foco", "dia" }, ["sistema"] = new[] { "g_cpu", "g_gpu", "g_ram", "g_red", "b_disco", "b_brillo", "b_bateria", "baterias" },
        ["herramientas"] = new[] { "t_captura", "t_portapapeles", "t_silenciar", "t_bajar", "t_subir", "t_escritorio", "t_bloquear", "t_pantalla", "t_archivos", "t_tareas", "t_chat", "t_cursor", "t_calma", "t_comida", "t_micro", "t_color", "t_despierta" },
        ["portapapeles"] = new[] { "lista_copiados" }, ["notas"] = new[] { "lista_notas" }, ["volumen"] = new[] { "apps_audio" }, ["juego"] = new[] { "moscas" }, ["ia"] = new[] { "cuentas_ia" },
    };
    const float CalW = 206f, CalH = 210f;
    static readonly string[] LongMonths = { "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre" };
    static readonly Color ClaudeInk = new("d97757"), Sun = new("f2c14e"), Water = new("6cb6ff");

    readonly struct HitBox
    {
        public readonly Rect2 R;
        public readonly Action Act;
        public HitBox(Rect2 r, Action act) { R = r; Act = act; }
    }

    readonly List<HitBox> _hits = new();
    Action _pending;
    int _hot = -1, _diskFree, _calShift, _noticeAt, _clipAt, _appAt, _pomo;
    float _oy, _pageT = 1f, _tabX = -1f, _tabV, _tabGoal, _slide;
    bool _bottom, _useClaude = true, _useCodex = true;
    string _page = "inicio", _pagesKey = "?";
    List<string> _pages = new(AllPages);
    readonly Dictionary<string, string[]> _content = new();
    float _arenaY = PageTop;
    TimeSpan _watch;
    DateTime _watchAt;
    string _alertTitle = "", _alertText = "", _alertApp = "", _alertKind = "", _alertRef = "";

    public Action<Dictionary<string, object>> Out;
    public string DoneText { get; private set; } = "";

    bool WatchOn => _watchAt != default;
    bool PageMoving => _kind == NotchKind.Detail && (_pageT < 1f || _tabX != _tabGoal);

    void ReadPages()
    {
        bool cl = Config.GetBool("notch_claude", true), co = Config.GetBool("notch_codex", true);
        if (cl != _useClaude || co != _useCodex)
        {
            (_useClaude, _useCodex) = (cl, co);
            _iaStamp = default;
            _iaT = 0f;
        }
        var node = Config.GetNode("notch_paginas") as JsonArray;
        var inside = Config.GetNode("notch_contenido");
        var key = (node?.ToJsonString() ?? "") + (inside?.ToJsonString() ?? "") + cl + co;
        if (key == _pagesKey) return;
        _pagesKey = key;
        foreach (var (id, def) in DefContent) _content[id] = Zone(inside, id, def, true);
        var list = new List<string>();
        if (node != null)
            foreach (var n in node)
                if (n is JsonValue v && v.TryGetValue<string>(out var id) && Array.IndexOf(AllPages, id) >= 0 && !list.Contains(id)) list.Add(id);
        if (node == null) list.AddRange(AllPages);
        if (!cl && !co && Contents("ia") is { Length: 1 } only && only[0] == "cuentas_ia") list.Remove("ia");
        if (list.Count == 0) list.Add("inicio");
        _pages = list;
        if (!_pages.Contains(_page)) _page = _pages[0];
    }

    string[] Contents(string page) => page == "inicio" ? _abajo : _content.TryGetValue(page, out var c) ? c : DefContent.TryGetValue(page, out var d) ? d : Array.Empty<string>();

    bool Has(string page, string block) => _pages.Contains(page) && Array.IndexOf(Contents(page), block) >= 0;

    string Where(string page, string block) => Has(page, block) ? page : _pages.Find(x => Has(x, block)) ?? page;

    public void Go(string page)
    {
        if (!_pages.Contains(page)) page = _pages.Contains(_page) ? _page : _pages[0];
        if (page != _page)
        {
            _slide = Math.Sign(_pages.IndexOf(page) - _pages.IndexOf(_page));
            _page = page;
            _pageT = 0f;
            _noticeAt = 0;
            _clipAt = 0;
            _appAt = 0;
            _outFor = "";
            _calShift = 0;
        }
        _detail = true;
    }

    void StepPage(float dt)
    {
        if (_kind != NotchKind.Detail) _outFor = "";
        _pageT = Mathf.Min(1f, _pageT + dt / 0.18f);
        _tabGoal = Mathf.Max(0, _pages.IndexOf(_page)) * 34f;
        if (_tabX < 0f || _kind != NotchKind.Detail) { _tabX = _tabGoal; _tabV = 0f; }
        else Spring(ref _tabX, ref _tabV, _tabGoal, 4.5f, 0.85f, dt);
        if (Mathf.Abs(_tabX - _tabGoal) < 0.2f && Mathf.Abs(_tabV) < 2f) { _tabX = _tabGoal; _tabV = 0f; }
        if (_tabX < 0f) _tabX = 0f;
    }

    void FitAnchor()
    {
        if (!_bottom) { _oy = 0f; return; }
        float e = Mathf.Clamp(_open, 0f, 1f);
        _oy = H - Shape(_open).End.Y - Mathf.Lerp(BarY, 0f, e);
    }

    void FindHot(Vector2 local)
    {
        _hot = -1;
        if (_kind == NotchKind.Ask ? _askAge < 0.45f : !_hover) return;
        if (_open < 0.9f) return;
        for (int i = _hits.Count - 1; i >= 0; i--)
            if (_hits[i].R.HasPoint(local)) { _hot = i; return; }
    }

    bool Hit(Rect2 r, Action act, float a, int rad = 10)
    {
        bool hot = _hot == _hits.Count;
        _hits.Add(new HitBox(r, act));
        if (hot) Round(r, rad, new Color(1f, 1f, 1f, 0.1f * a));
        return hot;
    }

    void Ico(string id, Vector2 c, float size, Color col)
    {
        var t = Icons.Get(id, Mathf.RoundToInt(size * _scale));
        if (t == null) return;
        var at = ((c - Vector2.One * size * 0.5f) * _scale).Round() / _scale;
        _c.DrawTextureRect(t, new Rect2(at, Vector2.One * size), false, col);
    }

    static string IconOf(string id) => id switch
    {
        "ram" => "memory-stick", "disco" => "hard-drive", "reloj" => "clock", "fecha" => "calendar-days", "avisos" => "bell", "recordatorio" => "alarm-clock",
        "red" => "arrow-down", "cronometro" => "timer", "temporizador" => "hourglass", "sonido" => "volume-2", "ia" => "gauge", _ => id,
    };

    static Color Brand(string who) => who == "claude" ? ClaudeInk : Colors.White;

    static Color SkyColor(string icon) => icon switch
    {
        "sun" or "cloud-sun" => Sun, "cloud-rain" or "cloud-snow" => Water, "cloud-lightning" => Amber, "moon" => new Color("b9c4e8"), _ => Soft,
    };

    public static readonly string[] DemoSteps = { "Idle", "barra", "inicio", "musica", "avisos", "agenda", "tiempo", "sistema", "herramientas", "portapapeles", "notas", "escribir", "Pick", "volumen", "elegir", "juego", "ia", "Alert", "Alert-fuera", "Drop", "File", "File-traga", "File-formatos", "File-chats", "File-ocupado", "File-listo", "Listening", "Listening-parar", "Thinking", "Speaking", "Say", "Dock", "Images", "Ask", "Ask-larga", "Ask-editar", "Ask-simple" };

    bool EarHot;

    public void DemoStep(string id)
    {
        EarHot = id == "Listening-parar";
        _detail = Array.IndexOf(AllPages, id) >= 0;
        if (_detail) Go(id);
        if (id == "escribir")
        {
            Go("notas");
            BeginNote("", "Comprar cable HDMI y pilas", false);
        }
        else EndNote(false);
        if (id == "elegir")
        {
            Go("volumen");
            _outFor = "juego";
        }
        if (id == "juego") StartGame();
        FileDemo(id);
        if (id.StartsWith("Ask")) AskDemo(id);
        else DropAsk();
        if (id == "Images" && System.Environment.GetEnvironmentVariable("SAPO_IMAGENES") is { Length: > 0 } sample) ShowPictures(JsonDocument.Parse(sample).RootElement);
        if (id == "Alert") SetAlert("notice", "Correo", "Entrega del viernes", "Ya quedó la versión final, revísala cuando puedas.");
        if (id == "Alert-fuera") SetAlert("back", "2 horas fuera", "Mientras no estabas", "Hermes te está esperando. Tienes 5 mensajes nuevos por WhatsApp, de Ana, Luis y 2 más. Sonó tu recordatorio: sacar la ropa.");
        if (_ia.Count > 0) return;
        _ia.Add(new IaRow("Claude Code", "claude", 38f, 61f, DateTimeOffset.Now.AddMinutes(134)));
        _ia.Add(new IaRow("Claude · Escuela", "claude", 82f, 45f, DateTimeOffset.Now.AddMinutes(71)));
        _ia.Add(new IaRow("Codex", "codex", 12f, 24f, DateTimeOffset.Now.AddMinutes(48)));
        _iaMax = 38f;
    }

    float IaOf(string who)
    {
        float v = -1f;
        foreach (var r in _ia) if (r.Who == who && r.Five >= 0f) v = v < 0f ? r.Five : Mathf.Min(v, r.Five);
        return v;
    }

    string IaText(string who)
    {
        var l = new List<string>();
        foreach (var r in _ia) if (r.Who == who && r.Five >= 0f && l.Count < 3) l.Add(Mathf.RoundToInt(r.Five).ToString());
        return l.Count == 0 ? "" : string.Join(" · ", l) + "%";
    }

    string IaWho => IaOf("codex") > IaOf("claude") ? "codex" : "claude";

    float IaTopWidth()
    {
        float w = 0f;
        foreach (var who in new[] { "claude", "codex" })
            if (IaOf(who) >= 0f) w += (w > 0f ? 10f : 0f) + 19f + Width(IaText(who), 12);
        return w;
    }

    void PaintIaTop(float x, float cy, float a)
    {
        foreach (var who in new[] { "claude", "codex" })
        {
            float v = IaOf(who);
            if (v < 0f) continue;
            var t = IaText(who);
            Ico(who, new Vector2(x + 7f, cy), 14f, new Color(Brand(who), a));
            Mid(x + 19f, cy, t, new Color(v >= 70f ? IaColor(v) : Colors.White, a), 12);
            x += 29f + Width(t, 12);
        }
    }

    void Status(Vector2 c, float a) => _c.DrawCircle(c, 3f, new Color(_in.Connected ? Tummy : Dim, a), true, -1f, true);

    static string Rate(long b) => b < 1000 * 1024 ? b / 1024 + " KB/s" : (b / 1048576.0).ToString("0.0") + " MB/s";

    static string Span(float s) => (int)s / 60 + ":" + ((int)s % 60).ToString("00");

    string Hour(DateTime d) => _h24 ? d.ToString("HH:mm") : (d.Hour % 12 == 0 ? 12 : d.Hour % 12) + ":" + d.Minute.ToString("00") + (d.Hour < 12 ? " am" : " pm");

    string When(DateTime d)
    {
        var left = d - DateTime.Now;
        if (left < TimeSpan.FromHours(1)) return Math.Max(0, (int)Math.Ceiling(left.TotalMinutes)) + " min";
        return d.Date == DateTime.Today ? Hour(d) : d.Date == DateTime.Today.AddDays(1) ? "mañana " + Hour(d) : Days[(int)d.DayOfWeek] + " " + d.Day + " " + Hour(d);
    }

    static string Since(DateTime d)
    {
        var t = DateTime.Now - d;
        return t.TotalMinutes < 1 ? "ahora" : t.TotalHours < 1 ? (int)t.TotalMinutes + " min" : t.TotalDays < 1 ? (int)t.TotalHours + " h" : (int)t.TotalDays + " d";
    }

    string WatchText()
    {
        var t = _watch + (WatchOn ? DateTime.Now - _watchAt : TimeSpan.Zero);
        return t.TotalHours >= 1 ? (int)t.TotalHours + ":" + t.Minutes.ToString("00") + ":" + t.Seconds.ToString("00") : t.Minutes + ":" + t.Seconds.ToString("00");
    }

    void WatchToggle()
    {
        if (WatchOn) { _watch += DateTime.Now - _watchAt; _watchAt = default; }
        else _watchAt = DateTime.Now;
    }

    void WatchReset() { _watch = TimeSpan.Zero; _watchAt = default; }

    void StartTimer(int min)
    {
        _timerMin = min;
        _timerEnd = DateTime.Now.AddMinutes(min);
    }

    void StopTimer() { _timerMin = 0; _pomo = 0; }

    void PomoToggle()
    {
        if (_pomo > 0) { StopTimer(); return; }
        _pomo = 1;
        StartTimer(25);
    }

    void TimerDone()
    {
        _doneMin = _timerMin;
        _timerMin = 0;
        if (_pomo == 0) { DoneText = $"Terminó el temporizador de {_doneMin} minutos."; return; }
        bool wasFocus = _pomo % 2 == 1;
        if (_pomo >= 8) { _pomo = 0; DoneText = "Terminaste los cuatro ciclos de foco."; return; }
        _pomo++;
        StartTimer(wasFocus ? 5 : 25);
        DoneText = wasFocus ? "Descanso de 5 minutos." : "De vuelta al foco: 25 minutos.";
    }

    void Tell(string act, object id = null, double value = 0, string text = "") => Out?.Invoke(new Dictionary<string, object> { ["type"] = "notch", ["do"] = act, ["id"] = id?.ToString() ?? "", ["value"] = value, ["text"] = text });

    void TopClick(string id)
    {
        switch (id)
        {
            case "sonido": _soundOn = !_soundOn; _event = NotchEvent.Sound; break;
            case "musica": Go(Where("musica", "reproductor")); break;
            case "avisos": Go(Where("avisos", "lista_avisos")); break;
            case "fecha": Go(Where("agenda", "calendario")); break;
            case "clima": Go(Where("agenda", "clima_horas")); break;
            case "recordatorio": Go(Where("agenda", "lista_recordatorios")); break;
            case "reloj" or "temporizador" or "cronometro": Go("tiempo"); break;
            case "ia" or "claude" or "codex": Go(Where("ia", "cuentas_ia")); break;
            default: Go("sistema"); break;
        }
    }

    const float AlertStep = 18f;
    string[] _alertRows = Array.Empty<string>();

    public void SetAlert(string kind, string app, string title, string text, string link = "")
    {
        (_alertKind, _alertApp, _alertTitle, _alertText, _alertRef) = (kind, app, title, text, link);
        _alertRows = kind == "back" ? Rows(text, 304f, 12, 3) : Array.Empty<string>();
    }

    string[] Rows(string text, float w, int size, int most)
    {
        var rows = new List<string>();
        var row = "";
        foreach (var word in text.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var next = row.Length == 0 ? word : row + " " + word;
            if (row.Length > 0 && rows.Count < most - 1 && Width(next, size, true) > w)
            {
                rows.Add(row);
                next = word;
            }
            row = next;
        }
        if (row.Length > 0) rows.Add(row);
        return rows.ToArray();
    }

    void PaintAlert(Rect2 r, float a)
    {
        bool rem = _alertKind == "reminder";
        var (icon, page) = _alertKind switch { "reminder" => ("alarm-clock", Where("agenda", "lista_recordatorios")), "ia" => ("gauge", Where("ia", "cuentas_ia")), "memory" => ("memory-stick", ""), "battery" => ("battery", Where("sistema", "baterias")), "clip" => ("clipboard", Where("portapapeles", "lista_copiados")), "audio" => ("volume-2", Where("volumen", "apps_audio")), "hermes" => ("check", ""), "ask" => ("message-square", ""), "message" => ("message-square", Where("avisos", "lista_avisos")), "note" => ("sticky-note", Where("notas", "lista_notas")), "mic" => ("mic-off", Where("herramientas", "t_micro")), "prefs" => ("settings", ""), _ => ("bell", Where("avisos", "lista_avisos")) };
        Hit(r.Grow(-3f), () =>
        {
            if (_alertKind == "prefs")
            {
                _event = NotchEvent.Prefs;
                return;
            }
            if (_alertKind is "hermes" or "ask")
            {
                if (_alertRef.Length > 0) Tell("hermes_open", _alertRef);
            }
            else
            {
                Go(page);
                _hover = true;
                _leaveT = 0f;
            }
            _event = NotchEvent.AlertDone;
        }, a, 14);
        var box = new Rect2(r.Position + new Vector2(12f, 12f), new Vector2(36f, 36f));
        Round(box, 10, new Color(rem ? Amber : Red, 0.2f * a));
        Ico(icon, box.GetCenter(), 19f, new Color(rem ? Amber : Red, a));
        float x = box.End.X + 12f, w = r.End.X - 16f - x;
        if (_alertRows.Length > 0)
        {
            float room = Width(_alertApp, 11, true);
            Mid(x, 22f, Fit(_alertTitle, w - room - 10f, 14), new Color(Colors.White, a), 14);
            Mid(x + w - room, 22f, _alertApp, new Color(Soft, a), 11, true);
            for (int i = 0; i < _alertRows.Length; i++) Mid(x, 43f + i * AlertStep, Fit(_alertRows[i], w, 12), new Color(Soft, a), 12, true);
            return;
        }
        var title = _alertTitle.Length > 0 ? _alertTitle : _alertApp;
        var sub = _alertText.Length > 0 ? _alertApp + " · " + _alertText : _alertTitle.Length > 0 ? _alertApp : "Notificación nueva";
        Mid(x, 22f, Fit(title, w, 14), new Color(Colors.White, a), 14);
        Mid(x, 40f, Fit(sub, w, 12), new Color(Soft, a), 12, true);
    }

    void PaintPanel(Rect2 r, float a)
    {
        float x0 = r.Position.X + 14f, w = r.Size.X - 28f, ty = Row + 4f;
        Round(new Rect2(x0 + _tabX, ty, 32f, 28f), 9, new Color(1f, 1f, 1f, 0.14f * a));
        for (int i = 0; i < _pages.Count; i++)
        {
            var id = _pages[i];
            var t = new Rect2(x0 + i * 34f, ty, 32f, 28f);
            Hit(t, () => Go(id), a, 9);
            Ico(PageInfo[id].Icon, t.GetCenter(), 16f, new Color(id == _page ? Colors.White : Soft, a));
            if (id == "avisos" && NotchData.Notices.Count > 0) _c.DrawCircle(t.GetCenter() + new Vector2(8f, -7f), 3f, new Color(Red, a), true, -1f, true);
        }
        float px = r.End.X - 24f;
        float left = x0 + _pages.Count * 34f + 8f;
        if (Array.IndexOf(_abajo, "titulo") >= 0) Mid(left, ty + 14f, Fit(PageInfo[_page].Name, Mathf.Max(20f, px - left), 13), new Color(Soft, a), 13, true);
        float k = Ease(_pageT), b = a * k;
        var keep = _rise;
        _rise += new Vector2((1f - k) * 22f * _slide, 0f);
        _c.DrawSetTransform(_rise);
        PaintBlocks(x0, w, b);
        _rise = keep;
        _c.DrawSetTransform(_rise);
    }

    float PageHeight(float w) => Plan(w, out _);

    void Card(Rect2 r, float a) => Round(r, 12, new Color(Tile, Tile.A * a));

    void Rail(Rect2 r, float v, Color col, float a)
    {
        int rad = Mathf.Max(1, Mathf.RoundToInt(r.Size.Y * 0.5f));
        Round(r, rad, new Color(1f, 1f, 1f, 0.13f * a));
        v = Mathf.Clamp(v, 0f, 1f);
        if (v > 0f) Round(new Rect2(r.Position, new Vector2(Mathf.Max(r.Size.Y, r.Size.X * v), r.Size.Y)), rad, new Color(col, a));
    }

    void Right(float xr, float cy, string s, Color c, int size, bool label = false) => Mid(xr - Width(s, size, label), cy, s, c, size, label);

    void Centered(Rect2 r, string s, Color c, int size, bool label = false) => Mid(r.GetCenter().X - Width(s, size, label) * 0.5f, r.GetCenter().Y, s, c, size, label);

    void Chip(Rect2 r, string label, bool lit, float a, Action act)
    {
        Round(r, 8, lit ? new Color(Red, a) : new Color(1f, 1f, 1f, 0.09f * a));
        Hit(r, act, a, 8);
        Centered(r, label, new Color(lit ? OnAccent : Colors.White, a), 12);
    }

    void IconButton(Rect2 r, string icon, float size, Color col, float a, Action act)
    {
        Hit(r, act, a, Mathf.RoundToInt(r.Size.Y * 0.5f));
        Ico(icon, r.GetCenter(), size, new Color(col, a));
    }

    void Empty(float x0, float y, float w, float a, string icon, string title, string sub)
    {
        var r = new Rect2(x0, y, w, 84f);
        Card(r, a);
        Ico(icon, new Vector2(x0 + 34f, r.GetCenter().Y), 24f, new Color(Soft, a));
        Mid(x0 + 64f, r.GetCenter().Y - 9f, title, new Color(Colors.White, a), 14);
        Mid(x0 + 64f, r.GetCenter().Y + 10f, Fit(sub, w - 80f, 12), new Color(Soft, a), 12, true);
    }

    string _coverKey = "?";
    Texture2D _cover;

    void Cover(Rect2 r, float a)
    {
        if (_coverKey != NotchData.CoverPath)
        {
            _coverKey = NotchData.CoverPath;
            _cover = LoadCover(_coverKey);
        }
        if (_cover != null)
        {
            _c.DrawTextureRect(_cover, r, false, new Color(1f, 1f, 1f, a));
            return;
        }
        Round(r, Mathf.RoundToInt(r.Size.X * 0.2f), new Color(1f, 1f, 1f, 0.12f * a));
        Ico("music", r.GetCenter(), r.Size.X * 0.55f, new Color(Soft, a));
    }

    static Texture2D LoadCover(string path)
    {
        try
        {
            if (path.Length == 0 || !File.Exists(path)) return null;
            var raw = File.ReadAllBytes(path);
            if (raw.Length < 12) return null;
            var img = new Image();
            var err = raw[0] == 0x89 ? img.LoadPngFromBuffer(raw) : raw[0] == 0xFF ? img.LoadJpgFromBuffer(raw) : raw[0] == 'B' ? img.LoadBmpFromBuffer(raw) : img.LoadWebpFromBuffer(raw);
            if (err != Error.Ok || img.GetWidth() < 2 || img.GetHeight() < 2) return null;
            int side = Math.Min(img.GetWidth(), img.GetHeight());
            img = img.GetRegion(new Rect2I((img.GetWidth() - side) / 2, (img.GetHeight() - side) / 2, side, side));
            img.Convert(Image.Format.Rgba8);
            const int n = 192;
            const float rad = 28f;
            img.Resize(n, n, Image.Interpolation.Lanczos);
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float dx = Mathf.Max(0f, Mathf.Max(rad - x - 0.5f, x + 0.5f - (n - rad))), dy = Mathf.Max(0f, Mathf.Max(rad - y - 0.5f, y + 0.5f - (n - rad)));
                    if (dx <= 0f || dy <= 0f) continue;
                    var c = img.GetPixel(x, y);
                    c.A *= Mathf.Clamp(rad - Mathf.Sqrt(dx * dx + dy * dy) + 0.5f, 0f, 1f);
                    img.SetPixel(x, y, c);
                }
            img.GenerateMipmaps();
            return ImageTexture.CreateFromImage(img);
        }
        catch (Exception) { return null; }
    }

    void Transport(float cx, float cy, float a, float k)
    {
        IconButton(new Rect2(cx - 52f * k, cy - 15f * k, 30f * k, 30f * k), "skip-back", 16f * k, Colors.White, a, () => Tell("prev"));
        var p = new Rect2(cx - 17f * k, cy - 17f * k, 34f * k, 34f * k);
        Round(p, Mathf.RoundToInt(17f * k), new Color(Colors.White, a));
        Hit(p, () => Tell("play"), a, Mathf.RoundToInt(17f * k));
        Ico(NotchData.Playing ? "pause" : "play", p.GetCenter(), 16f * k, new Color(0.05f, 0.05f, 0.06f, a));
        IconButton(new Rect2(cx + 22f * k, cy - 15f * k, 30f * k, 30f * k), "skip-forward", 16f * k, Colors.White, a, () => Tell("next"));
    }

    void PageMusic(float x0, float y, float w, float a)
    {
        if (!NotchData.HasMusic)
        {
            Empty(x0, y, w, a, "music", "Nada sonando", "Reproduce algo en Spotify, YouTube o el navegador.");
            return;
        }
        Card(new Rect2(x0, y, w, 124f), a);
        Cover(new Rect2(x0 + 12f, y + 12f, 100f, 100f), a);
        float x = x0 + 128f, mw = w - 142f;
        Mid(x, y + 23f, Fit(NotchData.Title, mw - 80f, 16), new Color(Colors.White, a), 16);
        Right(x + mw, y + 23f, NotchData.App, new Color(Soft, a), 11, true);
        Mid(x, y + 43f, Fit(NotchData.Artist, mw, 13), new Color(Soft, a), 13, true);
        float len = NotchData.Length, pos = NotchData.Position;
        var rail = new Rect2(x, y + 63f, mw, 4f);
        if (len > 0f)
        {
            Rail(rail, pos / len, Red, a);
            Slider(new Rect2(x, y + 56f, mw, 18f), 0f, (v, send) =>
            {
                NotchData.Seek(v * len);
                if (send) Tell("seek", null, v * len);
            });
            Mid(x, y + 80f, Span(pos), new Color(Soft, a), 11, true);
            Right(x + mw, y + 80f, Span(len), new Color(Soft, a), 11, true);
        }
        Transport(x + mw * 0.5f, y + 98f, a, 1f);
    }

    const float LyricH = 112f, LyricStep = 31f, LyricLead = 0.25f;
    float _lyricY;
    int _lyricAt = -1;
    bool _lyricsUp;

    void StepLyrics(float dt)
    {
        int now = NotchData.HasLyrics ? NotchData.LyricAt(NotchData.Position + LyricLead) : -1;
        bool up = _lyricsUp && _kind == NotchKind.Detail;
        _lyricsUp = false;
        if (!up || Mathf.Abs(now - _lyricY) > 3f) _lyricY = now;
        else _lyricY = Mathf.Lerp(_lyricY, now, 1f - Mathf.Exp(-dt * 9f));
        if (Mathf.Abs(now - _lyricY) < 0.01f) _lyricY = now;
        _lyricAt = now;
    }

    int LyricKey => HashCode.Combine(_lyricAt, Mathf.RoundToInt(_lyricY * 60f));

    static string Spent(int min) => min < 60 ? min + " min" : min % 60 == 0 ? min / 60 + " h" : $"{min / 60} h {min % 60:00}";

    void PaintDay(Rect2 r, float a)
    {
        Card(r, a);
        float x = r.Position.X + 14f, y = r.Position.Y, lw = r.Size.X * 0.36f;
        Mid(x, y + 18f, "Hoy", new Color(Soft, a), 12, true);
        Mid(x, y + 44f, Spent(NotchData.DayTotal), new Color(Colors.White, a), 24);
        int n = NotchData.Week.Count, peak = 60;
        foreach (var d in NotchData.Week) peak = Math.Max(peak, d.Min);
        float step = lw / Math.Max(1, n), bw = Mathf.Min(12f, step - 5f), floor = y + 114f;
        for (int i = 0; i < n; i++)
        {
            var (day, min) = NotchData.Week[i];
            bool now = i == n - 1;
            float cx = x + step * (i + 0.5f), tall = Mathf.Max(3f, 42f * min / peak);
            Round(new Rect2(cx - bw * 0.5f, floor - tall, bw, tall), Mathf.RoundToInt(Mathf.Min(3f, tall * 0.5f)), now ? new Color(Red, a) : new Color(1f, 1f, 1f, (min > 0 ? 0.34f : 0.13f) * a));
            Mid(cx - Width(day, 10, true) * 0.5f, floor + 13f, day, new Color(now ? Colors.White : Soft, a), 10, true);
        }
        float rx = x + lw + 22f, rw = r.End.X - 14f - rx;
        for (int i = 0; i < Math.Min(4, NotchData.DayApps.Count); i++)
        {
            var (name, min) = NotchData.DayApps[i];
            float ry = y + 18f + i * 32f;
            var time = Spent(min);
            Mid(rx, ry, Fit(name, rw - Width(time, 11, true) - 10f, 12), new Color(Colors.White, a), 12);
            Right(rx + rw, ry, time, new Color(Soft, a), 11, true);
            Rail(new Rect2(rx, ry + 11f, rw, 3f), min / (float)Math.Max(1, NotchData.DayApps[0].Min), i == 0 ? Red : Soft, a);
        }
    }

    void PaintLyrics(Rect2 r, float a)
    {
        _lyricsUp = true;
        Card(r, a);
        float cx = r.GetCenter().X, cy = r.GetCenter().Y, w = r.Size.X - 32f;
        for (int i = Mathf.Max(0, Mathf.FloorToInt(_lyricY) - 1); i <= Mathf.Min(NotchData.Lyrics.Count - 1, Mathf.CeilToInt(_lyricY) + 1); i++)
        {
            float d = i - _lyricY, far = Mathf.Abs(d);
            if (far >= 1.6f) continue;
            float k = Mathf.Clamp(1f - far, 0f, 1f), show = Mathf.Lerp(0.5f, 1f, k) * Mathf.Clamp((1.6f - far) / 0.5f, 0f, 1f);
            var (at, text) = NotchData.Lyrics[i];
            float y = cy + d * LyricStep;
            if (text.Length == 0)
            {
                for (int j = -1; j <= 1; j++) _c.DrawCircle(new Vector2(cx + j * 11f, y), 2.4f, new Color(1f, 1f, 1f, a * show), true, -1f, true);
                continue;
            }
            int size = far < 0.5f ? 17 : 13;
            while (size > 12 && Width(text, size) > w) size--;
            var said = Fit(text, w, size);
            Mid(cx - Width(said, size) * 0.5f, y, said, new Color(Soft.Lerp(Colors.White, k), a * show), size);
            if (far > 0.1f) _hits.Add(new HitBox(new Rect2(r.Position.X, y - LyricStep * 0.5f, r.Size.X, LyricStep), () => { NotchData.Seek(at); Tell("seek", null, at); }));
        }
    }

    void PageNotices(float x0, float top, float w, float h, float a)
    {
        var all = NotchData.Notices;
        if (all.Count == 0)
        {
            Empty(x0, top, w, a, "bell", "Sin notificaciones", "Aquí salen las de Windows en cuanto lleguen.");
            return;
        }
        int rows = Mathf.Clamp((int)((h - 27f) / 50f), 1, Mathf.Min(4, all.Count));
        _noticeAt = Mathf.Clamp(_noticeAt, 0, (all.Count - 1) / rows * rows);
        float y = top;
        for (int i = _noticeAt; i < Mathf.Min(all.Count, _noticeAt + rows); i++)
        {
            var n = all[i];
            var r = new Rect2(x0, y, w, 45f);
            Card(r, a);
            var chip = new Rect2(x0 + 9f, y + 8f, 29f, 29f);
            Round(chip, 8, new Color(1f, 1f, 1f, 0.1f * a));
            Centered(chip, n.App.Length > 0 && !char.IsSurrogate(n.App[0]) ? n.App[..1].ToUpperInvariant() : "·", new Color(Colors.White, a), 13);
            var tail = Since(n.At);
            float tw = Width(tail, 11, true), mw = w - 48f - 44f - tw;
            Mid(x0 + 48f, y + 15f, Fit(n.Title.Length > 0 ? n.Title : n.App, mw, 13), new Color(Colors.White, a), 13);
            Mid(x0 + 48f, y + 31f, Fit(n.Title.Length > 0 ? n.App + (n.Text.Length > 0 ? " · " + n.Text : "") : "Notificación", w - 96f, 11), new Color(Soft, a), 11, true);
            Right(r.End.X - 38f, y + 15f, tail, new Color(Soft, a), 11, true);
            IconButton(new Rect2(r.End.X - 32f, y + 10f, 25f, 25f), "x", 14f, Soft, a, () => Tell("notice_drop", n.Id));
            y += 50f;
        }
        y = top + rows * 50f + 1f;
        Mid(x0 + 2f, y + 13f, all.Count == 1 ? "1 notificación" : all.Count + " notificaciones", new Color(Soft, a), 12, true);
        Chip(new Rect2(x0 + w - 96f, y, 96f, 26f), "Borrar todo", false, a, () => Tell("notice_clear"));
        if (all.Count <= rows) return;
        IconButton(new Rect2(x0 + w - 162f, y, 26f, 26f), "chevron-left", 16f, _noticeAt > 0 ? Colors.White : Dim, a, () => _noticeAt = Math.Max(0, _noticeAt - rows));
        IconButton(new Rect2(x0 + w - 132f, y, 26f, 26f), "chevron-right", 16f, _noticeAt + rows < all.Count ? Colors.White : Dim, a, () => { if (_noticeAt + rows < NotchData.Notices.Count) _noticeAt += rows; });
    }

    void PaintCalendar(float x0, float y, float cw, float a)
    {
        var cal = new Rect2(x0, y, cw, CalH);
        Card(cal, a);
        var month = new DateTime(DateTime.Today.Year, DateTime.Today.Month, 1).AddMonths(_calShift);
        Mid(x0 + 14f, y + 20f, LongMonths[month.Month - 1] + " " + month.Year, new Color(Colors.White, a), 13);
        IconButton(new Rect2(cal.End.X - 58f, y + 8f, 24f, 24f), "chevron-left", 15f, Soft, a, () => _calShift--);
        IconButton(new Rect2(cal.End.X - 32f, y + 8f, 24f, 24f), "chevron-right", 15f, Soft, a, () => _calShift++);
        float cell = (cw - 20f) / 7f, gy = y + 38f;
        for (int i = 0; i < 7; i++) Centered(new Rect2(x0 + 10f + i * cell, gy, cell, 18f), "DLMMJVS"[i].ToString(), new Color(Soft, a), 11, true);
        gy += 20f;
        int first = (int)month.DayOfWeek, days = DateTime.DaysInMonth(month.Year, month.Month);
        for (int d = 1; d <= days; d++)
        {
            int at = first + d - 1;
            var c = new Rect2(x0 + 10f + at % 7 * cell, gy + at / 7 * 24f, cell, 24f);
            var date = month.AddDays(d - 1);
            bool today = date == DateTime.Today;
            if (today) Round(new Rect2(c.GetCenter() - new Vector2(11f, 11f), new Vector2(22f, 22f)), 7, new Color(Red, a));
            Centered(c, d.ToString(), new Color(today ? OnAccent : at % 7 == 0 ? Soft : Colors.White, a), 12, !today);
            if (!today && NotchData.Reminders.Exists(m => m.Due.Date == date)) _c.DrawCircle(c.GetCenter() + new Vector2(0f, 10f), 1.7f, new Color(Amber, a), true, -1f, true);
        }
    }

    void PaintHours(float rx, float y, float rw, float a)
    {
        var sky = NotchData.Sky;
        Card(new Rect2(rx, y, rw, 96f), a);
        if (sky == null)
        {
            Ico("cloud", new Vector2(rx + 28f, y + 48f), 24f, new Color(Soft, a));
            Mid(rx + 52f, y + 48f, "Cargando el clima", new Color(Soft, a), 12, true);
        }
        else
        {
            Ico(sky.Icon, new Vector2(rx + 27f, y + 26f), 28f, new Color(SkyColor(sky.Icon), a));
            Mid(rx + 50f, y + 26f, sky.Temp + "°", new Color(Colors.White, a), 24);
            float tx = rx + 58f + Width(sky.Temp + "°", 24), tw = rx + rw - 12f - tx;
            Mid(tx, y + 18f, Fit(Cap(sky.Sky) + (sky.Place.Length > 0 ? " · " + sky.Place : ""), tw, 12), new Color(Colors.White, a), 12);
            Mid(tx, y + 35f, Fit($"{sky.Max}° / {sky.Min}° · lluvia {sky.Rain}% · viento {sky.Wind} km/h", tw, 11), new Color(Soft, a), 11, true);
            float hw = (rw - 16f) / 5f;
            for (int i = 0; i < Mathf.Min(5, sky.Hours.Count); i++)
            {
                var h = sky.Hours[i];
                float hx = rx + 8f + i * hw;
                Centered(new Rect2(hx, y + 50f, hw, 14f), _h24 || !int.TryParse(h.At.Split(':')[0], out int hh) ? h.At : (hh % 12 == 0 ? 12 : hh % 12) + (hh < 12 ? " am" : " pm"), new Color(Soft, a), 10, true);
                Ico(h.Icon, new Vector2(hx + hw * 0.5f - 13f, y + 78f), 15f, new Color(SkyColor(h.Icon), a));
                Mid(hx + hw * 0.5f, y + 78f, h.Temp + "°", new Color(Colors.White, a), 12);
            }
        }
    }

    void PaintPending(float rx, float ry, float rw, float a)
    {
        Card(new Rect2(rx, ry, rw, 108f), a);
        Mid(rx + 12f, ry + 17f, "Recordatorios", new Color(Colors.White, a), 12);
        float bx = rx + rw - 8f;
        foreach (var (label, min, bw) in new[] { ("+1 h", 60, 40f), ("+30 min", 30, 56f), ("+10 min", 10, 56f) })
        {
            bx -= bw;
            Chip(new Rect2(bx, ry + 6f, bw, 22f), label, false, a, () => Tell("reminder_add", null, min, "Recordatorio"));
            bx -= 4f;
        }
        if (NotchData.Reminders.Count == 0)
        {
            Mid(rx + 12f, ry + 58f, "Nada pendiente", new Color(Soft, a), 12, true);
            Mid(rx + 12f, ry + 76f, Fit("Díselo al sapo o escríbelo en Preferencias.", rw - 24f, 11), new Color(Soft, a), 11, true);
            return;
        }
        for (int i = 0; i < Mathf.Min(3, NotchData.Reminders.Count); i++)
        {
            var m = NotchData.Reminders[i];
            float my = ry + 44f + i * 23f;
            var when = When(m.Due);
            Ico(m.Repeat == "no" ? "alarm-clock" : "rotate-ccw", new Vector2(rx + 19f, my), 13f, new Color(Amber, a));
            Mid(rx + 32f, my, Fit(m.Text, rw - 74f - Width(when, 11, true), 12), new Color(Colors.White, a), 12);
            Right(rx + rw - 32f, my, when, new Color(Soft, a), 11, true);
            IconButton(new Rect2(rx + rw - 28f, my - 10f, 20f, 20f), "x", 12f, Soft, a, () => Tell("reminder_del", m.Id));
        }
    }

    static string Cap(string s) => s.Length > 0 ? char.ToUpperInvariant(s[0]) + s[1..] : s;

    void PaintClock(string id, Rect2 r, float a)
    {
        Card(r, a);
        if (id == "panel_temporizador") PaintTimer(r.Position.X, r.Position.Y, r.Size.X, a);
        else if (id == "panel_cronometro") PaintWatch(r.Position.X, r.Position.Y, r.Size.X, a);
        else PaintFocus(r.Position.X, r.Position.Y, r.Size.X, a);
    }

    void PaintTimer(float x0, float y, float tw, float a)
    {
        bool plain = TimerOn && _pomo == 0;
        Mid(x0 + 14f, y + 18f, "Temporizador", new Color(Soft, a), 12, true);
        Mid(x0 + 14f, y + 48f, plain ? Remaining() : "0:00", new Color(plain ? Colors.White : Soft, a), 26);
        Rail(new Rect2(x0 + 14f, y + 70f, tw - 28f, 3f), plain ? (float)((_timerEnd - DateTime.Now).TotalSeconds / (_timerMin * 60.0)) : 0f, Red, a);
        float cw = (tw - 28f - 12f) / 4f;
        for (int i = 0; i < 4; i++)
        {
            int m = TimerSteps[i];
            Chip(new Rect2(x0 + 14f + i * (cw + 4f), y + 82f, cw, 22f), m.ToString(), plain && _timerMin == m, a, () => { _pomo = 0; StartTimer(m); });
        }
        if (plain) Chip(new Rect2(x0 + 14f, y + 110f, tw - 28f, 22f), "Cancelar", false, a, StopTimer);
        else Mid(x0 + 14f, y + 121f, "minutos", new Color(Soft, a), 11, true);
    }

    void PaintWatch(float x1, float y, float tw, float a)
    {
        bool any = WatchOn || _watch > TimeSpan.Zero;
        Mid(x1 + 14f, y + 18f, "Cronómetro", new Color(Soft, a), 12, true);
        Mid(x1 + 14f, y + 48f, WatchText(), new Color(any ? Colors.White : Soft, a), 26);
        Chip(new Rect2(x1 + 14f, y + 82f, tw - 28f, 22f), WatchOn ? "Pausar" : any ? "Seguir" : "Iniciar", WatchOn, a, WatchToggle);
        if (any) Chip(new Rect2(x1 + 14f, y + 110f, tw - 28f, 22f), "Reiniciar", false, a, WatchReset);
    }

    void PaintFocus(float x2, float y, float tw, float a)
    {
        bool focus = _pomo % 2 == 1;
        Mid(x2 + 14f, y + 18f, _pomo == 0 ? "Foco 25 / 5" : focus ? "Foco" : "Descanso", new Color(Soft, a), 12, true);
        Mid(x2 + 14f, y + 48f, _pomo > 0 ? Remaining() : "25:00", new Color(_pomo > 0 ? Colors.White : Soft, a), 26);
        for (int i = 0; i < 4; i++) Rail(new Rect2(x2 + 14f + i * ((tw - 28f + 4f) / 4f), y + 70f, (tw - 28f - 12f) / 4f, 3f), _pomo > i * 2 + 1 ? 1f : _pomo == i * 2 + 1 ? 1f - (float)((_timerEnd - DateTime.Now).TotalSeconds / (_timerMin * 60.0)) : 0f, Red, a);
        Chip(new Rect2(x2 + 14f, y + 82f, tw - 28f, 22f), _pomo > 0 ? "Terminar" : "Empezar", _pomo > 0, a, PomoToggle);
        Mid(x2 + 14f, y + 121f, _pomo > 0 ? $"Ciclo {(_pomo + 1) / 2} de 4" : "4 ciclos", new Color(Soft, a), 11, true);
    }

    void Graph(Rect2 r, int[] data, float max, Color col, float a)
    {
        int n = data.Length;
        var line = new List<Vector2>();
        for (int i = 0; i < n; i++)
            if (data[i] >= 0) line.Add(new Vector2(r.Position.X + r.Size.X * i / (n - 1f), r.End.Y - r.Size.Y * Mathf.Clamp(data[i] / max, 0f, 1f)));
        _c.DrawLine(new Vector2(r.Position.X, r.End.Y), r.End, new Color(1f, 1f, 1f, 0.1f * a), 1f);
        if (line.Count < 2) return;
        var pts = new Vector2[line.Count * 2];
        var cols = new Color[pts.Length];
        for (int i = 1; i < line.Count; i++)
        {
            var quad = new[] { line[i - 1], line[i], new Vector2(line[i].X, r.End.Y), new Vector2(line[i - 1].X, r.End.Y) };
            _c.DrawPrimitive(quad, new[] { new Color(col, 0.24f * a), new Color(col, 0.24f * a), new Color(col, 0f), new Color(col, 0f) }, null);
        }
        _c.DrawPolyline(line.ToArray(), new Color(col, a), 1.6f, true);
    }

    void PaintGraph(string id, Rect2 r, float a)
    {
        var h = SysStats.History();
        int peak = 64;
        foreach (var v in h.Net) peak = Math.Max(peak, v);
        (string Icon, string Name, string Val, string Sub, int[] Data, float Max, Color Col) it = id switch
        {
            "g_cpu" => ("cpu", "CPU", Pct(SysStats.Cpu), System.Environment.ProcessorCount + " hilos", h.Cpu, 100f, Water),
            "g_gpu" => ("gpu", "GPU", Pct(SysStats.Gpu), "", h.Gpu, 100f, Spark),
            "g_ram" => ("memory-stick", "RAM", Pct(SysStats.Ram), SysStats.RamUsed.ToString("0.0") + " / " + SysStats.RamTotal.ToString("0") + " GB", h.Ram, 100f, Tummy),
            _ => ("network", "Red", SysStats.Down < 0 ? "--" : Rate(SysStats.Down), SysStats.Up < 0 ? "" : "sube " + Rate(SysStats.Up), h.Net, peak * 1.15f, Amber),
        };
        Card(r, a);
        Ico(it.Icon, r.Position + new Vector2(20f, 18f), 15f, new Color(Soft, a));
        Mid(r.Position.X + 34f, r.Position.Y + 18f, it.Name, new Color(Soft, a), 12, true);
        if (it.Sub.Length > 0) Mid(r.Position.X + 42f + Width(it.Name, 12, true), r.Position.Y + 18f, it.Sub, new Color(Soft, a * 0.75f), 11, true);
        Right(r.End.X - 12f, r.Position.Y + 18f, it.Val, new Color(Colors.White, a), 14);
        Graph(new Rect2(r.Position.X + 12f, r.Position.Y + 32f, r.Size.X - 24f, 31f), it.Data, it.Max, it.Col, a);
    }

    void PaintLevel(string id, Rect2 r, float a)
    {
        float x = r.Position.X, cy = r.GetCenter().Y, w = r.Size.X;
        Card(r, a);
        if (id == "b_disco")
        {
            Ico("hard-drive", new Vector2(x + 20f, cy), 15f, new Color(Soft, a));
            var free = _diskFree + " GB libres";
            Rail(new Rect2(x + 36f, cy - 2f, w - 60f - Width(free, 12), 4f), _disk / 100f, _disk > 90 ? Warn : Colors.White, a);
            Right(x + w - 12f, cy, free, new Color(Colors.White, a), 12);
            return;
        }
        if (id == "b_brillo")
        {
            Ico("sun", new Vector2(x + 20f, cy), 15f, new Color(Soft, a));
            var rail = new Rect2(x + 36f, cy - 2f, w - 94f, 4f);
            Rail(rail, NotchData.Bright / 100f, Sun, a);
            Slider(rail.Grow(11f), 0.15f, (v, send) =>
            {
                NotchData.Bright = Mathf.RoundToInt(v * 100f);
                if (send) Tell("bright", null, NotchData.Bright);
            }, 11f);
            Right(x + w - 12f, cy, NotchData.Bright + "%", new Color(Colors.White, a), 12);
            return;
        }
        Icon("bateria", new Vector2(x + 20f, cy), 7.5f, a);
        Rail(new Rect2(x + 36f, cy - 2f, w - 94f, 4f), SysStats.Battery / 100f, SysStats.Battery < 20 ? Warn : Tummy, a);
        Right(x + w - 12f, cy, SysStats.Battery + "%", new Color(Colors.White, a), 12);
    }

    void PaintTool(string id, Rect2 r, float a)
    {
        var t = Array.Find(Tools, x => "t_" + x.Id == id);
        bool lit = t.Id == "calma" && _in.Calm || t.Id == "cursor" && _in.Hand || t.Id == "micro" && NotchData.MicOff || t.Id == "despierta" && NotchTools.Awake, off = _in.Game && t.Id is not ("calma" or "cursor" or "micro" or "despierta") || t.Id == "chat" && _in.Docked;
        Round(r, 12, lit ? new Color(Red, a) : new Color(Tile, Tile.A * a));
        Hit(r, () =>
        {
            if (off) return;
            var clips = Where("portapapeles", "lista_copiados");
            if (t.Id == "chat") _event = NotchEvent.Chat;
            else if (t.Id == "calma") _event = NotchEvent.Calm;
            else if (t.Id == "comida") _event = NotchEvent.Feed;
            else if (t.Id == "cursor") _event = NotchEvent.Cursor;
            else if (t.Id == "micro")
            {
                NotchData.MicOff = !NotchData.MicOff;
                NotchData.Rev++;
                Tell("mic", null, NotchData.MicOff ? 1 : 0);
            }
            else if (t.Id == "despierta") NotchTools.KeepAwake(!NotchTools.Awake);
            else if (t.Id == "color") Pipette.Start();
            else if (t.Id == "portapapeles" && Has(clips, "lista_copiados") && clips != _page && !NotchData.ClipsOff) { Go(clips); return; }
            else NotchTools.Run(t.Id, _hwnd);
            if (t.Id is "captura" or "portapapeles" or "chat" or "cursor" or "comida" or "color") { _hover = _detail = false; }
        }, a, 12);
        var ink = lit ? OnAccent : off ? Dim : Colors.White;
        Ico(t.Icon, new Vector2(r.GetCenter().X, r.Position.Y + 25f), 20f, new Color(ink, a));
        Centered(new Rect2(r.Position.X, r.Position.Y + 42f, r.Size.X, 16f), Fit(t.Name, r.Size.X - 6f, 11), new Color(lit ? OnAccent : Soft, a), 11, true);
    }

    float IaRowH => _ia.Count > 4 ? 48f : 70f;

    void PageIa(float x0, float y, float w, float h, float a)
    {
        if (_ia.Count == 0)
        {
            Empty(x0, y, w, a, "gauge", "Sin cuentas de IA", "Agrega Claude o Codex en Preferencias.");
            return;
        }
        float rh = h + Pad < Mathf.Min(6, _ia.Count) * IaRowH - 0.5f ? 48f : IaRowH, k = rh / 70f, bs = 40f * k;
        for (int i = 0; i < Mathf.Min((int)((h + Pad + 0.5f) / rh), Mathf.Min(6, _ia.Count)); i++)
        {
            var it = _ia[i];
            var r = new Rect2(x0, y + i * rh, w, rh - Pad);
            Card(r, a);
            var box = new Rect2(x0 + 32f - bs * 0.5f, r.GetCenter().Y - bs * 0.5f, bs, bs);
            Round(box, Mathf.RoundToInt(11f * k), new Color(Brand(it.Who), 0.15f * a));
            Ico(it.Who, box.GetCenter(), 22f * k, new Color(Brand(it.Who), a));
            Mid(x0 + 64f, r.Position.Y + 23f * k, Fit(it.Name, 116f, 13), new Color(Colors.White, a), 13);
            Mid(x0 + 64f, r.Position.Y + 42f * k, Fit(it.Reset is { } rs ? "Reinicia en " + Ago(rs - DateTimeOffset.Now) : it.Five < 0f ? "Sin datos" : "Al corriente", 124f, 11), new Color(Soft, a), 11, true);
            float bx = x0 + 196f, bw = w - 196f - 14f;
            foreach (var (label, v, dy) in new[] { ("5 h", it.Five, 21f * k), ("7 días", it.Seven, 43f * k) })
            {
                Mid(bx, r.Position.Y + dy, label, new Color(Soft, a), 11, true);
                Rail(new Rect2(bx + 44f, r.Position.Y + dy - 2f, bw - 44f - 44f, 4f), v / 100f, v >= 70f ? IaColor(v) : Brand(it.Who), a);
                Right(bx + bw, r.Position.Y + dy, v < 0f ? "--" : Mathf.RoundToInt(v) + "%", new Color(v >= 70f ? IaColor(v) : Colors.White, a), 12);
            }
        }
    }

    static string KindOf(string id) => Blocks.TryGetValue(id, out var block) ? block : id switch
    {
        "reloj" or "clima" or "recordatorio" => "tarjeta",
        "musica" => "cancion",
        "ia" => "ia",
        "temporizador" or "cronometro" or "sonido" => "boton",
        "titulo" or "sapo" or "ajustes" or "flecha" => "",
        _ => "dato",
    };

    bool Live(string id) => KindOf(id) switch
    {
        "" => false,
        "cancion" => NotchData.HasMusic,
        "letra" => NotchData.HasLyrics,
        "dia" => NotchData.DayTotal > 0,
        "baterias" => NotchData.Batteries.Count > 0,
        "barra" => id switch { "b_bateria" => SysStats.Battery >= 0, "b_brillo" => NotchData.Bright >= 0, _ => true },
        "ia" => _ia.Count > 0,
        "dato" => StatOf(id, out _, out _, out _),
        _ => true,
    };

    static int Most(string kind, bool narrow) => kind switch
    {
        "tarjeta" or "panel" => narrow ? 2 : 3,
        "dato" => narrow ? 2 : 4,
        "boton" => narrow ? 1 : 3,
        "grafica" or "barra" => narrow ? 1 : 2,
        "herramienta" => narrow ? 4 : 6,
        _ => 1,
    };

    static float Least(string kind) => kind switch { "avisos" => 128f, "copiados" or "notas" => 104f, "apps" => 82f, "cuentas" => 90f, _ => 999f };

    float Tall(string kind) => kind switch
    {
        "tarjeta" => 58f,
        "cancion" => 52f,
        "boton" => 26f,
        "reproductor" => NotchData.HasMusic ? 124f : 84f,
        "letra" => LyricH,
        "avisos" => NotchData.Notices.Count == 0 ? 84f : Mathf.Min(4, NotchData.Notices.Count) * 50f + 28f,
        "copiados" => NotchData.Clips.Count == 0 ? 84f : Mathf.Min(ClipRows, NotchData.Clips.Count) * 38f + 28f,
        "notas" => NotesTall(),
        "apps" => AppsTall(),
        "cuentas" => _ia.Count == 0 ? 84f : Mathf.Min(6, _ia.Count) * IaRowH - Pad,
        "calendario" => CalH,
        "horas" => 96f,
        "pendientes" => 108f,
        "panel" or "dia" => 142f,
        "grafica" => 72f,
        "barra" or "baterias" => 40f,
        "herramienta" => 66f,
        "juego" => GameH,
        _ => TileH,
    };

    readonly record struct Slot(string Id, string Kind, Rect2 R, bool First);

    float Plan(float w, out List<Slot> slots)
    {
        var ids = new List<string>();
        foreach (var id in Contents(_page))
            if (Live(id)) ids.Add(id);
        slots = new List<Slot>();
        int at = 0;
        return ids.Count == 0 ? 84f : Flow(ids, ref at, w, H - 16f - PageTop, false, slots);
    }

    float Flow(List<string> ids, ref int at, float w, float room, bool narrow, List<Slot> into)
    {
        var rows = new List<(int At, int N, float Tall, float Want, List<Slot> Side)>();
        float used = 0f;
        while (at < ids.Count)
        {
            var kind = KindOf(ids[at]);
            if (narrow && (kind is "calendario" or "dia" or "apps" or "juego")) break;
            int n = 1, most = Most(kind, narrow), start = at, run = 1;
            while (at + run < ids.Count && KindOf(ids[at + run]) == kind) run++;
            if (kind == "herramienta") most = Mathf.CeilToInt(run / Mathf.Ceil(run / (float)most));
            while (n < most && at + n < ids.Count && KindOf(ids[at + n]) == kind) n++;
            float want = Tall(kind), tall = Mathf.Min(want, Least(kind)), next = used + (rows.Count > 0 ? Pad : 0f) + tall;
            if (next > room) break;
            used = next;
            at += n;
            List<Slot> side = null;
            if (kind == "calendario") Flow(ids, ref at, w - CalW - Pad, CalH, true, side = new List<Slot>());
            rows.Add((start, n, tall, want, side));
        }
        float spare = room - used, y = 0f;
        foreach (var row in rows)
        {
            float more = Mathf.Min(spare, row.Want - row.Tall), tall = row.Tall + more, cw = (w - Pad * (row.N - 1)) / row.N;
            spare -= more;
            if (row.Side is { Count: > 0 })
            {
                cw = CalW;
                foreach (var s in row.Side) into.Add(s with { R = new Rect2(s.R.Position + new Vector2(CalW + Pad, y), s.R.Size) });
            }
            for (int j = 0; j < row.N; j++) into.Add(new Slot(ids[row.At + j], KindOf(ids[row.At + j]), new Rect2(j * (cw + Pad), y, cw, tall), j == 0));
            y += tall + Pad;
        }
        return Mathf.Max(0f, y - Pad);
    }

    void PaintBlocks(float x0, float w, float a)
    {
        Plan(w, out var slots);
        if (slots.Count == 0)
        {
            Empty(x0, PageTop, w, a, "plus", "Aquí no hay nada", "Agrega lo que quieras en Preferencias, Notch");
            return;
        }
        float bx = x0;
        foreach (var s in slots)
        {
            var r = new Rect2(s.R.Position + new Vector2(x0, PageTop), s.R.Size);
            float x = r.Position.X, y = r.Position.Y, rw = r.Size.X, h = r.Size.Y;
            switch (s.Kind)
            {
                case "tarjeta": HomeCard(s.Id, r, a); break;
                case "cancion": HomeSong(r, a); break;
                case "ia": HomeIa(r, a); break;
                case "boton": bx = HomeButton(s.Id, s.First ? x : bx, y, a); break;
                case "reproductor": PageMusic(x, y, rw, a); break;
                case "letra": PaintLyrics(r, a); break;
                case "dia": PaintDay(r, a); break;
                case "avisos": PageNotices(x, y, rw, h, a); break;
                case "calendario": PaintCalendar(x, y, rw, a); break;
                case "horas": PaintHours(x, y, rw, a); break;
                case "pendientes": PaintPending(x, y, rw, a); break;
                case "panel": PaintClock(s.Id, r, a); break;
                case "grafica": PaintGraph(s.Id, r, a); break;
                case "barra": PaintLevel(s.Id, r, a); break;
                case "baterias": PaintBatteries(x, y, rw, a); break;
                case "herramienta": PaintTool(s.Id, r, a); break;
                case "copiados": PageClips(x, y, rw, h, a); break;
                case "notas": PageNotes(x, y, rw, h, a); break;
                case "apps": PageVolume(x, y, rw, h, a); break;
                case "juego": _arenaY = y; PageGame(x, y, rw, a); break;
                case "cuentas": PageIa(x, y, rw, h, a); break;
                default: HomeStat(s.Id, r, a); break;
            }
        }
    }

    void HomeCard(string id, Rect2 r, float a)
    {
        float x = r.Position.X, y = r.Position.Y, w = r.Size.X;
        Card(r, a);
        Hit(r, () => TopClick(id), a, 12);
        if (id == "reloj")
        {
            Mid(x + 14f, y + 22f, Clock(DateTime.Now), new Color(Colors.White, a), 20);
            Mid(x + 14f, y + 42f, DateText(DateTime.Now), new Color(Soft, a), 12, true);
        }
        else if (id == "clima")
        {
            var sky = NotchData.Sky;
            Ico(sky?.Icon ?? "cloud", new Vector2(x + 27f, y + 29f), 26f, new Color(SkyColor(sky?.Icon), a));
            Mid(x + 50f, y + 20f, sky == null ? "Clima" : sky.Temp + "°", new Color(Colors.White, a), 17);
            Mid(x + 50f, y + 41f, Fit(sky == null ? "Cargando" : Cap(sky.Sky), w - 60f, 11), new Color(Soft, a), 11, true);
        }
        else
        {
            bool has = NotchData.Reminders.Count > 0;
            Ico("alarm-clock", new Vector2(x + 25f, y + 29f), 21f, new Color(has ? Amber : Soft, a));
            Mid(x + 46f, y + 20f, Fit(has ? NotchData.Reminders[0].Text : "Recordatorios", w - 56f, 13), new Color(Colors.White, a), 13);
            Mid(x + 46f, y + 41f, has ? When(NotchData.Reminders[0].Due) : "Nada pendiente", new Color(Soft, a), 11, true);
        }
    }

    void HomeSong(Rect2 r, float a)
    {
        float x = r.Position.X, y = r.Position.Y, w = r.Size.X;
        Card(r, a);
        Hit(r, () => TopClick("musica"), a, 12);
        Cover(new Rect2(x + 8f, y + 8f, 36f, 36f), a);
        Mid(x + 56f, y + 18f, Fit(NotchData.Title, w - 190f, 13), new Color(Colors.White, a), 13);
        int line = NotchData.HasLyrics && NotchData.Playing ? NotchData.LyricAt(NotchData.Position + LyricLead) : -1;
        bool sung = line >= 0 && NotchData.Lyrics[line].Text.Length > 0;
        Mid(x + 56f, y + 35f, Fit(sung ? NotchData.Lyrics[line].Text : NotchData.Artist, w - 190f, 11), new Color(sung ? Tummy : Soft, a), 11, true);
        Transport(x + w - 64f, y + 26f, a, 0.86f);
    }

    void HomeIa(Rect2 area, float a)
    {
        int n = Mathf.Min(2, _ia.Count);
        float iw = (area.Size.X - Pad * (n - 1)) / n, y = area.Position.Y;
        for (int i = 0; i < n; i++)
        {
            var r = new Rect2(area.Position.X + i * (iw + Pad), y, iw, TileH);
            Card(r, a);
            Hit(r, () => TopClick("ia"), a, 12);
            Ico(_ia[i].Who, new Vector2(r.Position.X + 22f, y + 21f), 18f, new Color(Brand(_ia[i].Who), a));
            Mid(r.Position.X + 42f, y + 14f, Fit(_ia[i].Name, iw - 100f, 12), new Color(Colors.White, a), 12);
            Right(r.End.X - 12f, y + 14f, _ia[i].Five < 0f ? "--" : Mathf.RoundToInt(_ia[i].Five) + "%", new Color(Colors.White, a), 12);
            Rail(new Rect2(r.Position.X + 42f, y + 28f, iw - 54f, 4f), _ia[i].Five / 100f, _ia[i].Five >= 70f ? IaColor(_ia[i].Five) : Brand(_ia[i].Who), a);
        }
    }

    void HomeStat(string id, Rect2 r, float a)
    {
        StatOf(id, out var name, out var val, out var col);
        Card(r, a);
        Hit(r, () => TopClick(id), a, 12);
        var c = new Vector2(r.Position.X + 21f, r.Position.Y + 21f);
        if (id == "fecha") Ico("calendar-days", c, 17f, new Color(Soft, a));
        else Icon(id, c, 8.5f, a);
        Mid(r.Position.X + 40f, r.Position.Y + 13f, name, new Color(Soft, a), 11, true);
        Mid(r.Position.X + 40f, r.Position.Y + 29f, Fit(val, r.Size.X - 48f, 13), new Color(col, a), 13);
    }

    float HomeButton(string id, float x, float y, float a)
    {
        if (id == "sonido")
        {
            var r = new Rect2(x, y, 34f, 26f);
            Chip(r, "", _soundOn, a, () => { _soundOn = !_soundOn; _event = NotchEvent.Sound; });
            Ico(_soundOn ? "volume-2" : "volume-x", r.GetCenter(), 15f, new Color(_soundOn ? OnAccent : Soft, a));
            return x + 34f + Pad;
        }
        if (id == "cronometro")
        {
            Chip(new Rect2(x, y, 88f, 26f), WatchOn ? WatchText() : "Cronómetro", WatchOn, a, WatchToggle);
            return x + 88f + Pad;
        }
        Ico("hourglass", new Vector2(x + 9f, y + 13f), 14f, new Color(Soft, a));
        x += 24f;
        foreach (int m in TimerSteps)
        {
            Chip(new Rect2(x, y, 54f, 26f), m + " min", TimerOn && _pomo == 0 && _timerMin == m, a, () => { _pomo = 0; StartTimer(m); });
            x += 54f + Pad;
        }
        if (!TimerOn) return x;
        Chip(new Rect2(x, y, 72f, 26f), "Cancelar", false, a, StopTimer);
        return x + 72f + Pad;
    }
}
