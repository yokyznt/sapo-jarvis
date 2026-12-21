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
  $$("select[data-static]").forEach(s => (s.value = String(get(s.dataset.bind))));
  $("#energy-hint").textContent = ENERGY[c.pc.energy];
  $("#notch-hint").textContent = NOTCH[c.pc.notch] || "";
  renderLayout();
  renderNotch();
  renderPos();
  renderIa();
  $("#clips-hint").textContent = CLIPS[c.clips.method] || "";

  $$(".skin").forEach(el => el.setAttribute("aria-checked", el.dataset.id === c.pc.accessory));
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
  $("#black-box").classList.toggle("dim", !c.brain.vision);
  $("#clips-more").classList.toggle("dim", !c.clips.enabled);
  $("#talk-more").classList.toggle("dim", !c.voice.enabled);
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
const FILL = { negro: "#000", vidrio: "rgba(14, 18, 22, 0.72)", sapo: "#163a20" };
const ROUND = { cuadrado: "8px", normal: "20px", redondo: "30px" };

function clockText(d, p) {
  const s = p.notch_segundos ? ":" + String(d.getSeconds()).padStart(2, "0") : "";
  const m = String(d.getMinutes()).padStart(2, "0");
  if (p.notch_reloj === "24") return String(d.getHours()).padStart(2, "0") + ":" + m + s;
  return (d.getHours() % 12 || 12) + ":" + m + s + (d.getHours() < 12 ? " am" : " pm");
}

function tick() {
  const p = S.config.pc, d = new Date();
  const day = d.toLocaleDateString("es-MX", { weekday: "short", day: "numeric", month: "short" }).replace(/[.,]/g, "").replace(" de ", " ");
  $$('#nn [data-id="reloj"] [data-val]').forEach(e => (e.textContent = clockText(d, p)));
  $$('#nn [data-id="fecha"] [data-val]').forEach(e => (e.textContent = day));
}

function renderNotch() {
  const p = S.config.pc, n = $("#nn");
  n.style.setProperty("--acc", ACCENT[p.notch_color] || ACCENT.rojo);
  n.style.setProperty("--on", ["rojo"].includes(p.notch_color) ? "#fff" : "#10160e");
  n.style.background = FILL[p.notch_fondo] || FILL.negro;
  n.style.opacity = p.notch === "apagado" ? 0.25 : p.notch_opacidad;
  const r = ROUND[p.notch_redondez] || ROUND.normal;
  n.style.borderRadius = `0 0 ${r} ${r}`;
  const rest = p.notch_auto_ocultar ? "barra" : p.notch_reposo;
  $$("[data-bind='pc.notch_reposo'] button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === rest));
  $("#rest-hint").textContent = REST[rest] || "";
  $("#mini-row").classList.toggle("dim", rest !== "mini");
  $$("#tab-notch .row").forEach(r => { if (r.id !== "mini-row") r.classList.toggle("dim", p.notch === "apagado" && !r.querySelector("[data-bind='pc.notch']")); });
  tick();
}

setInterval(() => { if (S && !$("#tab-notch").hidden) tick(); }, 1000);

function renderListen() {
  const v = S.config.voice;
  const mode = v.listen;
  $$("#listen button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === mode));
  $("#listen-hint").textContent = LISTEN[mode] || "";
  $("#voice-off").hidden = !(S.voice_off && mode === "siempre");
  $("#ptt-row").hidden = mode !== "ptt";
  $("#engine-hint").textContent = ENGINE[v.wake_engine] || "";
  $("#listen-more").classList.toggle("dim", mode === "apagado");
  $("#threshold-row").classList.toggle("dim", v.wake_engine !== "oww");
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
  const skin = S.accessories.find(s => s.id === c.accessory) || S.accessories[0];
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
  return $("#tab-voz") && !$("#tab-voz").hidden;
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
  if (b.dataset.tab === "voz") meterStart(); else meterStop();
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
    if (path === "pc.notch_reposo" && S.config.pc.notch_auto_ocultar) await put("pc.notch_auto_ocultar", false);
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
  $("#auto-cmd").oninput = () => {
    clearTimeout(applyStartup._t);
    applyStartup._t = setTimeout(async () => {
      const cmd = $("#auto-cmd").value;
      if (await pywebview.api.check_command(cmd)) return applyStartup($("#auto").checked);
      $("#auto-hint").textContent = cmd.trim() ? "La ruta del comando no existe." : "Escribe el comando para arrancar el sapo.";
    }, 700);
  };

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

function gallery() {
  $("#accs").replaceChildren(...S.accessories.map(s => {
    const b = document.createElement("button");
    b.className = "skin";
    b.dataset.id = s.id;
    b.setAttribute("role", "radio");
    b.setAttribute("aria-label", s.name);
    const img = document.createElement("img");
    img.alt = "";
    if (s.svg) img.src = svgUrl(s.svg);
    const name = document.createElement("span");
    name.textContent = s.name;
    b.append(img, name);
    b.onclick = async () => { if (await put("pc.accessory", s.id)) render(); };
    return b;
  }));
  const own = S.accessories.find(s => s.id === "none") || S.accessories[0];
  if (own && own.svg) { $("#brand-img").src = svgUrl(own.svg); $("#about-img").src = svgUrl(own.svg); }
}

const ZONE_NAMES = ["izq", "der", "abajo"];
const WIDGET_MAX = 12;
const DEFAULT_LAYOUT = { izq: ["sapo", "fecha", "reloj"], der: ["ia", "cpu", "gpu", "ram", "bateria"], abajo: ["animo", "energia", "hambre", "temporizador", "sonido"] };
const HOME = { sapo: "izq", fecha: "izq", reloj: "izq", animo: "abajo", energia: "abajo", hambre: "abajo", temporizador: "abajo", sonido: "abajo" };
const level = (id, color, v) => `<defs><linearGradient id="lv-${id}" x1="0" y1="1" x2="0" y2="0"><stop offset="${v}" stop-color="${color}"/><stop offset="${v}" stop-color="${color}" stop-opacity=".28"/></linearGradient></defs>`;
const ICONS = {
  energia: level("energia", "#f2c14e", 0.8) + '<path d="M13.8 2 5.5 13.2h5.2L9.2 22l9.3-12h-5.6z" fill="url(#lv-energia)" stroke="#f2c14e" stroke-width="1" stroke-linejoin="round"/>',
  animo: level("animo", "#ef7d95", 0.7) + '<path d="M12 21C4.500 15.500 2.500 12 2.500 8.600 2.500 5.700 4.700 3.700 7.300 3.700c2 0 3.700 1.100 4.700 2.900 1-1.800 2.700-2.900 4.700-2.900 2.600 0 4.800 2 4.800 4.900 0 3.400-2 6.900-9.500 12.400z" fill="url(#lv-animo)"/>',
  hambre: level("hambre", "#7fd08a", 0.8) + '<path d="M12 7.400C10.600 6 8.700 5.600 7 6.100 4.300 6.900 3 9.500 3.200 12.600 3.500 17 6.300 21.500 9 21.500c1.200 0 1.900-.6 3-.6s1.800.6 3 .6c2.700 0 5.500-4.500 5.800-8.900.2-3.100-1.100-5.700-3.800-6.500-1.700-.5-3.600-.1-5 1.300z" fill="url(#lv-hambre)"/><path d="M12.200 5.600c.2-2.200 1.700-3.700 4-3.900-.1 2.300-1.700 3.800-4 3.900z" fill="#7fd08a"/>',
  ia: '<path d="M12 1.500l3 7.500 7.500 3-7.500 3-3 7.500-3-7.500-7.500-3 7.500-3z" fill="#b9a3f5"/>',
  cpu: '<path d="M8.500 2v20M15.500 2v20M2 8.500h20M2 15.500h20" stroke="#a1a1aa" stroke-width="2" stroke-linecap="round"/><rect x="5" y="5" width="14" height="14" rx="3" fill="#a1a1aa"/><rect x="9" y="9" width="6" height="6" rx="1" fill="#000"/>',
  gpu: '<rect x="2" y="5" width="20" height="14" rx="3.500" fill="#a1a1aa"/><circle cx="12" cy="12" r="4.600" fill="#000"/><circle cx="12" cy="12" r="1.700" fill="#a1a1aa"/>',
  ram: '<path d="M5 14v6M9.700 14v6M14.300 14v6M19 14v6" stroke="#a1a1aa" stroke-width="2"/><rect x="2" y="5" width="20" height="11" rx="2" fill="#a1a1aa"/><path d="M5 8h3v5H5zM10.500 8h3v5h-3zM16 8h3v5h-3z" fill="#000"/>',
  bateria: '<rect x="1.500" y="6" width="18" height="12" rx="3.500" fill="#fff" opacity=".28"/><rect x="1.500" y="6" width="15" height="12" rx="3.500" fill="#fff"/><path d="M22 10v4" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".5"/>',
  disco: '<circle cx="12" cy="12" r="9.500" fill="#a1a1aa"/><circle cx="12" cy="12" r="3" fill="#000"/>',
  fecha: '<rect x="3" y="4" width="18" height="17" rx="4" fill="#a1a1aa"/><path d="M6 10h12v8H6z" fill="#000"/>',
  reloj: '<circle cx="12" cy="12" r="9" fill="none" stroke="#a1a1aa" stroke-width="2.200"/><path d="M12 7v5l3.500 2" fill="none" stroke="#a1a1aa" stroke-width="2.200" stroke-linecap="round"/>',
  temporizador: '<path d="M9.500 2h5M12 2v3" stroke="#a1a1aa" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="13.500" r="8" fill="none" stroke="#a1a1aa" stroke-width="2.200"/><path d="M12 9.500v4h3.500" fill="none" stroke="#a1a1aa" stroke-width="2.200" stroke-linecap="round"/>',
  sonido: '<ellipse cx="8" cy="18" rx="4" ry="3" fill="#a1a1aa"/><path d="M11.500 18V4l6.500 4" fill="none" stroke="#a1a1aa" stroke-width="2.400" stroke-linecap="round" stroke-linejoin="round"/>',
};
const SAMPLE = { ia: "30%", cpu: "12%", gpu: "8%", ram: "46%", bateria: "87%", disco: "63%", animo: "70%", energia: "80%", hambre: "80%", sapo: "Aquí", temporizador: "25:00", sonido: "Sonido" };
let dragId = null;
let dragFrom = null;

function cloneLayout(l) {
  return { izq: [...l.izq], der: [...l.der], abajo: [...l.abajo] };
}

function widgetName(id) {
  const w = (S.notch_widgets || []).find(x => x.id === id);
  return w ? w.name : id;
}

function layoutWith(id, zone, index) {
  const next = cloneLayout(S.config.pc.notch_layout);
  for (const z of ZONE_NAMES) next[z] = next[z].filter(v => v !== id);
  if (zone) {
    if (next[zone].length >= WIDGET_MAX) { toast("Máximo " + WIDGET_MAX + " por zona."); return null; }
    next[zone].splice(Math.max(0, Math.min(index ?? next[zone].length, next[zone].length)), 0, id);
  }
  return next;
}

async function saveLayout(next) {
  if (!next) return;
  const prev = S.config.pc.notch_layout;
  S.config.pc.notch_layout = next;
  renderLayout();
  const ok = await put("pc.notch_layout", next);
  if (!ok) { S.config.pc.notch_layout = prev; renderLayout(); }
}

function icon(id) {
  if (id === "sapo") return '<svg class="wfrog" viewBox="0 0 44 36" aria-hidden="true"><use href="#frog" width="44" height="36"/></svg>';
  return `<svg class="wi" viewBox="0 0 24 24" aria-hidden="true">${ICONS[id] || ICONS.ia}</svg>`;
}

function widget(id, zone) {
  const el = document.createElement("div");
  const name = widgetName(id);
  el.className = "w" + (zone ? "" : " w-add");
  el.dataset.id = id;
  el.setAttribute("role", "listitem");
  el.setAttribute("aria-label", name);
  el.tabIndex = 0;
  el.draggable = true;
  el.title = ((S.notch_widgets || []).find(x => x.id === id) || {}).desc || name;
  const bare = zone && zone !== "abajo" && ["reloj", "fecha", "sapo"].includes(id);
  el.innerHTML = (bare && id !== "sapo" ? "" : icon(id)) + '<span class="wt"><small></small><b data-val></b></span>';
  $("small", el).textContent = name;
  $("b", el).textContent = zone ? SAMPLE[id] || "" : name;
  if (bare && id === "sapo") $(".wt", el).remove();
  if (zone) {
    const x = document.createElement("button");
    x.className = "wx";
    x.tabIndex = -1;
    x.textContent = "×";
    x.setAttribute("aria-label", "Quitar " + name);
    x.onclick = e => { e.stopPropagation(); saveLayout(layoutWith(id, null)); };
    el.append(x);
  } else el.onclick = () => saveLayout(layoutWith(id, HOME[id] || "der"));
  el.ondragstart = e => {
    dragId = id;
    dragFrom = zone || null;
    e.dataTransfer.setData("text/plain", id);
    e.dataTransfer.effectAllowed = "move";
    requestAnimationFrame(() => { el.classList.add("drag"); $("#notch-editor").classList.add("dragging"); });
  };
  el.ondragend = () => { dragId = null; el.classList.remove("drag"); $("#notch-editor").classList.remove("dragging"); clearMarks(); };
  el.onkeydown = e => widgetKey(e, el, id, zone);
  return el;
}

function widgetKey(e, el, id, zone) {
  const go = (z, i) => { e.preventDefault(); saveLayout(layoutWith(id, z, i)); const n = $(`#nn .zone[data-zone="${z}"] .w[data-id="${id}"]`); if (n) n.focus(); };
  if (!zone) { if (e.key === "Enter" || e.key === " ") go(HOME[id] || "der"); return; }
  const list = S.config.pc.notch_layout[zone], idx = list.indexOf(id);
  if (e.key === "ArrowLeft" && idx > 0) go(zone, idx - 1);
  else if (e.key === "ArrowRight" && idx < list.length - 1) go(zone, idx + 1);
  else if (e.key === "ArrowDown" && zone !== "abajo") go("abajo");
  else if (e.key === "ArrowUp" && zone === "abajo") go(HOME[id] === "izq" ? "izq" : "der");
  else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); saveLayout(layoutWith(id, null)); }
}

function clearMarks() {
  $$("#notch-editor .over, #notch-editor .before, #notch-editor .tail-mark").forEach(n => n.classList.remove("over", "before", "tail-mark"));
}

function dropIndex(box, x, y) {
  const kids = $$(".w:not(.drag)", box);
  for (let i = 0; i < kids.length; i++) {
    const r = kids[i].getBoundingClientRect();
    if (y < r.top || y <= r.bottom && x < r.left + r.width / 2) return i;
  }
  return kids.length;
}

function markDrop(box, idx) {
  $$("#notch-editor .before, #notch-editor .tail-mark").forEach(n => n.classList.remove("before", "tail-mark"));
  const kids = $$(".w:not(.drag)", box);
  if (idx < kids.length) kids[idx].classList.add("before");
  else box.classList.add("tail-mark");
}

function renderLayout() {
  const l = S.config.pc.notch_layout;
  const used = new Set(ZONE_NAMES.flatMap(z => l[z]));
  ZONE_NAMES.forEach(z => $(`#nn .zone[data-zone="${z}"] .zitems`).replaceChildren(...l[z].map(id => widget(id, z))));
  const free = (S.notch_widgets || []).map(w => w.id).filter(id => !used.has(id));
  $("#npalette").replaceChildren(...free.map(id => widget(id, null)));
  $("#tray-hint").textContent = free.length ? "Toca o arrastra" : "Ya usas todo. Suelta aquí lo que quieras quitar";
  tick();
}

function initLayout() {
  $$("#nn .zone").forEach(zone => {
    const box = $(".zitems", zone);
    zone.ondragover = e => { if (!dragId) return; e.preventDefault(); e.dataTransfer.dropEffect = "move"; zone.classList.add("over"); markDrop(box, dropIndex(box, e.clientX, e.clientY)); };
    zone.ondragleave = e => { if (!zone.contains(e.relatedTarget)) clearMarks(); };
    zone.ondrop = e => {
      e.preventDefault();
      const idx = dropIndex(box, e.clientX, e.clientY);
      clearMarks();
      if (dragId) saveLayout(layoutWith(dragId, zone.dataset.zone, idx));
    };
  });
  const tray = $(".tray");
  tray.ondragover = e => { if (!dragFrom) return; e.preventDefault(); tray.classList.add("over"); };
  tray.ondragleave = e => { if (!tray.contains(e.relatedTarget)) tray.classList.remove("over"); };
  tray.ondrop = e => { e.preventDefault(); clearMarks(); if (dragId && dragFrom) saveLayout(layoutWith(dragId, null)); };
  $("#nlayout-reset").onclick = () => saveLayout(cloneLayout(DEFAULT_LAYOUT));
  $("#npos-center").onclick = async () => { if (await put("pc.notch_pos", "auto")) renderPos(); };
}

function renderPos() {
  const p = S.config.pc.notch_pos;
  $("#npos-hint").textContent = p === "auto" ? "Centrado arriba. Arrástralo en la pantalla para moverlo." : "Lo moviste tú.";
  $("#npos-center").disabled = p === "auto";
}

const IA_NAMES = { claude: "Claude", codex: "Codex" };

function iaRing(five, seven) {
  const arc = (r, w, v) => `<circle cx="24" cy="24" r="${r}" fill="none" stroke="#fff" stroke-opacity=".1" stroke-width="${w}"/>` + (v == null ? "" : `<circle cx="24" cy="24" r="${r}" fill="none" stroke="${v >= 90 ? "#ff5d5d" : v >= 70 ? "#ffb84d" : "#b9a3f5"}" stroke-width="${w}" stroke-linecap="round" pathLength="100" stroke-dasharray="${Math.max(0, Math.min(100, v))} 100" transform="rotate(-90 24 24)"/>`);
  return `<svg class="ia-ring" viewBox="0 0 48 48" aria-hidden="true">${arc(20, 4.5, five)}${arc(13, 3.6, seven)}<path d="M24 17.500l1.900 4.600 4.600 1.900-4.600 1.900-1.900 4.600-1.900-4.600-4.600-1.900 4.600-1.900z" fill="#b9a3f5"/></svg>`;
}

function resetText(iso) {
  const t = Date.parse(iso || "");
  if (!t) return "";
  const m = Math.max(0, Math.round((t - Date.now()) / 60000));
  return " · vuelve en " + (m >= 1440 ? Math.floor(m / 1440) + " d" : m >= 60 ? Math.floor(m / 60) + " h" : m + " min");
}

function renderIa() {
  const ia = S.ia || { remote: [], usage: [] };
  const rows = [];
  const claimed = new Set();
  ia.usage.forEach(u => {
    const r = ia.remote.find(x => x.name === u.name && x.provider === u.provider);
    if (r) claimed.add(r.id);
    rows.push({ name: u.name, provider: u.provider, usage: u, remote: r });
  });
  ia.remote.filter(r => !claimed.has(r.id)).forEach(r => rows.push({ name: r.name, provider: r.provider, usage: null, remote: r }));
  const items = rows.map(r => {
    const el = document.createElement("div");
    el.className = "ia-item";
    const head = document.createElement("div");
    const h = document.createElement("h3");
    h.textContent = r.name;
    const meta = document.createElement("p");
    meta.className = "hint";
    const pc = v => (v == null ? "--" : Math.round(v) + "%");
    meta.textContent = r.usage ? `${pc(r.usage.five_hour)} · semana ${pc(r.usage.seven_day)}${resetText(r.usage.resets_at)}` : "Sin datos todavía";
    el.innerHTML = iaRing(r.usage && r.usage.five_hour, r.usage && r.usage.seven_day);
    el.title = (IA_NAMES[r.provider] || r.provider) + (r.remote ? ", otra compu" : ", esta PC");
    head.append(h, meta);
    el.append(head);
    if (r.remote) {
      const x = document.createElement("button");
      x.className = "btn danger";
      x.textContent = "Quitar";
      x.onclick = async () => {
        const res = await pywebview.api.ia_remove(r.remote.id);
        if (res.ok) { S.ia = res.ia; renderIa(); } else toast(res.error);
      };
      el.append(x);
    }
    return el;
  });
  $("#ia-list").replaceChildren(...items);
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
  const t = document.createElement("textarea");
  t.value = text;
  t.style.position = "fixed";
  t.style.opacity = "0";
  document.body.append(t);
  t.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) {}
  t.remove();
  return ok;
}

function initIa() {
  ["claude", "codex"].forEach(p => {
    $("#ia-cmd-" + p).onclick = async () => {
      const r = await pywebview.api.ia_command(p);
      if (r.ok && await copyText(r.command)) toast("Comando copiado. Pégalo en PowerShell de la otra compu.");
      else toast(r.ok ? "No pude copiar al portapapeles." : r.error);
    };
  });
  const add = async () => {
    const inp = $("#ia-code");
    const code = inp.value.trim();
    if (!code) return;
    const r = await pywebview.api.ia_add(code);
    inp.value = "";
    const res = $("#ia-result");
    res.className = "result " + (r.ok ? "ok" : "bad");
    res.textContent = r.ok ? "Cuenta agregada." : r.error;
    if (r.ok) { S.ia = r.ia; renderIa(); }
  };
  $("#ia-add").onclick = add;
  $("#ia-code").onkeydown = e => { if (e.key === "Enter") add(); };
  setInterval(async () => {
    if ($("#tab-cerebro").hidden) return;
    const r = await pywebview.api.ia_state();
    if (r.ok) { S.ia = r.ia; renderIa(); }
  }, 30000);
}

async function start() {
  S = await pywebview.api.state();
  document.body.classList.toggle("max", !!S.maximized);
  $("#version").textContent = "v" + S.about.version;
  $("#home").textContent = S.about.home;
  gallery();
  bind();
  initLayout();
  initIa();
  render();
  const old = { oido: "voz", inicio: "general", acerca: "general" };
  const want = old[START_TAB] || START_TAB;
  const first = (want && $(`nav button[data-tab="${want}"]`)) || $("nav button");
  showTab(first);
  setInterval(async () => {
    const pin = await pywebview.api.pin();
    if (JSON.stringify(pin) !== JSON.stringify(S.config.pc.pin)) { S.config.pc.pin = pin; renderPin(pin); }
  }, 2000);
}

if (window.pywebview && window.pywebview.api && window.pywebview.api.state) start();
else window.addEventListener("pywebviewready", start, { once: true });
