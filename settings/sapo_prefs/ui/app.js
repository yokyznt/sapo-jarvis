const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
let S = null;
let savedTimer = 0;
let pairTimer = 0;

const ENERGY = { Zen: "Casi no se mueve. Ideal para concentrarte.", Normal: "Brinca y curiosea de vez en cuando.", Travieso: "Más inquieto y juguetón." };
const NOTCH = { principal: "Isla arriba del monitor principal.", arriba: "Isla en el monitor de arriba.", apagado: "Sin isla." };
const LISTEN = {
  siempre: "Oye todo y decide cuándo meterse a la plática.",
  palabra: "Solo despierta cuando dices la palabra clave.",
  apagado: "No usa el micrófono para nada.",
  ptt: "Solo te oye mientras mantienes la tecla; lo que digas es una orden.",
};
const ENGINE = { texto: "Busca la frase en lo que transcribe. No necesita modelo.", oww: "Modelo de palabra clave. Más rápido y ligero." };
const SIZES = ["Chico", "Mediano", "Grande"];
const SCALE = [0.62, 0.8, 1];
const FMT = {
  pct: v => Math.round(v * 100) + "%",
  min: v => v + "m",
  st: v => (v > 0 ? "+" : "") + Number(v).toFixed(1),
  x: v => Number(v).toFixed(2) + "×",
  s: v => v + "s",
  thr: v => Number(v).toFixed(2),
};
const CLIPS = {
  obs: "Usa tu OBS escondido. Graba juegos en pantalla completa exclusiva y es compatible con anti-cheat.",
  native: "Lo graba el sapo con FFmpeg. No graba pantalla completa exclusiva.",
  medal: "Manda tu atajo de Medal (F8). Algunos anti-cheat lo pueden ver mal.",
  gamebar: "Manda Win+Alt+G a la Xbox Game Bar. Algunos anti-cheat lo pueden ver mal.",
};
const CLOCK = /^([01]?\d|2[0-3]):[0-5]\d$/;

const svgUrl = svg => "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove("show"), 3200);
}

function saved() {
  const el = $("#saved");
  el.classList.add("on");
  clearTimeout(savedTimer);
  savedTimer = setTimeout(() => el.classList.remove("on"), 1400);
}

async function put(path, value) {
  const [section, key] = path.split(".");
  const r = await pywebview.api.set(section, key, value);
  if (r.ok) {
    S.config[section][key] = r.value;
    saved();
  } else {
    toast("No se guardó: " + r.error);
    render();
  }
  return r.ok;
}

function get(path) {
  const [section, key] = path.split(".");
  return S.config[section][key];
}

function paintRange(input) {
  const p = ((input.value - input.min) / (input.max - input.min)) * 100;
  input.style.setProperty("--p", p + "%");
  const out = input.parentElement.querySelector("output");
  if (out) out.textContent = FMT[input.dataset.fmt](Number(input.value));
}

function fillSelect(sel, items, current) {
  sel.replaceChildren(...items.map(([v, label]) => new Option(label, v)));
  if (!items.some(([v]) => String(v) === String(current))) sel.append(new Option(current + " (no disponible aquí)", current));
  sel.value = String(current);
}

function render() {
  const c = S.config;
  $$(".seg[data-bind]").forEach(seg => {
    const v = String(get(seg.dataset.bind));
    $$("button", seg).forEach(b => b.setAttribute("aria-pressed", b.dataset.v === v));
  });
  $$("input[type=checkbox][data-bind]").forEach(i => (i.checked = !!get(i.dataset.bind)));
  $$("input[type=range][data-bind]").forEach(i => { i.value = get(i.dataset.bind); paintRange(i); });
  $$("input[type=text][data-bind]").forEach(i => { if (document.activeElement !== i) i.value = get(i.dataset.bind); });
  $("#energy-hint").textContent = ENERGY[c.pc.energy];
  $("#notch-hint").textContent = NOTCH[c.pc.notch] || "";
  renderNotch();
  $("#clips-hint").textContent = CLIPS[c.clips.method] || "";

  $$(".skin").forEach(el => el.setAttribute("aria-checked", el.dataset.id === c.pc.skin));
  fillSelect($("#monitor"), [["auto", "Automático"], ...S.monitors.map(m => [m.index, m.label])], c.pc.monitor);
  renderPin(c.pc.pin);
  renderStage();

  const voices = S.voices[c.voice.engine === "local" ? "local" : "gemini"];
  fillSelect($("#voice"), voices.map(v => [v, v]), c.voice.voice);
  fillSelect($("#mic"), [["", "Predeterminado de Windows"], ...S.devices.inputs.map(d => [d, d.trim()])], c.voice.mic);
  fillSelect($("#speaker"), [["", "Predeterminado de Windows"], ...S.devices.outputs.map(d => [d, d.trim()])], c.voice.speaker);

  renderVoiceTest();
  renderListen();
  $("#comment-row").classList.toggle("dim", !c.brain.chatty);
  $("#key-card").classList.toggle("dim", c.brain.provider !== "gemini");
  renderKey();
  renderChips();
  renderStartup();
  renderPhone();
  renderMacros();
  renderApps();
}

let voiceBusy = false;

function renderVoiceTest(message) {
  const local = S.config.voice.engine === "local";
  const noKey = !S.has_key && !S.env_key;
  $("#voice-test").disabled = voiceBusy || local || noKey;
  if (message !== undefined) $("#voice-hint").textContent = message;
  else if (!voiceBusy) $("#voice-hint").textContent = local ? "La voz local no se prueba desde aquí." : noKey ? "Pega tu key en Cerebro para probarla." : "Suena una frase corta con la voz elegida.";
}

async function testVoice() {
  if (voiceBusy) return;
  voiceBusy = true;
  renderVoiceTest("Generando…");
  const r = await pywebview.api.test_voice($("#voice").value);
  if (!r.ok) { voiceBusy = false; renderVoiceTest(r.error); return; }
  let st;
  do {
    await new Promise(res => setTimeout(res, 300));
    st = await pywebview.api.test_voice_state();
    renderVoiceTest(st.message);
  } while (st.state === "busy" || st.state === "playing");
  voiceBusy = false;
  renderVoiceTest(st.state === "done" ? undefined : st.message);
}

const REST = { barra: "Una línea fina; se abre al acercarte.", mini: "Pastilla chica con la hora.", abierto: "Siempre abierto con toda la información." };
const ACCENT = { rojo: "#d71921", blanco: "#ededed", verde: "#3ddc84", azul: "#38a3ff", ambar: "#ffb020", morado: "#a970ff" };

function clockText(d, p) {
  const s = p.notch_segundos ? ":" + String(d.getSeconds()).padStart(2, "0") : "";
  const m = String(d.getMinutes()).padStart(2, "0");
  if (p.notch_reloj === "24") return String(d.getHours()).padStart(2, "0") + ":" + m + s;
  const h = d.getHours() % 12 || 12;
  return String(h).padStart(2, "0") + ":" + m + s + (d.getHours() < 12 ? " a. m." : " p. m.");
}

function renderNotch() {
  const p = S.config.pc, n = $("#npre");
  if (!n) return;
  const d = new Date();
  n.dataset.rest = p.notch_reposo;
  n.classList.toggle("off", p.notch === "apagado");
  n.classList.toggle("nodots", !p.notch_puntos);
  n.classList.toggle("nostats", !p.notch_stats);
  n.classList.toggle("nodate", !p.notch_fecha);
  n.dataset.pos = p.notch_pos || "centro";
  n.dataset.fill = p.notch_fondo || "negro";
  n.dataset.mini = p.notch_mini || "hora";
  n.classList.toggle("notimer", !p.notch_timer);
  n.classList.toggle("nosnd", !p.notch_sonido);
  n.style.setProperty("--acc", ACCENT[p.notch_color] || ACCENT.rojo);
  n.style.setProperty("--spring", p.notch_anim === "suave" ? "cubic-bezier(0.4, 0, 0.2, 1)" : p.notch_anim === "rapida" ? "cubic-bezier(0.2, 1.2, 0.4, 1)" : "cubic-bezier(0.3, 1.5, 0.5, 1)");
  n.style.setProperty("--dur", p.notch_anim === "rapida" ? "0.28s" : p.notch_anim === "suave" ? "0.55s" : "0.45s");
  $("#nclock").textContent = clockText(d, p);
  $("#ndate").textContent = d.toLocaleDateString("es-MX", { weekday: "short", day: "numeric", month: "short" });
  $("#rest-hint").textContent = REST[p.notch_reposo] || "";
  $$("#tab-notch .row").forEach(r => r.classList.toggle("dim", p.notch === "apagado" && !r.querySelector("[data-bind='pc.notch']")));
}

setInterval(() => { if (S.config && !$("#tab-notch").hidden) renderNotch(); }, 1000);

function renderListen() {
  const v = S.config.voice;
  const mode = v.listen;
  $$("#listen button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === mode));
  $("#listen-hint").textContent = LISTEN[mode] || "";
  $("#voice-off").hidden = !(S.voice_off && mode === "siempre");
  $("#ptt-row").hidden = mode !== "ptt";
  $("#engine-hint").textContent = ENGINE[v.wake_engine] || "";
  const off = mode === "apagado";
  $$("#tab-oido .group:first-of-type .row").slice(1).forEach(r => r.classList.toggle("dim", off));
  if (!off) $("#threshold-row").classList.toggle("dim", v.wake_engine !== "oww");
  $$("#tab-oido .group").slice(1).forEach(g => g.classList.toggle("dim", off));
  const [a, b] = (v.quiet_hours || "").split("-");
  const on = !!v.quiet_hours;
  $("#q-on").checked = on;
  if (on) {
    if (document.activeElement !== $("#q-from")) $("#q-from").value = a;
    if (document.activeElement !== $("#q-to")) $("#q-to").value = b;
  }
  if (!$("#q-from").value) $("#q-from").value = "23:00";
  if (!$("#q-to").value) $("#q-to").value = "07:00";
  $("#quiet-hint").textContent = on ? `El micrófono descansa de ${a} a ${b}.` : "Apagado: escucha a cualquier hora.";
}

function renderStage() {
  const c = S.config.pc;
  const skin = S.skins.find(s => s.id === c.skin) || S.skins[0];
  const frog = $("#stage-frog");
  frog.style.setProperty("--s", SCALE[c.size] || SCALE[0]);
  $("#stage-size").textContent = SIZES[c.size] || SIZES[0];
  if (!skin) return;
  $("#stage-name").textContent = skin.name;
  if (frog.dataset.skin !== skin.id) {
    frog.dataset.skin = skin.id;
    if (skin.svg) {
      $("#preview").src = svgUrl(skin.svg);
      const sym = $("#frog");
      sym.setAttribute("viewBox", (skin.svg.match(/viewBox="([^"]+)"/) || [])[1] || "-135 -158 270 262");
      sym.innerHTML = skin.svg.slice(skin.svg.indexOf(">") + 1, skin.svg.lastIndexOf("</svg>")).replace(/id="(\w)"/g, 'id="sk$1"').replace(/url\(#(\w)\)/g, "url(#sk$1)");
    }
    frog.classList.remove("pop");
    void frog.offsetWidth;
    frog.classList.add("pop");
  }
}

let macroEdit = -1;

function macroForm(i) {
  macroEdit = i;
  const m = i >= 0 ? S.config.macros[i] : null;
  $("#macro-phrase").value = m ? m.frase : "";
  $("#macro-steps").value = m ? m.pasos.join("\n") : "";
  $("#macro-cancel").hidden = !m;
  $("#macro-save").textContent = m ? "Guardar cambios" : "Guardar comando";
}

async function putList(name, list) {
  const r = await pywebview.api.set_list(name, list);
  if (r.ok) { S.config[name] = r.value; saved(); } else toast("No se guardó: " + r.error);
  return r.ok;
}

function renderMacros() {
  const list = $("#macros");
  const items = S.config.macros;
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "Todavía no tienes comandos.";
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...items.map((m, i) => {
    const li = document.createElement("li");
    const info = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = m.frase;
    const steps = document.createElement("span");
    steps.className = "steps";
    steps.textContent = m.pasos.join(" → ");
    info.append(name, steps);
    const acts = document.createElement("div");
    acts.className = "acts";
    const edit = document.createElement("button");
    edit.className = "btn";
    edit.textContent = "Editar";
    edit.setAttribute("aria-label", "Editar " + m.frase);
    edit.onclick = () => macroForm(i);
    const del = document.createElement("button");
    del.className = "btn danger";
    del.textContent = "Borrar";
    del.setAttribute("aria-label", "Borrar " + m.frase);
    del.onclick = async () => {
      if (await putList("macros", items.filter((_, j) => j !== i))) { macroForm(-1); renderMacros(); }
    };
    acts.append(edit, del);
    li.append(info, acts);
    return li;
  }));
}

async function saveMacro() {
  const entry = { frase: $("#macro-phrase").value.trim(), pasos: $("#macro-steps").value.split("\n").map(s => s.trim()).filter(Boolean) };
  const next = S.config.macros.slice();
  if (macroEdit >= 0) next[macroEdit] = entry; else next.push(entry);
  if (await putList("macros", next)) { macroForm(-1); renderMacros(); }
}

const APP_LABEL = { callado: "Callado", sin_comentarios: "Sin comentarios", ocultar: "Ocultar" };

function renderApps() {
  const list = $("#apps");
  const items = S.config.apps;
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "Sin reglas por app.";
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...items.map((a, i) => {
    const li = document.createElement("li");
    const info = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = a.proceso;
    const what = document.createElement("span");
    what.className = "steps";
    what.textContent = APP_LABEL[a.accion] || a.accion;
    info.append(name, what);
    const del = document.createElement("button");
    del.className = "btn danger";
    del.textContent = "Quitar";
    del.setAttribute("aria-label", "Quitar " + a.proceso);
    del.onclick = async () => { if (await putList("apps", items.filter((_, j) => j !== i))) renderApps(); };
    li.append(info, del);
    return li;
  }));
}

async function addApp() {
  const proceso = $("#app-proc").value.trim();
  if (!proceso) return;
  const next = S.config.apps.filter(a => a.proceso !== proceso.toLowerCase());
  next.push({ proceso, accion: $("#app-act").value });
  if (await putList("apps", next)) { $("#app-proc").value = ""; renderApps(); }
}

function renderPhone() {
  $("#pair-card").classList.toggle("dim", !S.config.phone.enabled);
  const list = $("#devices");
  if (!S.phone.devices.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "Ningún celular vinculado.";
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...S.phone.devices.map(d => {
    const li = document.createElement("li");
    const info = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = d.device;
    const when = document.createElement("span");
    when.className = "hint";
    when.textContent = d.date ? "Vinculado el " + d.date.replace("T", " ").slice(0, 16) : "Vinculado";
    info.append(name, when);
    const b = document.createElement("button");
    b.className = "btn danger";
    b.textContent = "Revocar";
    b.setAttribute("aria-label", "Revocar " + d.device);
    b.onclick = async () => {
      const r = await pywebview.api.phone_revoke(d.id);
      if (r.phone) S.phone = r.phone;
      if (r.ok) saved(); else toast(r.error);
      renderPhone();
    };
    li.append(info, b);
    return li;
  }));
}

function hideCode(msg, kind) {
  clearInterval(pairTimer);
  $("#pair-box").hidden = true;
  const res = $("#pair-result");
  res.className = "result " + (kind || "");
  res.textContent = msg || "";
}

function showCode(r) {
  const before = S.phone.devices.length;
  let left = r.expires_in;
  let n = 0;
  $("#pair-box").hidden = false;
  $("#pair-code").textContent = r.code.slice(0, 3) + " " + r.code.slice(3);
  $("#pair-ip").textContent = r.ips.length ? r.ips.map(ip => ip + ":" + r.port).join(", ") : "no encontré tu IP local";
  const paint = () => { const s = Math.max(0, left); $("#pair-left").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
  paint();
  clearInterval(pairTimer);
  pairTimer = setInterval(async () => {
    left -= 1;
    paint();
    if (++n % 2 && left > 0) return;
    const st = await pywebview.api.phone_state();
    S.phone = st;
    if (st.devices.length > before && !st.pending) { hideCode("Celular vinculado.", "ok"); renderPhone(); }
    else if (!st.pending) hideCode(left <= 0 ? "El código venció. Genera otro." : "El código ya no sirve. Genera otro.", "bad");
  }, 1000);
}

function renderPin(pin) {
  $("#pin-text").textContent = pin ? `Sentado en su nenúfar (${Math.round(pin.x)}, ${Math.round(pin.y)}).` : "Anda libre por el escritorio.";
  $("#unpin").disabled = !pin;
}

function renderKey() {
  const pill = $("#key-pill");
  pill.classList.toggle("ok", S.has_key || S.env_key);
  $("span", pill).textContent = S.has_key ? "Key guardada" : S.env_key ? "GEMINI_API_KEY" : "Sin key";
  $("#key-del").disabled = !S.has_key;
  $("#key-test").disabled = !S.has_key && !S.env_key;
}

function renderChips() {
  const box = $("#chips");
  box.replaceChildren(...S.config.brain.blacklist.map(w => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.append(w);
    const x = document.createElement("button");
    x.textContent = "×";
    x.title = "Quitar " + w;
    x.setAttribute("aria-label", "Quitar " + w);
    x.onclick = () => put("brain.blacklist", S.config.brain.blacklist.filter(v => v !== w)).then(renderChips);
    chip.append(x);
    return chip;
  }));
}

function renderStartup() {
  const st = S.startup;
  const auto = $("#auto");
  auto.checked = st.enabled;
  auto.disabled = !st.available && !st.enabled;
  if (document.activeElement !== $("#auto-cmd")) $("#auto-cmd").value = st.command;
  $("#auto-hint").textContent = st.available
    ? (st.enabled ? "El sapo arrancará al iniciar sesión." : "Apagado.")
    : (st.found ? "La ruta del comando no existe." : "No encontré Sapo.exe. Escribe el comando abajo para habilitarlo.");
}

let meterTimer = 0;
let meterBusy = false;
let meterLevel = 0;

function paintMeter(v) {
  meterLevel = v;
  const m = $("#meter");
  m.style.setProperty("--p", Math.round(v * 100) + "%");
  m.setAttribute("aria-valuenow", Math.round(v * 100));
}

async function meterTick() {
  if (meterBusy || !meterTimer) return;
  meterBusy = true;
  try {
    const r = await pywebview.api.mic_level(S.config.voice.mic);
    if (!meterTimer) return;
    if (r.ok) {
      paintMeter(Math.max(r.level, meterLevel * 0.82));
      $("#meter-hint").textContent = r.level > 0.02 ? "Te oigo." : "Habla y mira que se mueva.";
    } else {
      paintMeter(0);
      $("#meter-hint").textContent = r.error;
    }
  } finally {
    meterBusy = false;
  }
}

function meterStart() {
  if (!meterTimer) meterTimer = setInterval(meterTick, 66);
}

function meterStop() {
  if (!meterTimer) return;
  clearInterval(meterTimer);
  meterTimer = 0;
  paintMeter(0);
  pywebview.api.mic_stop();
}

function onOido() {
  return $("#tab-oido") && !$("#tab-oido").hidden;
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) meterStop();
  else if (onOido()) meterStart();
});
window.addEventListener("pagehide", meterStop);

function showTab(b) {
  $$("nav button").forEach(x => x.setAttribute("aria-selected", x === b));
  $$(".tab").forEach(t => (t.hidden = t.id !== "tab-" + b.dataset.tab));
  $(".nav-mark").style.setProperty("--y", b.offsetTop + "px");
  $("#bar-tab").textContent = b.lastChild.textContent;
  $("main").scrollTop = 0;
  if (b.dataset.tab === "oido") meterStart(); else meterStop();
}

async function saveQuiet() {
  const a = $("#q-from").value.trim();
  const b = $("#q-to").value.trim();
  if (!$("#q-on").checked) { await put("voice.quiet_hours", ""); renderListen(); return; }
  if (!CLOCK.test(a) || !CLOCK.test(b)) { toast("La hora va como 23:00"); return; }
  await put("voice.quiet_hours", a + "-" + b);
  renderListen();
}

function bindWindow() {
  const bar = $("#bar");
  let down = null;
  bar.addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.target.closest("button")) return;
    down = { x: e.screenX, y: e.screenY };
  });
  bar.addEventListener("pointermove", e => {
    if (!down) return;
    if (Math.abs(e.screenX - down.x) + Math.abs(e.screenY - down.y) < 4) return;
    down = null;
    pywebview.api.win_drag("caption");
  });
  window.addEventListener("pointerup", () => (down = null));
  bar.addEventListener("dblclick", e => { if (!e.target.closest("button")) winAct("max"); });
  $$("[data-win]").forEach(b => (b.onclick = () => winAct(b.dataset.win)));
  $$(".grip").forEach(g => g.addEventListener("pointerdown", e => {
    if (e.button === 0) pywebview.api.win_drag(g.dataset.edge);
  }));
  window.addEventListener("resize", () => {
    clearTimeout(bindWindow._t);
    bindWindow._t = setTimeout(async () => {
      const st = await pywebview.api.win_state();
      document.body.classList.toggle("max", !!st.maximized);
    }, 120);
  });
}

async function winAct(action) {
  const r = await pywebview.api.win(action);
  if (r && r.ok) document.body.classList.toggle("max", !!r.maximized);
}

function bind() {
  $$("nav button").forEach(b => (b.onclick = () => showTab(b)));

  $$(".seg[data-bind]").forEach(seg => $$("button", seg).forEach(b => (b.onclick = async () => {
    const path = seg.dataset.bind;
    const v = seg.dataset.type === "int" ? Number(b.dataset.v) : b.dataset.v;
    if (await put(path, v)) {
      if (path === "voice.engine") {
        const list = S.voices[v === "local" ? "local" : "gemini"];
        if (!list.includes(S.config.voice.voice)) await put("voice.voice", v === "local" ? "ef_dora" : "Zephyr");
      }
      render();
    }
  })));

  $$("#listen button").forEach(b => (b.onclick = async () => {
    const r = await pywebview.api.set_listen(b.dataset.v);
    if (r.ok) { S.config.voice.listen = r.value; S.config.brain.ambient = r.ambient; saved(); }
    else toast("No se guardó: " + r.error);
    renderListen();
  }));

  $$("input[type=checkbox][data-bind]").forEach(i => (i.onchange = async () => { await put(i.dataset.bind, i.checked); render(); }));
  $$("input[type=range][data-bind]").forEach(i => {
    i.oninput = () => paintRange(i);
    i.onchange = () => put(i.dataset.bind, i.dataset.type === "int" ? parseInt(i.value, 10) : Number(i.value));
  });
  $$("input[type=text][data-bind]").forEach(i => (i.onchange = async () => { if (await put(i.dataset.bind, i.value)) i.value = get(i.dataset.bind); }));
  $$("select[data-bind]").forEach(s => (s.onchange = () => {
    const v = s.dataset.type === "monitor" && s.value !== "auto" ? Number(s.value) : s.value;
    put(s.dataset.bind, v);
  }));

  $("#voice-test").onclick = testVoice;
  $("#q-on").onchange = saveQuiet;
  $("#q-from").onchange = saveQuiet;
  $("#q-to").onchange = saveQuiet;

  $("#unpin").onclick = async () => {
    const r = await pywebview.api.unpin();
    if (r.ok) { S.config.pc.pin = null; renderPin(null); saved(); } else toast(r.error);
  };

  $("#key-save").onclick = saveKey;
  $("#key").onkeydown = e => { if (e.key === "Enter") saveKey(); };
  $("#key-test").onclick = async () => {
    const res = $("#key-result");
    res.className = "result";
    res.textContent = "Probando…";
    $("#key-test").disabled = true;
    const r = await pywebview.api.test_key();
    res.className = "result " + (r.ok ? "ok" : "bad");
    res.textContent = r.message;
    renderKey();
  };
  $("#key-del").onclick = async () => {
    const r = await pywebview.api.delete_key();
    if (r.ok) { S.has_key = false; renderKey(); $("#key-result").className = "result"; $("#key-result").textContent = "Key borrada de esta PC."; }
    else toast(r.error);
  };

  const addChip = async () => {
    const inp = $("#chip-in");
    const w = inp.value.trim().toLowerCase();
    if (!w) return;
    if (S.config.brain.blacklist.includes(w)) { inp.value = ""; return; }
    if (await put("brain.blacklist", [...S.config.brain.blacklist, w])) { inp.value = ""; renderChips(); }
  };
  $("#chip-add").onclick = addChip;
  $("#chip-in").onkeydown = e => { if (e.key === "Enter") addChip(); };

  $$("[data-refresh]").forEach(b => (b.onclick = async () => {
    b.classList.remove("spin");
    void b.offsetWidth;
    b.classList.add("spin");
    S.devices = await pywebview.api.devices();
    render();
  }));

  $("#macro-save").onclick = saveMacro;
  $("#macro-cancel").onclick = () => macroForm(-1);
  $("#app-add").onclick = addApp;
  $("#app-proc").onkeydown = e => { if (e.key === "Enter") addApp(); };

  $("#phone-on").onchange = async () => { await put("phone.enabled", $("#phone-on").checked); renderPhone(); };
  $("#pair-new").onclick = async () => {
    const r = await pywebview.api.phone_pair();
    if (!r.ok) { toast(r.error); return; }
    hideCode(S.config.phone.enabled ? "" : "Activa el enlace para que el celular pueda conectarse.");
    showCode(r);
  };
  $("#pair-cancel").onclick = async () => {
    const r = await pywebview.api.phone_cancel();
    if (r.ok) hideCode("Código cancelado."); else toast(r.error);
  };

  $("#auto").onchange = () => applyStartup($("#auto").checked);
  $("#auto-cmd").onchange = () => applyStartup($("#auto").checked);

  $$("[data-url]").forEach(a => (a.onclick = e => { e.preventDefault(); pywebview.api.open_url(a.dataset.url); }));
  $("#open-home").onclick = () => pywebview.api.open_folder();
  bindWindow();
}

async function saveKey() {
  const inp = $("#key");
  const key = inp.value.trim();
  if (!key) return;
  const r = await pywebview.api.save_key(key);
  inp.value = "";
  const res = $("#key-result");
  if (r.ok) {
    S.has_key = true;
    res.className = "result ok";
    res.textContent = "Key guardada y cifrada. Dale a Probar para revisarla.";
    saved();
  } else {
    res.className = "result bad";
    res.textContent = r.error;
  }
  renderKey();
}

async function applyStartup(enabled) {
  const r = await pywebview.api.set_autostart(enabled, $("#auto-cmd").value);
  S.startup = r.startup;
  if (r.ok) saved(); else toast(r.error);
  renderStartup();
}

function drawSkin(cv, s) {
  const g = cv.getContext("2d");
  const w = cv.width, h = cv.height;
  g.clearRect(0, 0, w, h);
  const cx = w / 2, cy = h * 0.58, rx = w * 0.34, ry = h * 0.36;
  g.fillStyle = s.body;
  g.strokeStyle = s.outline || "#15110f";
  g.lineWidth = 3;
  g.beginPath();
  g.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  const eyeY = cy - ry * 0.52, dx = rx * 0.5;
  [-1, 1].forEach(k => {
    const ex = cx + k * dx, ew = rx * 0.19, eh = ry * 0.42;
    g.fillStyle = "#0a0a0a";
    g.beginPath();
    g.roundRect(ex - ew, eyeY - eh, ew * 2, eh * 2, ew);
    g.fill();
    g.fillStyle = "#fff";
    g.beginPath();
    g.arc(ex - ew * 0.25, eyeY - eh * 0.42, ew * 0.38, 0, Math.PI * 2);
    g.fill();
  });
  g.fillStyle = s.accent || "#fff";
  if (s.accessory === "moon") {
    g.beginPath(); g.arc(cx + rx * 0.7, cy - ry * 0.95, 9, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = "destination-out";
    g.beginPath(); g.arc(cx + rx * 0.7 + 5, cy - ry * 0.95 - 3, 8, 0, Math.PI * 2); g.fill();
    g.globalCompositeOperation = "source-over";
  } else if (s.accessory === "sparkle") {
    const x = cx + rx * 0.7, y = cy - ry * 0.95;
    g.beginPath(); g.moveTo(x, y - 10); g.lineTo(x + 3, y - 3); g.lineTo(x + 10, y); g.lineTo(x + 3, y + 3); g.lineTo(x, y + 10); g.lineTo(x - 3, y + 3); g.lineTo(x - 10, y); g.lineTo(x - 3, y - 3); g.closePath(); g.fill();
  } else if (s.accessory === "leaf") {
    g.beginPath(); g.ellipse(cx, cy - ry - 4, 6, 12, Math.PI / 5, 0, Math.PI * 2); g.fill();
  } else if (s.accessory === "drop") {
    const x = cx, y = cy - ry - 8;
    g.beginPath(); g.moveTo(x, y - 12); g.quadraticCurveTo(x + 11, y + 2, x, y + 8); g.quadraticCurveTo(x - 11, y + 2, x, y - 12); g.fill();
  }
}

function gallery() {
  $("#skins").replaceChildren(...S.skins.map(s => {
    const b = document.createElement("button");
    b.className = "skin";
    b.dataset.id = s.id;
    b.setAttribute("role", "radio");
    b.setAttribute("aria-label", s.name);
    const cv = document.createElement("canvas");
    cv.width = 160;
    cv.height = 120;
    cv.setAttribute("aria-hidden", "true");
    drawSkin(cv, s);
    const name = document.createElement("span");
    name.textContent = s.name;
    b.append(cv, name);
    b.onclick = async () => { if (await put("pc.skin", s.id)) render(); };
    return b;
  }));
  const own = S.skins.find(s => s.id === "clasico") || S.skins[0];
  if (own && own.svg) { $("#brand-img").src = svgUrl(own.svg); $("#about-img").src = svgUrl(own.svg); }
}

async function start() {
  S = await pywebview.api.state();
  document.body.classList.toggle("max", !!S.maximized);
  $("#version").textContent = "v" + S.about.version;
  $("#home").textContent = S.about.home;
  gallery();
  bind();
  render();
  const first = (START_TAB && $(`nav button[data-tab="${START_TAB}"]`)) || $("nav button");
  showTab(first);
  setInterval(async () => {
    const pin = await pywebview.api.pin();
    if (JSON.stringify(pin) !== JSON.stringify(S.config.pc.pin)) { S.config.pc.pin = pin; renderPin(pin); }
  }, 2000);
}

if (window.pywebview && window.pywebview.api && window.pywebview.api.state) start();
else window.addEventListener("pywebviewready", start, { once: true });
