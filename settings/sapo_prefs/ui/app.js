const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
let S = null;
let savedTimer = 0;
let pairTimer = 0;

const ENERGY = { Zen: "Casi no se mueve. Ideal para concentrarte.", Normal: "Brinca y curiosea de vez en cuando.", Travieso: "Más inquieto y juguetón." };
const FOOD = { apagada: "Solo come lo que tú le des.", poca: "Aparece cada 5 horas, más o menos.", normal: "Aparece cada 2 o 3 horas.", mucha: "Aparece cada media hora, más o menos." };
const LISTEN = {
  siempre: "Oye todo y decide cuándo meterse a la plática.",
  palabra: "Solo despierta cuando dices la palabra clave.",
  apagado: "No usa el micrófono para nada.",
  ptt: "Solo te oye cuando usas la tecla; lo que digas es una orden.",
};
const ENGINE = { texto: "Busca la frase en lo que transcribe. No necesita modelo.", oww: "Modelo de palabra clave. Más rápido y ligero." };
const SIZES = ["Chico", "Mediano", "Grande"];
const SCALE = [0.62, 0.8, 1];
const FMT = {
  pct: v => Math.round(v * 100) + "%",
  min: v => v + "m",
  x: v => Number(v).toFixed(2) + "×",
  s: v => v + "s",
  shift: v => (v > 0 ? "+" : "") + Number(v).toFixed(1) + " s",
  por: v => v + "%",
  sense: v => (v < 25 ? "Baja" : v < 50 ? "Media" : v < 75 ? "Alta" : v < 95 ? "Muy alta" : "Máxima"),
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
  $("#v-speed").dataset.bind = c.voice.engine === "local" ? "voice.speed" : "voice.gemini_speed";
  $$("input[type=range][data-bind]").forEach(i => { i.value = get(i.dataset.bind); paintRange(i); });
  $$("input[type=text][data-bind]").forEach(i => { if (document.activeElement !== i) i.value = get(i.dataset.bind); });
  $$("select[data-static]").forEach(s => (s.value = String(get(s.dataset.bind))));
  $("#energy-hint").textContent = ENERGY[c.pc.energy];
  renderLayout();
  renderNotch();
  $("#food-hint").textContent = FOOD[c.pc.food] || "";
  $("#food-row").classList.toggle("dim", c.pc.food === "apagada");
  renderFoodMons();
  renderIa();
  $("#clips-hint").textContent = CLIPS[c.clips.method] || "";
  renderClipFolder();

  $$(".skin").forEach(el => el.setAttribute("aria-checked", el.dataset.id === c.pc.accessory));
  fillSelect($("#monitor"), [["auto", "Automático"], ...S.monitors.map(m => [m.index, m.label])], c.pc.monitor);
  renderStage();

  fillSelect($("#mic"), [["", "Predeterminado de Windows"], ...S.devices.inputs.map(d => [d, d.trim()])], c.voice.mic);

  renderVoices();
  renderListen();
  $("#comment-row").classList.toggle("dim", !c.brain.chatty);
  $("#black-box").classList.toggle("dim", !c.brain.vision);
  $("#clips-more").classList.toggle("dim", !c.clips.enabled);
  $("#talk-more").classList.toggle("dim", !c.voice.enabled);
  $("#key-card").classList.toggle("dim", c.brain.provider !== "gemini");
  renderKey();
  renderChips();
  renderNotices();
  renderStartup();
  renderPhone();
  renderWa();
  renderMacros();
  renderApps();
}

const CLIP_APPS = { medal: "Medal", gamebar: "Game Bar" };

function renderClipFolder() {
  const { method, folder } = S.config.clips;
  const app = CLIP_APPS[method];
  const own = S.clip_folders[method];
  const [first, second] = $$("#clips-folder button");
  first.textContent = app ? "La de " + app : "Predefinida";
  first.setAttribute("aria-pressed", !folder);
  second.textContent = folder ? "Cambiar carpeta" : "Elegir carpeta";
  second.setAttribute("aria-pressed", !!folder);
  $("#clips-path").textContent = folder || own || "No encontré la carpeta de " + app + ".";
  $("#clips-copy").textContent = !folder || !app ? "" : own ? app + " guarda el suyo como siempre y aquí queda otro igual." : "No encontré la carpeta de " + app + ", así que no puedo traer sus clips.";
  $("#clips-open").disabled = !folder && !own;
}

const VOICES = {
  Zephyr: ["Aguda y brillante"], Leda: ["Aguda y juvenil"], Iapetus: ["Grave y clara"], Achird: ["Grave y amistosa"],
  ef_dora: ["Aguda", "Dora"], em_alex: ["Grave", "Alex"], em_santa: ["Ronca", "Santa"],
};
let voiceRun = 0;
let voicePlaying = false;

function voiceBlock() {
  const v = S.config.voice;
  if (!v.enabled) return "Está callado: contesta solo con globos.";
  if (v.engine !== "local" && !S.has_key && !S.env_key) return "Pega tu llave en Cerebro para oírlo.";
  return "";
}

function renderVoiceTest(message) {
  const block = voiceBlock();
  $("#voice-test").disabled = !!block;
  $("#voice-test").textContent = voicePlaying ? "Parar" : "Probar";
  $("#voice-hint").textContent = block || message || "Lo que cambies suena al momento.";
  $$("#voices button").forEach(b => b.classList.toggle("play", voicePlaying && b.dataset.v === S.config.voice.voice));
}

function renderVoices() {
  const v = S.config.voice;
  const local = v.engine === "local";
  const all = S.voices[local ? "local" : "gemini"];
  const list = all.includes(v.voice) ? all : [...all, v.voice];
  const info = n => VOICES[n] || ["La que ya tenías"];
  $("#voices").replaceChildren(...list.map(n => {
    const b = document.createElement("button");
    b.dataset.v = n;
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", n === v.voice);
    b.tabIndex = n === v.voice ? 0 : -1;
    const name = document.createElement("strong");
    name.textContent = info(n)[1] || n;
    const kind = document.createElement("span");
    kind.textContent = info(n)[0];
    const bars = document.createElement("i");
    bars.setAttribute("aria-hidden", "true");
    b.append(name, kind, bars);
    b.onclick = () => pickVoice(n);
    return b;
  }));
  $("#accent-row").classList.toggle("dim", local);
  $("#motor-hint").textContent = local ? "Voz robótica, sin internet y sin risas." : "Voz humana, con risas. Necesita internet.";
  renderVoiceTest();
}

async function pickVoice(name) {
  if (name !== S.config.voice.voice && !(await put("voice.voice", name))) return;
  const inside = $("#voices").contains(document.activeElement);
  renderVoices();
  if (inside) $(`#voices button[data-v="${name}"]`)?.focus();
  tryVoice();
}

async function stopVoice() {
  voiceRun++;
  await pywebview.api.test_voice_stop();
  voicePlaying = false;
  renderVoiceTest();
}

async function tryVoice() {
  if (voiceBlock()) return;
  const run = ++voiceRun;
  const pause = () => new Promise(res => setTimeout(res, 150));
  voicePlaying = true;
  renderVoiceTest("Preparando…");
  const busy = s => s.state === "busy" || s.state === "playing";
  let st = await pywebview.api.test_voice_state();
  if (busy(st)) await pywebview.api.test_voice_stop();
  while (busy(st) && run === voiceRun) { await pause(); st = await pywebview.api.test_voice_state(); }
  if (run !== voiceRun) return;
  const r = await pywebview.api.test_voice();
  if (!r.ok) { voicePlaying = false; renderVoiceTest(r.error); return; }
  do {
    await pause();
    if (run !== voiceRun) return;
    st = await pywebview.api.test_voice_state();
    renderVoiceTest(st.message);
  } while (busy(st) && run === voiceRun);
  if (run !== voiceRun) return;
  voicePlaying = false;
  renderVoiceTest(st.state === "error" ? st.message : undefined);
}

function bindVoices() {
  $("#voice-test").onclick = () => (voicePlaying ? stopVoice() : tryVoice());
  $("#voices").onkeydown = e => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const all = $$("#voices button");
    all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus();
  };
}

const REST = { barra: "Una línea fina que casi no se nota.", mini: "Pastilla chica con la hora.", abierto: "Siempre abierto con toda la información." };
const ACCENT = { rojo: "#d71921", blanco: "#ededed", verde: "#3ddc84", azul: "#38a3ff", ambar: "#ffb020", morado: "#a970ff" };
const FILL = { negro: "#000", vidrio: "rgba(14, 18, 22, 0.72)", sapo: "#163a20" };
const ROUND = { cuadrado: 6, normal: 17, redondo: 29 };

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
  $$("#nn [data-now]").forEach(e => (e.textContent = clockText(d, p)));
  $$("#nn [data-day]").forEach(e => (e.textContent = day));
}

function renderNotch() {
  const p = S.config.pc, n = $("#nn");
  n.style.setProperty("--acc", ACCENT[p.notch_color] || ACCENT.rojo);
  n.style.setProperty("--on", ["rojo"].includes(p.notch_color) ? "#fff" : "#10160e");
  n.style.background = FILL[p.notch_fondo] || FILL.negro;
  n.style.opacity = p.notch === "apagado" ? 0.25 : p.notch_opacidad;
  const at = posOf(p.notch_pos), up = pillUp(at.y);
  n.style.borderRadius = corners(ROUND[p.notch_redondez] || ROUND.normal, at.x, at.y <= 0.001 && !up, at.y >= 0.999 && up);
  $("#notch-editor").dataset.at = at.x <= 0.02 ? "l" : at.x >= 0.98 ? "r" : "c";
  const rest = p.notch_auto_ocultar ? "barra" : p.notch_reposo;
  $$("[data-bind='pc.notch_reposo'] button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === rest));
  $("#rest-hint").textContent = REST[rest] || "";
  $("#mini-row").classList.toggle("dim", rest !== "mini");
  $("#notch-on").checked = p.notch !== "apagado";
  $$("#tab-notch .row").forEach(r => { if (r.id !== "mini-row" && r.id !== "notch-row") r.classList.toggle("dim", p.notch === "apagado"); });
  tick();
}

setInterval(async () => {
  if (!S || $("#tab-notch").hidden) return;
  tick();
  const at = await pywebview.api.notch_place(), p = S.config.pc;
  if (JSON.stringify([at.notch, at.notch_pos]) === JSON.stringify([p.notch, p.notch_pos])) return;
  Object.assign(p, at);
  renderNotch();
}, 1000);

function senseHint(v) {
  if (v < 25) return "Solo despierta si le hablas claro y de cerca.";
  if (v < 50) return "Pocas falsas alarmas; háblale normal.";
  if (v < 75) return "Te oye aunque hables bajito o no se entienda del todo.";
  return "Despierta casi con cualquier parecido. A veces va a brincar solo.";
}

const MODKEYS = [["ctrlKey", "Ctrl"], ["altKey", "Alt"], ["shiftKey", "Shift"], ["metaKey", "Win"]];
const KEYNAMES = { Space: "Espacio", Pause: "Pausa", ScrollLock: "Bloq despl", Insert: "Insert", Home: "Inicio", End: "Fin" };
let stopKeys = null;

function renderPtt(parts) {
  const b = $("#ptt-key");
  const wait = !!stopKeys;
  b.classList.toggle("on", wait);
  if (wait && !(parts && parts.length)) b.textContent = "Presiona la tecla…";
  else b.replaceChildren(...(parts || S.config.voice.ptt_key.split("+")).map(t => Object.assign(document.createElement("kbd"), { textContent: t })));
  $("#ptt-hint").textContent = wait ? "Una tecla, un botón lateral del mouse o una combinación. Esc cancela." : S.config.voice.listen === "ptt" ? "Mantenla mientras hablas, o tócala y habla." : "Tócala y habla, sin decir su nombre. También puedes mantenerla.";
}

function keyName(e) {
  if (/^Key[A-Z]$/.test(e.code)) return e.code.slice(3);
  if (/^Digit\d$/.test(e.code)) return e.code.slice(5);
  if (/^F\d{1,2}$/.test(e.code)) return e.code;
  return KEYNAMES[e.code] || "";
}

function captureKey() {
  if (stopKeys) return stopKeys();
  const mods = e => MODKEYS.filter(([k]) => e[k]).map(([, n]) => n);
  const save = async name => {
    stopKeys();
    await put("voice.ptt_key", name);
    renderPtt();
  };
  let right = false;
  const down = e => {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (e.code === "Escape") return stopKeys();
    if (e.code === "AltRight") { right = true; return renderPtt(["Alt derecho"]); }
    if (/^(Control|Alt|Shift|Meta)/.test(e.code)) return renderPtt(mods(e));
    const key = keyName(e);
    if (!key) return toast("Esa tecla no se puede usar; prueba otra.");
    right = false;
    save([...mods(e), key].join("+"));
  };
  const up = e => {
    e.preventDefault();
    e.stopImmediatePropagation();
    if (right && e.code === "AltRight") return save("Alt derecho");
    renderPtt(mods(e));
  };
  const mouse = e => {
    if (e.button === 3 || e.button === 4) {
      e.preventDefault();
      e.stopImmediatePropagation();
      save([...mods(e), `Botón lateral ${e.button - 2}`].join("+"));
    } else if (!e.target.closest("#ptt-key")) stopKeys();
  };
  const back = e => { if (e.button > 2) e.preventDefault(); };
  const blur = () => stopKeys();
  stopKeys = () => {
    window.removeEventListener("keydown", down, true);
    window.removeEventListener("keyup", up, true);
    window.removeEventListener("mousedown", mouse, true);
    window.removeEventListener("blur", blur);
    setTimeout(() => window.removeEventListener("mouseup", back, true), 400);
    stopKeys = null;
    renderPtt();
  };
  window.addEventListener("keydown", down, true);
  window.addEventListener("keyup", up, true);
  window.addEventListener("mousedown", mouse, true);
  window.addEventListener("mouseup", back, true);
  window.addEventListener("blur", blur);
  renderPtt();
}

function renderListen() {
  const v = S.config.voice;
  const mode = v.listen;
  $$("#listen button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === mode));
  $("#listen-hint").textContent = LISTEN[mode] || "";
  $("#voice-off").hidden = !(S.voice_off && mode === "siempre");
  $("#sense-row").classList.toggle("dim", mode === "ptt" || mode === "apagado");
  $("#sense-hint").textContent = senseHint(v.wake_sense);
  $("#ptt-row").classList.toggle("dim", mode === "apagado");
  renderPtt();
  $("#engine-hint").textContent = ENGINE[v.wake_engine] || "";
  $("#listen-more").classList.toggle("dim", mode === "apagado");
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

const WA = {
  off: ["Sin conectar", "Escanea un código con tu celular para empezar."],
  starting: ["Conectando", "Preparando el código."],
  qr: ["Escanea el código", "Cambia solo cada pocos segundos."],
  on: ["Conectado", "Ya puedes pedirle que lea o mande mensajes."],
  reconnecting: ["Reconectando", "Vuelve solo en cuanto haya conexión."],
  error: ["No se pudo conectar", ""],
};
let waTimer = 0;
let waAsked = 0;

function renderWa() {
  const w = S.whatsapp;
  const waiting = waAsked && Date.now() - waAsked < 15000 && w.status === "off" && !w.linked;
  const status = waiting ? "starting" : w.status;
  const [title, hint] = WA[status] || WA.off;
  const busy = status === "starting" || status === "qr";
  $("#wa-title").textContent = title;
  $("#wa-hint").textContent = w.error || hint;
  $("#wa-box").hidden = status !== "qr" || !w.qr;
  if (w.qr) $("#wa-qr").src = w.qr; else $("#wa-qr").removeAttribute("src");
  const b = $("#wa-act");
  const op = w.linked ? "unlink" : busy ? "cancel" : "link";
  b.dataset.op = op;
  b.textContent = { unlink: "Desvincular", cancel: "Cancelar", link: "Conectar" }[op];
  b.className = "btn " + { unlink: "danger", cancel: "", link: "primary" }[op];
}

const ANS = {
  apagado: "No contesto ni sugiero nada.",
  sugerir: "Te enseño una respuesta con tu forma de escribir y tú decides.",
  solo: "Mando la respuesta sin preguntar. Dinero, citas, urgencias y temas delicados te los dejo a ti.",
};
let ansAsk = false;

async function setAnswers(key, value) {
  const r = await pywebview.api.answers_set(key, value);
  S.answers = r.answers;
  renderAnswers();
  if (!r.ok) toast(r.error);
  return r.ok;
}

function renderAnswers() {
  const a = S.answers;
  const shown = ansAsk ? "solo" : a.modo;
  $("#ans-hint").textContent = ANS[shown];
  $("#ans-sure").hidden = !ansAsk;
  $("#ans-box").hidden = a.modo === "apagado" || ansAsk;
  $("#ans-when").hidden = a.modo !== "solo";
  $$("#ans-modo button").forEach(b => {
    b.setAttribute("aria-pressed", b.dataset.v === shown);
    b.onclick = () => {
      ansAsk = b.dataset.v === "solo" && !a.avisado;
      if (ansAsk) renderAnswers(); else setAnswers("modo", b.dataset.v);
    };
  });
  $("#ans-yes").onclick = () => { ansAsk = false; setAnswers("modo", "solo"); };
  $$("#ans-cuando button").forEach(b => {
    b.setAttribute("aria-pressed", b.dataset.v === a.cuando);
    b.onclick = () => setAnswers("cuando", b.dataset.v);
  });
  $("#ans-chats").replaceChildren(...a.chats.map(name => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.append(name);
    const x = document.createElement("button");
    x.textContent = "×";
    x.title = "Quitar " + name;
    x.setAttribute("aria-label", "Quitar " + name);
    x.onclick = () => setAnswers("chats", S.answers.chats.filter(n => n !== name));
    chip.append(x);
    return chip;
  }));
  const inp = $("#ans-in");
  const add = async () => {
    const name = inp.value.trim();
    if (name && await setAnswers("chats", [...S.answers.chats, name])) inp.value = "";
  };
  $("#ans-add").onclick = add;
  inp.onkeydown = e => { if (e.key === "Enter") add(); };
  $("#sty-on").checked = a.aprender;
  $("#sty-on").onchange = () => setAnswers("aprender", $("#sty-on").checked);
  $("#sty-hint").textContent = "Se guarda cómo escribes, nunca tus mensajes.";
  $("#sty-row").hidden = !a.n;
  $("#sty-text").textContent = a.estilo;
  $("#sty-del").onclick = () => setAnswers("olvidar", true);
}

async function pollWa() {
  if ($("#tab-whatsapp").hidden) return;
  S.whatsapp = await pywebview.api.whatsapp_state();
  if (S.whatsapp.status !== "off") waAsked = 0;
  renderWa();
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

function renderKey() {
  const pill = $("#key-pill");
  pill.classList.toggle("ok", S.has_key || S.env_key);
  $("span", pill).textContent = S.has_key ? "Llave guardada" : S.env_key ? "GEMINI_API_KEY" : "Sin llave";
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

const READ_FROM = { personas: "Lee a cada persona. Los grupos no, salvo los que agregues abajo.", todos: "Lee todo, también los grupos.", elegidos: "Solo lee lo que agregues en «Siempre leer»." };

async function setReading(key, value) {
  const r = await pywebview.api.reading_set(key, value);
  S.reading = r.reading;
  renderReading();
  if (!r.ok) toast(r.error);
  return r.ok;
}

function renderReading() {
  const r = S.reading;
  $("#read-box").hidden = !["leer", "quien"].includes(S.config.avisos.mensajes);
  $("#read-from").textContent = READ_FROM[r.de];
  $$("#read-de button").forEach(b => {
    b.setAttribute("aria-pressed", b.dataset.v === r.de);
    b.onclick = () => setReading("de", b.dataset.v);
  });
  for (const key of ["si", "no"]) {
    $("#read-" + key).replaceChildren(...r[key].map(name => {
      const chip = document.createElement("span");
      chip.className = "chip";
      chip.append(name);
      const x = document.createElement("button");
      x.textContent = "×";
      x.title = "Quitar " + name;
      x.setAttribute("aria-label", "Quitar " + name);
      x.onclick = () => setReading(key, S.reading[key].filter(n => n !== name));
      chip.append(x);
      return chip;
    }));
    const inp = $(`#read-${key}-in`);
    const add = async () => {
      const name = inp.value.trim();
      if (name && await setReading(key, [...S.reading[key], name])) inp.value = "";
    };
    $(`#read-${key}-add`).onclick = add;
    inp.onkeydown = e => { if (e.key === "Enter") add(); };
  }
}

function renderNotices() {
  const a = S.config.avisos;
  renderReading();
  const cloud = S.config.voice.engine !== "local";
  const hint = $("#read-hint");
  hint.hidden = !["leer", "quien"].includes(a.mensajes);
  hint.textContent = !S.config.voice.enabled ? "La voz está apagada: enciéndela en Voz y oído." : (cloud ? "Usas la voz de Gemini: lo que diga en voz alta pasa por Google. Con la voz local no sale de tu PC. " : "") + "Los códigos y contraseñas nunca se leen.";
  const apps = [...new Set([...S.notice_apps, ...a.silencio.filter(s => !S.notice_apps.some(n => n.toLowerCase() === s))])];
  $("#notice-apps").replaceChildren(...apps.map(name => {
    const row = document.createElement("div");
    row.className = "row";
    const lbl = document.createElement("div");
    lbl.className = "lbl";
    const h = document.createElement("h3");
    h.textContent = name;
    lbl.append(h);
    const sw = document.createElement("label");
    sw.className = "switch";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !a.silencio.includes(name.toLowerCase());
    box.setAttribute("aria-label", "Avisos de " + name);
    box.onchange = async () => {
      const rest = S.config.avisos.silencio.filter(s => s !== name.toLowerCase());
      await put("avisos.silencio", box.checked ? rest : [...rest, name.toLowerCase()]);
      renderNotices();
    };
    sw.append(box, document.createElement("span"));
    row.append(lbl, sw);
    return row;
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
  $("#go-wa").onclick = () => showTab($('nav button[data-tab="whatsapp"]'));
  $$("[data-net]").forEach(b => (b.onclick = async () => {
    const r = await pywebview.api.network_open(b.dataset.net);
    if (!r.ok) toast(r.error);
  }));

  $$(".seg[data-bind]").forEach(seg => $$("button", seg).forEach(b => (b.onclick = async () => {
    const path = seg.dataset.bind;
    const v = seg.dataset.type === "int" ? Number(b.dataset.v) : seg.dataset.type === "bool" ? b.dataset.v === "true" : b.dataset.v;
    if (path === "pc.notch_reposo" && S.config.pc.notch_auto_ocultar) await put("pc.notch_auto_ocultar", false);
    if (await put(path, v)) {
      if (path === "voice.engine") {
        const list = S.voices[v === "local" ? "local" : "gemini"];
        if (!list.includes(S.config.voice.voice)) await put("voice.voice", v === "local" ? "ef_dora" : "Zephyr");
        setTimeout(tryVoice);
      }
      render();
    }
  })));

  $("#ptt-key").onclick = captureKey;
  $$("#listen button").forEach(b => (b.onclick = async () => {
    const r = await pywebview.api.set_listen(b.dataset.v);
    if (r.ok) { S.config.voice.listen = r.value; S.config.brain.ambient = r.ambient; saved(); }
    else toast("No se guardó: " + r.error);
    renderListen();
  }));

  $$("input[type=checkbox][data-bind]").forEach(i => (i.onchange = async () => { await put(i.dataset.bind, i.checked); render(); }));
  $$("input[type=range][data-bind]").forEach(i => {
    i.oninput = () => { paintRange(i); if (i.dataset.fmt === "sense") $("#sense-hint").textContent = senseHint(Number(i.value)); };
    i.onchange = async () => {
      const ok = await put(i.dataset.bind, i.dataset.type === "int" ? parseInt(i.value, 10) : Number(i.value));
      if (ok && i.id === "v-speed") tryVoice();
    };
  });
  $$("input[type=text][data-bind]").forEach(i => (i.onchange = async () => { if (await put(i.dataset.bind, i.value)) i.value = get(i.dataset.bind); }));
  $$("select[data-bind]").forEach(s => (s.onchange = () => {
    const v = s.dataset.type === "monitor" && s.value !== "auto" ? Number(s.value) : s.value;
    put(s.dataset.bind, v);
  }));

  $("#clips-folder [data-v=app]").onclick = async () => { if (await put("clips.folder", "")) renderClipFolder(); };
  $("#clips-folder [data-v=own]").onclick = async e => {
    const b = e.currentTarget;
    b.disabled = true;
    try {
      const r = await pywebview.api.pick_clip_folder();
      if (!r.ok) toast(r.error);
      else if (r.value) { S.config.clips.folder = r.value; saved(); renderClipFolder(); }
    } finally {
      b.disabled = false;
    }
  };
  $("#clips-open").onclick = async () => {
    const r = await pywebview.api.open_clip_folder();
    if (!r.ok) toast(r.error);
  };
  $$("[data-try]").forEach(b => (b.onclick = async () => {
    b.disabled = true;
    try {
      const kind = b.dataset.try;
      if (S.config.avisos[kind] === "no") { toast("Ese aviso está en Nada."); return; }
      await new Promise(done => setTimeout(done, 1100));
      const r = await pywebview.api.try_notice(kind);
      if (!r.ok) toast(r.error);
    } finally {
      b.disabled = false;
    }
  }));
  bindVoices();
  $("#q-on").onchange = saveQuiet;
  $("#q-from").onchange = saveQuiet;
  $("#q-to").onchange = saveQuiet;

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
    if (r.ok) { S.has_key = false; renderKey(); $("#key-result").className = "result"; $("#key-result").textContent = "Llave borrada de esta PC."; }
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

  renderAnswers();
  $("#phone-on").onchange = async () => { await put("phone.enabled", $("#phone-on").checked); renderPhone(); };
  $("#wa-act").onclick = async () => {
    const op = $("#wa-act").dataset.op;
    const r = await pywebview.api.whatsapp_order(op);
    if (!r.ok) { toast(r.error); return; }
    waAsked = op === "link" ? Date.now() : 0;
    renderWa();
  };
  clearInterval(waTimer);
  waTimer = setInterval(pollWa, 1000);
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
    res.textContent = "Llave guardada y cifrada. Dale a Probar para revisarla.";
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

const ROOM = { izq: 14, der: 14, pag: 20 };
const DEFAULT_LAYOUT = { izq: ["sapo", "fecha", "reloj"], der: ["cpu", "ram", "musica", "boton_letra", "clima", "avisos", "ia", "ajustes", "flecha"], abajo: ["titulo", "reloj", "clima", "recordatorio", "musica", "gpu", "red", "disco", "bateria", "temporizador"] };
const WIDGET_GLYPH = { cpu: "cpu", gpu: "gpu", ram: "memory-stick", disco: "hard-drive", bateria: "battery", red: "wifi", fecha: "calendar", reloj: "clock", temporizador: "hourglass", cronometro: "timer", sonido: "volume-2", boton_letra: "mic-vocal", musica: "music", clima: "cloud-sun", avisos: "bell", recordatorio: "alarm-clock", ajustes: "settings", flecha: "chevron-up", titulo: "layout-grid" };
const BRAND_COLOR = { claude: "#d97757", codex: "#ededef" };
const PAGES = { inicio: ["layout-grid", "Inicio"], musica: ["music", "Música"], avisos: ["bell", "Avisos"], agenda: ["calendar-days", "Agenda"], tiempo: ["timer", "Tiempo"], sistema: ["activity", "Sistema"], herramientas: ["sparkles", "Herramientas"], portapapeles: ["clipboard", "Portapapeles"], notas: ["sticky-note", "Notas"], volumen: ["volume-2", "Volumen"], juego: ["bug", "Moscas"], ia: ["gauge", "Uso de IA"] };
const SAMPLE = { ia: "30%", claude: "30%", codex: "12%", cpu: "12%", gpu: "8%", ram: "46%", bateria: "87%", disco: "63%", red: "2.4 MB/s", musica: "Pausa", clima: "21°", avisos: "3", recordatorio: "18:00", cronometro: "00:00", sapo: "Aquí", temporizador: "25:00", sonido: "Sonido" };

const itemOf = id => (S.notch_widgets || []).find(w => w.id === id) || {};
const blocksOf = page => (S.notch_widgets || []).filter(w => w.page === page).map(w => w.id);
const INNER = Object.keys(PAGES).filter(p => p !== "inicio");
const SMALL = { musica: ["musica", "boton_letra"], avisos: ["avisos"], agenda: ["fecha", "reloj", "clima", "recordatorio"], tiempo: ["temporizador", "cronometro"], sistema: ["cpu", "gpu", "ram", "disco", "bateria", "red"], volumen: ["sonido"], ia: ["ia", "claude", "codex"] };
let view = "inicio", adding = null;
const lowZone = () => view === "inicio" ? "abajo" : view;

function draft() {
  const p = S.config.pc, l = p.notch_layout, inside = p.notch_contenido || {}, out = { izq: [...l.izq], der: [...l.der], abajo: [...l.abajo], pag: [...p.notch_paginas] };
  INNER.forEach(k => (out[k] = [...(inside[k] || blocksOf(k))]));
  return out;
}

function widgetName(id) {
  const w = (S.notch_widgets || []).find(x => x.id === id);
  return w ? w.name : id;
}

const BAR_ONLY = ["sapo", "ajustes", "flecha"], LOW_ONLY = ["titulo"], TAB_ONLY = LOW_ONLY;
const KINDS = {
  reloj: "card", clima: "card", recordatorio: "card", musica: "song", ia: "ia", temporizador: "chip", cronometro: "chip", sonido: "chip", boton_letra: "chip",
  reproductor: "player", letra: "lyrics", lista_avisos: "notices", calendario: "calendar", clima_horas: "hours", lista_recordatorios: "pending", panel_temporizador: "panel", panel_cronometro: "panel", panel_foco: "panel", dia: "day",
  g_cpu: "graph", g_gpu: "graph", g_ram: "graph", g_red: "graph", b_disco: "bar", b_bateria: "bar", b_brillo: "bar", baterias: "batteries", lista_copiados: "clips", lista_notas: "notes", apps_audio: "apps", moscas: "game", cuentas_ia: "accounts",
};
const KIND_MAX = { card: 3, panel: 3, chip: 3, tile: 4, graph: 2, bar: 2, tool: 6 }, SIDE_MAX = { card: 2, panel: 2, tile: 2, tool: 4 };
const KIND_H = { card: 58, song: 52, ia: 42, chip: 26, tile: 42, player: 124, lyrics: 150, day: 142, notices: 178, calendar: 210, hours: 96, pending: 108, panel: 142, graph: 72, bar: 40, batteries: 40, tool: 66, clips: 142, notes: 142, apps: 126, game: 220, accounts: 110 };
const KIND_MIN = { lyrics: 112, notices: 128, clips: 104, notes: 104, apps: 82, accounts: 90 }, NO_SIDE = ["calendar", "day", "apps", "game"], LOW_ROOM = 344;
const kindOf = id => KINDS[id] || (id.startsWith("t_") ? "tool" : "tile");
const groupOf = zone => zone === "izq" || zone === "der" ? "top" : zone;
const zonesOf = group => group === "top" ? ["izq", "der"] : [group];
const fits = (group, id) => group === "pag" ? !!PAGES[id] : group === "top" ? !LOW_ONLY.includes(id) && !itemOf(id).page : !BAR_ONLY.includes(id) && (group === "abajo" || !TAB_ONLY.includes(id));
const inRow = id => !TAB_ONLY.includes(id);
const boxOf = (zone, id) => $(zone === "pag" ? "#nn-pages" : groupOf(zone) === "top" ? `#nn .zone[data-zone="${zone}"] .zitems` : LOW_ONLY.includes(id) ? "#nn .ztitle" : "#nn .zrows");

function flow(ids, room, side, at = 0) {
  const rows = [];
  let used = 0;
  while (at < ids.length) {
    const kind = kindOf(ids[at]), most = (side ? SIDE_MAX : KIND_MAX)[kind] || 1, want = KIND_H[kind], h = Math.min(want, KIND_MIN[kind] || want);
    if (side && NO_SIDE.includes(kind)) break;
    let n = 1;
    while (n < most && at + n < ids.length && kindOf(ids[at + n]) === kind) n++;
    const next = used + (rows.length ? 6 : 0) + h;
    if (next > room) break;
    used = next;
    const row = { kind, ids: ids.slice(at, at + n), h, want };
    at += n;
    if (kind === "calendar") { const s = flow(ids, KIND_H.calendar, true, at); row.side = s.rows; at = s.at; }
    rows.push(row);
  }
  let spare = room - used;
  rows.forEach(r => { const more = Math.min(spare, r.want - r.h); r.h += more; spare -= more; });
  return { rows, at, used };
}

const heightOf = ids => flow(ids.filter(inRow), Infinity).used;

function freeOf(zone) {
  const l = draft(), left = (group, ids) => ids.filter(id => fits(group, id) && !zonesOf(group).some(z => l[z].includes(id)));
  const loose = (S.notch_widgets || []).filter(w => !w.page).map(w => w.id), part = (title, group, ids) => ({ title, group, ids: left(group, ids) });
  if (zone === "top") return [part("", "top", loose)];
  if (zone === "pag") return [part("Páginas", "pag", Object.keys(PAGES)), part("Junto a las páginas", "abajo", TAB_ONLY)];
  return [part("", zone, zone === "abajo" ? loose : [...blocksOf(zone), ...(SMALL[zone] || [])])];
}

function iaText(who) {
  const l = ((S.ia || {}).usage || []).filter(u => u.provider === who && u.five_hour != null).slice(0, 3).map(u => Math.round(u.five_hour));
  return l.length ? l.join(" · ") + "%" : SAMPLE[who];
}

function layoutWith(id, group, zone, index, quiet) {
  const no = text => { if (!quiet) toast(text); return null; };
  const next = draft(), goal = zone && groupOf(zone), low = zone && goal !== "top" && goal !== "pag", before = low && heightOf(next[zone]);
  if (zone && !fits(goal, id)) return no("Eso no va ahí.");
  for (const g of new Set([group, goal])) if (g) zonesOf(g).forEach(z => (next[z] = next[z].filter(v => v !== id)));
  if (!next.pag.length && !zone) return no("Deja al menos una página.");
  if (!zone) return next;
  if (next[zone].length >= (ROOM[zone] || 24)) return no("Ya no cabe nada más ahí.");
  if (typeof index === "string") index = next[zone].includes(index) ? next[zone].indexOf(index) : undefined;
  next[zone].splice(Math.max(0, Math.min(index ?? next[zone].length, next[zone].length)), 0, id);
  if (low && heightOf(next[zone]) > Math.max(LOW_ROOM, before)) return no("Ya no cabe. Quita algo primero.");
  return next;
}

async function saveLayout(next) {
  if (!next) { renderLayout(); return; }
  const p = S.config.pc, same = (a, b) => JSON.stringify(a) === JSON.stringify(b), was = draft();
  const old = { notch_layout: p.notch_layout, notch_paginas: p.notch_paginas, notch_contenido: p.notch_contenido };
  const fresh = { notch_layout: { v: 2, izq: next.izq, der: next.der, abajo: next.abajo }, notch_paginas: next.pag, notch_contenido: Object.fromEntries(INNER.filter(k => !same(next[k], blocksOf(k))).map(k => [k, next[k]])) };
  const parts = { notch_layout: ["izq", "der", "abajo"], notch_paginas: ["pag"], notch_contenido: INNER };
  const changed = Object.keys(fresh).filter(k => parts[k].some(z => !same(next[z], was[z])));
  Object.assign(p, fresh);
  renderLayout();
  for (const k of changed) if (!(await put("pc." + k, fresh[k]))) { p[k] = old[k]; renderLayout(); }
}

const glyph = name => `<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${GLYPHS[name] || ""}</g>`;
const brand = id => `<g fill="${BRAND_COLOR[id]}">${BRANDS[id]}</g>`;

function icon(id) {
  if (id === "sapo") return '<svg class="wfrog" viewBox="0 0 44 36" aria-hidden="true"><use href="#frog" width="44" height="36"/></svg>';
  const art = BRANDS[id] ? brand(id) : id === "ia" ? brand("claude") : glyph(WIDGET_GLYPH[id] || itemOf(id).icon || "sparkles");
  return `<svg class="wi" viewBox="0 0 24 24" aria-hidden="true">${art}</svg>`;
}

const CALM = matchMedia("(prefers-reduced-motion: reduce)");
const GLIDE = "cubic-bezier(0.23, 1, 0.32, 1)";

function flip(sel, change) {
  const from = new Map($$(sel).map(e => [e.dataset.key, e.getBoundingClientRect()]));
  change();
  if (CALM.matches) return;
  $$(sel).forEach(e => {
    e.getAnimations().forEach(x => x instanceof CSSTransition || x.cancel());
    const a = from.get(e.dataset.key), b = e.getBoundingClientRect();
    if (!a) { e.animate([{ opacity: 0, transform: "scale(0.94)" }, { opacity: 1, transform: "none" }], { duration: 160, easing: GLIDE }); return; }
    const x = a.left - b.left, y = a.top - b.top;
    if (Math.abs(x) + Math.abs(y) > 0.5) e.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], { duration: 220, easing: GLIDE });
  });
}

function lift(e, el, hooks) {
  if (e.button) return;
  const x0 = e.clientX, y0 = e.clientY, r = el.getBoundingClientRect();
  let ghost = null;
  const move = v => {
    if (!ghost) {
      if (Math.hypot(v.clientX - x0, v.clientY - y0) < 5) return;
      ghost = el.cloneNode(true);
      ghost.classList.add("ghost");
      ghost.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;
      document.body.append(ghost);
      hooks.start();
    }
    ghost.style.transform = `translate(${v.clientX - x0}px, ${v.clientY - y0}px) scale(1.04)`;
    hooks.move(v.clientX, v.clientY);
  };
  const end = async v => {
    ["pointermove", "pointerup", "pointercancel", "keydown"].forEach((t, i) => window.removeEventListener(t, [move, end, end, esc][i]));
    if (!ghost) return;
    window.addEventListener("click", stop, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", stop, true), 0);
    const hole = hooks.end(v.type === "pointerup"), g = ghost;
    if (hole && !CALM.matches) {
      const b = hole.getBoundingClientRect();
      await g.animate([{ transform: g.style.transform }, { transform: `translate(${b.left - r.left}px, ${b.top - r.top}px)` }], { duration: 180, easing: GLIDE }).finished.catch(() => {});
    }
    g.remove();
    $$(".hole").forEach(n => n.classList.remove("hole"));
  };
  const stop = v => { v.stopPropagation(); v.preventDefault(); };
  const esc = v => { if (v.key === "Escape") end(v); };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", end);
  window.addEventListener("pointercancel", end);
  window.addEventListener("keydown", esc);
}

function dropIndex(box, x, y) {
  const s = $("#nn").getBoundingClientRect(), kids = $$(".w:not(.hole)", box);
  for (let i = 0; i < kids.length; i++) {
    const k = kids[i], l = s.left + k.offsetLeft, t = s.top + k.offsetTop;
    if (y < t || y <= t + k.offsetHeight && x < l + k.offsetWidth / 2) return i;
  }
  return kids.length;
}

function dragWidget(e, el, id, group) {
  if (e.target.closest(".wx")) return;
  const stage = $("#notch-editor"), tray = $(".tray", stage);
  let at = null, wait = 0, tab = null;
  const inside = (n, x, y) => { const r = n.getBoundingClientRect(); return x >= r.left - 4 && x <= r.right + 4 && y >= r.top - 4 && y <= r.bottom + 4; };
  const open = n => {
    const to = n ? n.dataset.id : null;
    if (to === tab) return;
    tab = to;
    clearTimeout(wait);
    if (to && to !== view) wait = setTimeout(() => { at = null; paintLayout(draft()); setView(to); }, 380);
  };
  lift(e, el, {
    start() { disarm(); $("#npop").classList.add("away"); stage.classList.add("dragging"); stage.dataset.drag = group; el.classList.add("hole"); trayText(true); },
    move(x, y) {
      if (group !== "pag" && !TAB_ONLY.includes(id)) open($$("#nn-pages .w").find(n => inside(n, x, y)));
      const zones = $$("#nn .zone").filter(n => (group === "pag") === (n.dataset.zone === "pag") && (view === "inicio" || !n.matches(".zone-tab") || TAB_ONLY.includes(id)));
      const z = zones.find(n => inside(n, x, y)), out = !z && inside(tray, x, y);
      $$("#nn .zone").forEach(n => n.classList.toggle("over", n === z));
      tray.classList.toggle("over", out);
      if (!z && !out) return;
      const zone = z ? z.dataset.zone : null;
      if (z && !fits(groupOf(zone), id)) return;
      const box = z && boxOf(zone, id), i = z ? dropIndex(box, x, y) : -1;
      if (at && at.zone === zone && at.i === i) return;
      const ref = z && $$(".w:not(.hole)", box)[i], before = ref ? ref.dataset.id : undefined;
      const next = layoutWith(id, group, zone, before, true);
      if (!next) return;
      at = { zone, i, next };
      paintLayout(next);
      const hole = zone && $(`#nn .w[data-key="${groupOf(zone)}:${id}"]`);
      if (hole) hole.classList.add("hole");
    },
    end(ok) {
      clearTimeout(wait);
      stage.classList.remove("dragging");
      delete stage.dataset.drag;
      $$(".over", stage).forEach(n => n.classList.remove("over"));
      closePop();
      const went = ok && at;
      if (went) saveLayout(at.next); else renderLayout();
      const n = $(`#notch-editor .w[data-key="${went ? at.zone && groupOf(at.zone) : group}:${id}"]`);
      if (n) n.classList.add("hole");
      return n;
    },
  });
}

function disarm() {
  $$("#nn .armed").forEach(n => { n.classList.remove("armed"); $$(".wx", n).forEach(x => x.remove()); });
}

function arm(el, id, group, name) {
  disarm();
  const x = document.createElement("button");
  x.className = "wx";
  x.innerHTML = icon2("x");
  x.setAttribute("aria-label", "Quitar " + name);
  x.onclick = e => { e.stopPropagation(); saveLayout(layoutWith(id, group, null)); };
  x.ondblclick = e => e.stopPropagation();
  el.classList.add("armed");
  el.append(x);
}

function iaCards() {
  const all = ((S.ia || {}).usage || []).filter(u => S.config.pc["notch_" + u.provider] !== false).slice(0, 2);
  const list = all.length ? all : [{ name: "Claude", provider: "claude", five_hour: 30 }];
  const box = document.createElement("div");
  list.forEach(u => {
    const c = document.createElement("span"), v = u.five_hour;
    c.className = "ia-card";
    c.innerHTML = icon(u.provider) + `<span><small></small><b>${v == null ? "--" : Math.round(v) + "%"}</b><i style="--v:${v || 0}%;--c:${v >= 90 ? "#ff5d5d" : v >= 70 ? "#ffb84d" : BRAND_COLOR[u.provider]}"></i></span>`;
    $("small", c).textContent = u.name;
    box.append(c);
  });
  return box.innerHTML;
}

const SONG = () => `<i>${icon2("music")}</i><span><b>Canción</b><small>Artista</small></span><i>${icon2("skip-back")}</i><i class="lit">${icon2("pause")}</i><i>${icon2("skip-forward")}</i>`;
const CARDS = {
  reloj: () => "<span><b data-now></b><small data-day></small></span>",
  clima: () => `<i class="sun">${icon2("cloud-sun")}</i><span><b>21°</b><small>Algo nublado</small></span>`,
  recordatorio: () => `<i class="sun">${icon2("alarm-clock")}</i><span><b>Tomar agua</b><small>12 min</small></span>`,
};
const rail = (v, c = "#fff") => `<u style="--v:${v}%;--c:${c}"></u>`;
const line = (glyphs, title, text, end = "") => `<span class="bl">${glyphs}<span><b>${title}</b>${text ? `<small>${text}</small>` : ""}</span>${end}</span>`;
const GRAPHS = { g_cpu: ["CPU", "12%", "#5fb7f0", [8, 10, 9, 14, 12, 22, 16, 12, 11, 18, 13, 12]], g_gpu: ["GPU", "8%", "#a78bfa", [4, 5, 5, 9, 7, 6, 12, 9, 8, 7, 9, 8]], g_ram: ["RAM", "46%", "#7fd08a", [17, 17, 18, 18, 18, 19, 19, 18, 18, 19, 19, 19]], g_red: ["Red", "2.4 MB/s", "#ffb84d", [2, 4, 3, 12, 26, 20, 9, 6, 15, 24, 12, 10]] };

function calendar() {
  const d = new Date(), y = d.getFullYear(), m = d.getMonth(), first = new Date(y, m, 1).getDay(), days = new Date(y, m + 1, 0).getDate();
  const name = d.toLocaleDateString("es-MX", { month: "long" });
  return `<b>${name[0].toUpperCase() + name.slice(1)} ${y}</b><span class="cal">${[..."DLMMJVS"].map(x => `<small>${x}</small>`).join("")}${"<s></s>".repeat(first)}${Array.from({ length: days }, (_, i) => `<s${i + 1 === d.getDate() ? ' class="on"' : ""}>${i + 1}</s>`).join("")}</span>`;
}

const BLOCKS = {
  day: () => `<span class="bl-day"><small>Hoy</small><b>3 h 20 min</b><small>Minecraft 2 h · Chrome 50 min · Discord 30 min</small></span>`,
  lyrics: () => `<span class="bl-lyrics"><small>La línea que pasó</small><b>La que va sonando</b><small>La que sigue</small></span>`,
  player: () => `<i class="cover">${icon2("music")}</i><span class="bl-main"><b>Canción</b><small>Artista</small>${rail(40)}<span class="keys">${icon2("skip-back")}<i class="lit">${icon2("pause")}</i>${icon2("skip-forward")}</span></span>`,
  notices: () => line(icon2("message-square"), "Mensaje nuevo", "Hace 2 min") + line(icon2("bell"), "Descarga lista", "Hace 10 min") + line(icon2("calendar"), "Junta a las 5", "Hace 1 h"),
  calendar,
  hours: () => `<span class="now"><i class="sun">${icon2("cloud-sun")}</i><b>21°</b></span>${[["1 pm", "sun", 23], ["2 pm", "sun", 24], ["3 pm", "cloud-sun", 23], ["4 pm", "cloud-rain", 20]].map(([h, g, t]) => `<span class="hour"><small>${h}</small>${icon2(g)}<b>${t}°</b></span>`).join("")}`,
  pending: () => `<small>Pendientes</small>` + line(icon2("alarm-clock"), "Tomar agua", "", "<small>12 min</small>") + line(icon2("alarm-clock"), "Llamar al banco", "", "<small>18:00</small>"),
  panel: id => { const [name, time, keys] = { panel_temporizador: ["Temporizador", "25:00", ["5", "15", "25", "45"]], panel_cronometro: ["Cronómetro", "00:00", ["Iniciar"]], panel_foco: ["Foco", "25 / 5", ["Empezar"]] }[id]; return `<small>${name}</small><b class="big">${time}</b><span class="ems">${keys.map(k => `<em>${k}</em>`).join("")}</span>`; },
  graph: id => { const [name, val, col, data] = GRAPHS[id]; return `<span class="gh">${icon(id)}<small>${name}</small><b>${val}</b></span><svg class="spark" viewBox="0 0 110 31" preserveAspectRatio="none" aria-hidden="true"><polyline points="${data.map((v, i) => `${i * 10},${30 - v}`).join(" ")}" fill="none" stroke="${col}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`; },
  bar: id => icon(id) + (id === "b_disco" ? rail(63) + "<b>352 GB libres</b>" : id === "b_brillo" ? rail(70, "#f2c14e") + "<b>70%</b>" : rail(87, "#7fd08a") + "<b>87%</b>"),
  batteries: () => `${icon2("battery")}<small>Audífonos</small><b>80%</b>${icon2("battery")}<small>Control</small><b>60%</b>`,
  tool: id => icon(id) + `<small>${widgetName(id)}</small>`,
  clips: () => ["Texto que copiaste", "https://ejemplo.com", "Otra nota"].map(t => line(icon2("clipboard"), t, "")).join(""),
  notes: () => ["Lista del súper", "Ideas para el video", "Apuntes de clase"].map(t => line(icon2("sticky-note"), t, "")).join(""),
  apps: () => [["Música", 70, "Bocinas"], ["Navegador", 45, "Audífonos"], ["Juego", 90, "Audífonos"]].map(([n, v, o]) => line(icon2("volume-2"), n, "", rail(v) + `<small>${v}%</small><em>${o}</em>`)).join(""),
  game: () => `<span class="flies">${icon2("bug").repeat(4)}</span>${icon("sapo")}`,
  accounts: iaCards,
};
const BARE = ["sapo", "sonido", "boton_letra", "temporizador", "cronometro", "ajustes", "flecha"];

function lookOf(id, zone) {
  const val = `<b data-val>${id === "claude" || id === "codex" ? iaText(id) : SAMPLE[id] || ""}</b>`;
  if (zone === "pag") return ["w-page", icon2(PAGES[id][0])];
  if (groupOf(zone) === "top") {
    if (BARE.includes(id)) return ["w-top", icon(id)];
    if (id === "ia") return ["w-top", ["claude", "codex"].filter(k => S.config.pc["notch_" + k]).map(k => icon(k) + `<b>${iaText(k)}</b>`).join("") || icon("ia")];
    return ["w-top", (id === "reloj" || id === "fecha" ? "" : icon(id)) + val];
  }
  if (id === "titulo") return ["w-name", PAGES[view][1]];
  const kind = kindOf(id);
  if (BLOCKS[kind]) return ["w-block b-" + kind, BLOCKS[kind](id)];
  if (kind === "card") return ["nn-card", CARDS[id]()];
  if (kind === "song") return ["nn-song", SONG()];
  if (kind === "ia") return ["w-ia", iaCards()];
  if (id === "temporizador") return ["w-chip", icon(id) + "<em>5 min</em><em>15 min</em><em>25 min</em><em>45 min</em>"];
  if (id === "cronometro") return ["w-chip", "<em>Cronómetro</em>"];
  if (id === "sonido" || id === "boton_letra") return ["w-chip", `<em class="on">${icon(id)}</em>`];
  return ["w-tile", icon(id) + `<span class="wt"><small>${widgetName(id)}</small>${val}</span>`];
}

const nameOf = (id, group) => group === "pag" ? PAGES[id][1] : widgetName(id);
const homeOf = (id, group) => group !== "top" ? group : ["sapo", "fecha", "reloj"].includes(id) ? "izq" : "der";

function widget(id, zone, group = groupOf(zone)) {
  const el = document.createElement("div"), name = nameOf(id, group);
  const add = () => {
    const next = layoutWith(id, group, homeOf(id, group));
    if (!next) return;
    if (group === "pag") view = id;
    saveLayout(next);
    paintPop();
  };
  el.dataset.id = id;
  el.dataset.key = group + ":" + id;
  el.tabIndex = 0;
  el.setAttribute("role", zone ? "listitem" : "button");
  el.setAttribute("aria-label", name);
  if (zone) {
    const [look, html] = lookOf(id, zone);
    el.className = "w " + look;
    el.innerHTML = html;
    el.title = zone === "pag" ? "Abrir " + name : name;
    if (zone === "pag") el.onclick = () => setView(id);
    el.ondblclick = () => arm(el, id, group, name);
  } else {
    el.className = "w w-add";
    el.innerHTML = (group === "pag" ? icon2(PAGES[id][0]) : icon(id)) + "<b></b>";
    $("b", el).textContent = name;
    if (group !== "pag") el.title = itemOf(id).desc || name;
    el.onclick = add;
  }
  el.onpointerdown = e => dragWidget(e, el, id, group);
  el.onkeydown = e => {
    if (e.target !== el) return;
    if (zone) widgetKey(e, el, id, zone);
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); add(); const n = $("#npop .w"); if (n) n.focus(); }
  };
  return el;
}

function widgetKey(e, el, id, zone) {
  const group = groupOf(zone), list = draft()[zone], idx = list.indexOf(id);
  const go = (z, i) => { e.preventDefault(); saveLayout(layoutWith(id, group, z, i)); const n = $(`#nn .w[data-key="${groupOf(z)}:${id}"]`); if (n) n.focus(); };
  if (e.key === "ArrowLeft" && idx > 0) go(zone, idx - 1);
  else if (e.key === "ArrowRight" && idx < list.length - 1) go(zone, idx + 1);
  else if (e.key === "ArrowLeft" && zone === "der") go("izq");
  else if (e.key === "ArrowRight" && zone === "izq") go("der", 0);
  else if (e.key === "ArrowDown" && group === "top") go(TAB_ONLY.includes(id) ? "abajo" : lowZone());
  else if (e.key === "ArrowUp" && group !== "top" && group !== "pag") go(homeOf(id, "top"));
  else if ((e.key === "Enter" || e.key === " ") && zone === "pag" && id !== view) { e.preventDefault(); setView(id); }
  else if (e.key === "Enter") { e.preventDefault(); arm(el, id, group, nameOf(id, group)); $(".wx", el).focus(); }
  else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); saveLayout(layoutWith(id, group, null)); }
}

function trayText(drag) {
  $("#tray-hint").textContent = drag ? "Suelta aquí para quitarlo. Para llevarlo a otra página, sostenlo sobre su icono." : "Doble clic en algo para quitarlo";
  $("#npage-reset").textContent = `Restablecer ${PAGES[view][1]}`;
}

function rowEl(r, zone, cut) {
  const row = document.createElement("div");
  row.className = "zrow" + (cut ? " cut" : "");
  if (cut) row.title = "Ya no cabe en el notch";
  row.append(...r.ids.map(id => { const el = widget(id, zone); if (BLOCKS[r.kind]) el.style.height = r.h + "px"; return el; }));
  if (r.side && r.side.length) {
    const side = document.createElement("div");
    side.className = "zside";
    side.append(...r.side.map(s => rowEl(s, zone)));
    row.append(side);
  }
  return row;
}

function paintLow(l) {
  const zone = lowZone(), ids = l[zone].filter(inRow), main = flow(ids, LOW_ROOM), rest = flow(ids, Infinity, false, main.at);
  $("#nn .zone-low").dataset.zone = zone;
  $("#nn .nplus-w").dataset.add = zone;
  $$("#nn-pages .w").forEach(n => { const on = n.dataset.id === view; n.classList.toggle("on", on); n.setAttribute("aria-current", on ? "page" : "false"); });
  $("#nn .ztitle").replaceChildren(...l.abajo.filter(id => LOW_ONLY.includes(id)).map(id => widget(id, "abajo")));
  $("#nn .zrows").replaceChildren(...main.rows.map(r => rowEl(r, zone)), ...rest.rows.map(r => rowEl(r, zone, true)));
  tick();
}

function paintLayout(l) {
  if (!l.pag.includes(view)) view = l.pag[0];
  flip("#notch-editor .w", () => {
    ["izq", "der", "pag"].forEach(z => boxOf(z).replaceChildren(...l[z].map(id => widget(id, z))));
    paintLow(l);
  });
}

function setView(id) {
  if (id === view) return;
  view = id;
  flip("#nn .zone-tab .w, #nn .zone-low .w", () => paintLow(draft()));
  trayText($("#notch-editor").classList.contains("dragging"));
}

function renderLayout() {
  paintLayout(draft());
  trayText(false);
}

function paintPop() {
  if (!adding) return;
  const parts = freeOf(adding).filter(p => p.ids.length), body = $("#npalette");
  $("#npop-t").textContent = adding === "top" ? "Agregar a la barra" : adding === "pag" ? "Agregar página" : "Agregar a " + PAGES[view][1];
  body.replaceChildren(...parts.flatMap(p => {
    const box = document.createElement("div");
    box.className = "palette";
    box.append(...p.ids.map(id => widget(id, null, p.group)));
    if (!p.title) return [box];
    const h = document.createElement("h4");
    h.textContent = p.title;
    return [h, box];
  }));
  if (!parts.length) body.textContent = INNER.includes(adding) ? `Ya está puesto todo lo de ${PAGES[adding][1]}.` : "Ya está todo puesto.";
}

function openPop(b) {
  const pop = $("#npop"), again = adding === b.dataset.add;
  closePop();
  if (again) return;
  adding = b.dataset.add;
  b.setAttribute("aria-expanded", "true");
  paintPop();
  pop.hidden = false;
  pop.style.maxHeight = "";
  const r = b.getBoundingClientRect(), gap = 8, top = 48, under = innerHeight - r.bottom - gap * 2, over = r.top - top - gap;
  const down = under >= Math.min(pop.offsetHeight, 260) || under >= over, h = Math.min(pop.offsetHeight, Math.max(180, down ? under : over));
  pop.style.maxHeight = h + "px";
  pop.style.left = Math.max(gap, Math.min(r.left + r.width / 2 - pop.offsetWidth / 2, innerWidth - pop.offsetWidth - gap)) + "px";
  pop.style.top = Math.max(top, down ? r.bottom + gap : r.top - gap - h) + "px";
  $("#npalette").scrollTop = 0;
  const first = $("#npop .w");
  if (first) first.focus({ preventScroll: true });
}

function closePop(back) {
  const b = adding && $(`#nn .nplus[aria-expanded="true"]`);
  adding = null;
  $("#npop").hidden = true;
  $("#npop").classList.remove("away");
  $$("#nn .nplus").forEach(n => n.setAttribute("aria-expanded", "false"));
  if (back && b) b.focus();
}

function bindEditor() {
  $$("#nn .nplus").forEach(b => (b.onclick = () => openPop(b)));
  $("#npop-x").onclick = () => closePop(true);
  $("#nlayout-reset").onclick = () => saveLayout({ ...structuredClone(DEFAULT_LAYOUT), pag: Object.keys(PAGES), ...Object.fromEntries(INNER.map(p => [p, blocksOf(p)])) });
  $("#npage-reset").onclick = () => saveLayout({ ...draft(), [lowZone()]: view === "inicio" ? [...DEFAULT_LAYOUT.abajo] : blocksOf(view) });
  window.addEventListener("pointerdown", e => {
    if (!e.target.closest(".armed")) disarm();
    if (adding && !e.target.closest("#npop, .nplus")) closePop();
  }, true);
  window.addEventListener("keydown", e => { if (e.key !== "Escape") return; disarm(); if (adding) closePop(true); });
  window.addEventListener("resize", () => adding && closePop());
  window.addEventListener("wheel", e => { if (adding && !e.target.closest("#npop")) closePop(); }, { passive: true });
}

function posOf(p) { return p === "auto" || !p ? { x: 0.5, y: 0 } : p; }

function onSide() { const x = posOf(S.config.pc.notch_pos).x; return x <= 0.02 || x >= 0.98; }
function screenOf() {
  const mon = (S.monitors || []).filter(m => m.w && m.h);
  const at = S.config.pc.notch;
  return (/^\d+$/.test(at) ? (S.monitors || [])[at] : at === "arriba" ? [...mon].sort((x, y) => x.y - y.y)[0] : mon.find(m => m.primary)) || { w: 1920, h: 1080 };
}

function pillUp(y) {
  const p = S.config.pc, h = screenOf().h, need = 440 * p.notch_escala;
  if (y <= 0.001) return false;
  if (y >= 0.999) return true;
  if (onSide() && p.notch_abre === "arriba" && y * h >= need) return true;
  if (onSide() && p.notch_abre === "abajo" && (1 - y) * h >= need) return false;
  return y > 0.5;
}

function corners(r, x, top, bottom) {
  const l = x <= 0.02, e = x >= 0.98;
  return [top || l, top || e, bottom || e, bottom || l].map(f => (f ? 0 : r) + "px").join(" ");
}

const icon2 = name => `<svg class="wi" viewBox="0 0 24 24" aria-hidden="true">${glyph(name)}</svg>`;

function initLayout() {
  $$("[data-brand]").forEach(e => (e.innerHTML = brand(e.dataset.brand)));
  let last = "principal";
  $("#notch-on").onchange = async e => {
    if (!e.target.checked) last = S.config.pc.notch;
    await put("pc.notch", e.target.checked ? last : "apagado");
    renderNotch();
  };
  $$("[data-glyph]").forEach(e => (e.innerHTML = icon2(e.dataset.glyph)));
  $("#go-accounts").onclick = () => { showTab($('nav button[data-tab="cerebro"]')); $("#ia-group").scrollIntoView(); $("#ia-name").focus({ preventScroll: true }); };
  bindEditor();
}

function renderFoodMons() {
  const mon = (S.monitors || []).filter(m => m.w && m.h), box = $("#food-mons"), now = S.config.pc.food_monitor;
  if (!mon.length) { box.replaceChildren(); return; }
  const x0 = Math.min(...mon.map(m => m.x)), y0 = Math.min(...mon.map(m => m.y));
  const k = Math.min(150 / (Math.max(...mon.map(m => m.x + m.w)) - x0), 96 / (Math.max(...mon.map(m => m.y + m.h)) - y0));
  const main = mon.find(m => m.primary) || mon[0], top = [...mon].sort((a, b) => a.y - b.y)[0];
  const sel = now === "principal" ? main.index : now === "arriba" ? top.index : now;
  box.style.width = (Math.max(...mon.map(m => m.x + m.w)) - x0) * k + "px";
  box.style.height = (Math.max(...mon.map(m => m.y + m.h)) - y0) * k + "px";
  box.replaceChildren(...mon.map(m => {
    const b = document.createElement("button");
    b.style.cssText = `left:${(m.x - x0) * k}px;top:${(m.y - y0) * k}px;width:${m.w * k - 3}px;height:${m.h * k - 3}px`;
    b.textContent = m.index + 1;
    b.title = m.label;
    b.setAttribute("aria-label", m.label);
    b.setAttribute("aria-pressed", String(m.index) === String(sel));
    b.onclick = async () => { if (await put("pc.food_monitor", m.index)) render(); };
    return b;
  }));
  const hit = mon.find(m => String(m.index) === String(sel));
  $("#food-where").textContent = hit ? hit.label : now === "sapo" ? "En la pantalla donde esté el sapo." : now === "auto" ? "En cualquier pantalla libre." : "Esa pantalla no está conectada.";
}

const IA_NAMES = { claude: "Claude", codex: "Codex" };

function iaRing(five, seven, who) {
  const arc = (r, w, v) => `<circle cx="24" cy="24" r="${r}" fill="none" stroke="#fff" stroke-opacity=".1" stroke-width="${w}"/>` + (v == null ? "" : `<circle cx="24" cy="24" r="${r}" fill="none" stroke="${v >= 90 ? "#ff5d5d" : v >= 70 ? "#ffb84d" : BRAND_COLOR[who] || "#b9a3f5"}" stroke-width="${w}" stroke-linecap="round" pathLength="100" stroke-dasharray="${Math.max(0, Math.min(100, v))} 100" transform="rotate(-90 24 24)"/>`);
  return `<svg class="ia-ring" viewBox="0 0 48 48" aria-hidden="true">${arc(20, 4.5, five)}${arc(13, 3.6, seven)}<g transform="translate(16.5 16.5) scale(.625)" style="color:${BRAND_COLOR[who] || "#fff"}" fill="currentColor">${BRANDS[who] || ""}</g></svg>`;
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
    if (r.remote && r.remote.expired) meta.textContent = "Su sesión caducó. Pega otro código.";
    el.innerHTML = iaRing(r.usage && r.usage.five_hour, r.usage && r.usage.seven_day, r.provider);
    el.title = (IA_NAMES[r.provider] || r.provider) + (r.remote && !r.remote.local ? ", otra compu" : ", esta PC");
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
  if ($("#nn .w")) renderLayout();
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

let loginTimer = 0;

function showLogin(on, text = "", ok = false) {
  $("#ia-new").hidden = on;
  $("#ia-wait").hidden = !on;
  const r = $("#ia-login-result");
  r.className = "result " + (ok ? "ok" : "bad");
  r.textContent = text;
}

async function pollLogin() {
  clearTimeout(loginTimer);
  const r = await pywebview.api.ia_login_state(), l = r.login;
  $("#ia-link").disabled = !l.url;
  $("#ia-link").dataset.url = l.url;
  if (l.step === "espera") { loginTimer = setTimeout(pollLogin, 1000); return; }
  if (l.step === "lista") {
    $("#ia-name").value = "";
    showLogin(false, `Cuenta «${l.name}» agregada. Su uso aparece en unos segundos.`, true);
    S.ia = r.ia;
    renderIa();
  } else showLogin(false, l.error);
}

function initLogin() {
  const go = async () => {
    const r = await pywebview.api.ia_login($("#ia-name").value);
    if (!r.ok) { showLogin(false, r.error); return; }
    showLogin(true);
    pollLogin();
  };
  $("#ia-login").onclick = go;
  $("#ia-name").onkeydown = e => { if (e.key === "Enter") go(); };
  $("#ia-link").onclick = async e => toast(await copyText(e.currentTarget.dataset.url) ? "Enlace copiado. Ábrelo donde tengas la otra cuenta." : "No pude copiar al portapapeles.");
  $("#ia-send").onclick = async () => {
    const r = await pywebview.api.ia_login_code($("#ia-paste").value);
    $("#ia-paste").value = "";
    if (!r.ok) toast(r.error);
  };
  $("#ia-cancel").onclick = async () => { clearTimeout(loginTimer); await pywebview.api.ia_login_cancel(); showLogin(false); };
}

function initIa() {
  initLogin();
  ["claude", "codex"].forEach(p => {
    $("#ia-cmd-" + p).onclick = async () => {
      const r = await pywebview.api.ia_command(p);
      if (r.ok && await copyText(r.command)) toast("Comando copiado. Pégalo en la otra compu, en PowerShell o CMD.");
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

const TOUR = ["hola", "funciones", "manejo", "llave", "oido", "listo"];
let tourAt = 0;
let tourHeard = false;
let tourBusy = false;

function tourKeyed() {
  return S.has_key || S.env_key;
}

function tourNeeded() {
  const state = S.config.startup.tour;
  return state === "empezado" || (state !== "listo" && !tourKeyed() && S.config.brain.provider === "gemini");
}

function renderTour() {
  const step = TOUR[tourAt];
  $$(".tour-step").forEach(s => (s.hidden = s.dataset.step !== step));
  $$(".tour-bar li").forEach((li, i) => li.classList.toggle("on", i <= tourAt));
  $("#tour-n").textContent = `Paso ${tourAt + 1} de ${TOUR.length}`;
  $("#tour").setAttribute("aria-labelledby", "tour-t" + tourAt);
  $("#tour-back").hidden = tourAt === 0;
  $("#tour-skip").hidden = step === "listo";
  const next = $("#tour-next");
  const later = (step === "llave" && !tourKeyed()) || (step === "oido" && !tourHeard);
  next.classList.toggle("primary", !later);
  next.textContent = later ? "Ahora no" : step === "hola" ? "Empezar" : step === "listo" ? "Terminar" : step === "oido" && tourWantsModels() ? "Descargar y continuar" : "Continuar";
  $("#tour-voice").textContent = tourWantsModels() ? "Tu voz se convierte a texto en esta PC. Para eso se descargan 433 MB de modelos, una sola vez." : "";
  next.disabled = tourBusy;
  $("#tour-key-go").disabled = tourBusy;
  $$("#tour-listen button").forEach(b => b.setAttribute("aria-pressed", tourHeard && b.dataset.v === S.config.voice.listen));
  $("#tour-auto").checked = S.startup.enabled;
  $("#tour-auto").disabled = !S.startup.available && !S.startup.enabled;
}

function tourGo(i) {
  tourAt = Math.max(0, Math.min(TOUR.length - 1, i));
  if (TOUR[tourAt] === "llave" && tourKeyed() && !$("#tour-key-result").textContent) tourSay("Ya tienes una llave guardada. Pega otra solo si quieres cambiarla.", "ok");
  renderTour();
  $("#tour").scrollTop = 0;
  $("#tour-t" + tourAt).focus({ preventScroll: true });
}

function tourOpen() {
  tourHeard = S.config.startup.tour === "listo";
  $("#tour").hidden = false;
  $("main").inert = $(".side").inert = true;
  meterStop();
  tourGo(0);
}

async function tourEnd() {
  if (!tourHeard && S.config.startup.tour !== "listo") {
    const r = await pywebview.api.set_listen("apagado");
    if (!r.ok) return toast("No se guardó: " + r.error);
    S.config.voice.listen = r.value;
    S.config.brain.ambient = r.ambient;
  }
  await put("startup.tour", "listo");
  if (S.config.startup.tour === "listo") tourClose();
}

function tourClose() {
  $("#tour").hidden = true;
  $("main").inert = $(".side").inert = false;
  render();
}

function tourSay(text, kind = "") {
  const res = $("#tour-key-result");
  res.className = "result " + kind;
  res.textContent = text;
}

async function tourKey() {
  const inp = $("#tour-key");
  const key = inp.value.trim();
  if (!key || tourBusy) return;
  tourBusy = true;
  tourSay("Comprobando con Google…");
  renderTour();
  let r;
  for (let i = 0; i < 14; i++) {
    r = await pywebview.api.setup_key(key);
    if (r.status !== "wait") break;
    tourSay("Google puede tardar un minuto en activar una llave nueva. Sigo intentando…");
    await new Promise(done => setTimeout(done, 5000));
  }
  tourBusy = false;
  if (r.ok) {
    S.has_key = true;
    inp.value = "";
    tourSay(r.status === "limit" ? "Llave guardada. Llegaste al límite gratis por ahora; espera un rato para usarla." : "Llave comprobada y guardada.", "ok");
    renderKey();
  } else tourSay(r.error, "bad");
  renderTour();
  if (r.ok) $("#tour-next").focus();
}

let modelsTimer = 0;

function renderModels() {
  const m = S.models;
  $$(".models").forEach(r => (r.hidden = m.ready));
  $$(".models-hint").forEach(h => (h.textContent = m.running ? (m.percent >= 99 ? "Instalando…" : `Descargando, ${m.percent} %. Puedes cerrar esta ventana.`) : m.error || "Hacen falta para oírte y hablar. Son 433 MB, una sola vez."));
  $$(".models-go").forEach(b => (b.hidden = m.running));
  clearTimeout(modelsTimer);
  if (m.running) modelsTimer = setTimeout(async () => { S.models = await pywebview.api.models_state(); renderModels(); renderTour(); }, 1000);
}

async function modelsStart() {
  S.models = await pywebview.api.models_start();
  renderModels();
}

function tourWantsModels() {
  return tourHeard && S.config.voice.listen !== "apagado" && !S.models.ready && !S.models.running;
}

function bindTour() {
  $$(".models-go").forEach(b => (b.onclick = modelsStart));
  $("#tour-open").onclick = tourOpen;
  $("#tour-back").onclick = () => tourGo(tourAt - 1);
  $("#tour-next").onclick = async () => {
    if (TOUR[tourAt] === "hola" && S.config.startup.tour === "pendiente") await put("startup.tour", "empezado");
    if (TOUR[tourAt] === "oido" && tourWantsModels()) await modelsStart();
    if (TOUR[tourAt] !== "listo") return tourGo(tourAt + 1);
    await tourEnd();
  };
  $("#tour-skip").onclick = tourEnd;
  $("#tour-key-go").onclick = tourKey;
  $("#tour-key").onkeydown = e => { if (e.key === "Enter") tourKey(); };
  $$("#tour-listen button").forEach(b => (b.onclick = async () => {
    const r = await pywebview.api.set_listen(b.dataset.v);
    if (!r.ok) return toast("No se guardó: " + r.error);
    S.config.voice.listen = r.value;
    S.config.brain.ambient = r.ambient;
    tourHeard = true;
    renderTour();
  }));
  $("#tour-auto").onchange = async () => { await applyStartup($("#tour-auto").checked); renderTour(); };
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("#tour").hidden && !tourBusy) tourEnd(); });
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
  bindTour();
  renderModels();
  render();
  const old = { oido: "voz", inicio: "general", acerca: "general" };
  const want = old[START_TAB] || START_TAB;
  const first = (want && $(`nav button[data-tab="${want}"]`)) || $("nav button");
  showTab(first);
  if (tourNeeded()) tourOpen();
}

if (window.pywebview && window.pywebview.api && window.pywebview.api.state) start();
else window.addEventListener("pywebviewready", start, { once: true });
