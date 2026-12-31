// Owner-only observations synced to the authenticated HA instance.
const DAY = 86400000;
const trips = ["Unclassified", "Work", "Curling", "Personal"];

export function context(hass, purpose, now) {
  const state = id => hass.states[id]?.state;
  const trip = state("input_boolean.trip");
  const guests = state("input_boolean.guest_mode");
  const month = new Date(now).getUTCMonth();
  const tags = [["Winter", "Spring", "Summer", "Fall"][Math.floor(((month + 1) % 12) / 3)]];
  tags.push(trip === "on" ? purpose + " trip" : trip === "off" ? "No trip" : "Trip unknown");
  if (guests !== "off") tags.push(guests === "on" ? "Guests" : "Guests unknown");
  if (Object.keys(hass.states).some(id => id.startsWith("media_player.") && state(id) === "playing"))
    tags.push("Media");
  return tags;
}

export function prune(data, now) {
  const start = (Math.floor(now / DAY) - 29) * DAY;
  data.rows = data.rows.filter(row => row.at >= start && row.at <= now);
  return data;
}

export function guidance(rows) {
  const groups = new Map();
  for (const {item, kind, tags, at, count = 1} of rows) {
    for (const tag of tags) {
      const key = [tag, kind, item].join("|");
      if (!groups.has(key)) groups.set(key, {tag, kind, item, count: 0, days: new Set()});
      const group = groups.get(key);
      group.count += count;
      group.days.add(Math.floor(at / DAY));
    }
  }
  const tips = {View: "Consider a navigation shortcut", Detail: "Show a status tile",
    Control: "Consider a quick control", Tap: "Check whether access needs fewer taps",
    Visible: "Visible on screen only"};
  const lines = [];
  const prompts = {
    "Work trip": "Would a quiet remote status summary help between meetings?",
    "Curling trip": "Would quick checks between draws and return readiness help?",
    "Personal trip": "Consider pet care, water and security together in Travel.",
    "Unclassified trip": "Choose the current trip purpose above for future samples.",
    Guests: "Keep guest privacy status visible. Avoid private room shortcuts.",
    Media: "Consider grouping playback and room volume together.",
    Winter: "Review heating and freeze protection access.",
    Spring: "Review water and outdoor status access.",
    Summer: "Review cooling and outdoor controls.",
    Fall: "Review lighting and heating as daylight changes."
  };
  const sorted = [...groups.values()].sort((a,b) => b.days.size - a.days.size || b.count - a.count);
  for (const tag of new Set(sorted.map(g => g.tag))) {
    lines.push("\n" + tag);
    if (prompts[tag]) lines.push(prompts[tag]);
    for (const kind of Object.keys(tips)) {
      for (const g of sorted.filter(g => g.tag === tag && g.kind === kind).slice(0,3)) {
        const tip = kind === "Control" && tag.startsWith("Guests") ? "Review privacy first" :
          g.days.size >= 3 || kind === "Visible" ? tips[kind] : "Gather more days";
        lines.push(kind + " · " + g.item + " × " + g.count + " on " + g.days.size + "d — " + tip);
      }
    }
  }
  return lines.join("\n");
}

export function observe(data, hass, kind, item, at) {
  if (!hass.user?.is_owner || !data.enabled) return;
  if (kind !== "View" && !Object.hasOwn(hass.states, item)) return;
  if (hass.states["input_boolean.trip"]?.state !== "on") data.purpose = trips[0];
  const tags = context(hass, data.purpose, at);
  const existing = data.rows.findLast(row => row.item === item && row.kind === kind &&
    Math.floor(row.at / DAY) === Math.floor(at / DAY) && row.tags.join() === tags.join());
  if (existing) existing.count++;
  else data.rows.push({at, kind, item, tags, count: 1});
}

export function pageFor(hass, pathname) {
  if (/^\/config\/(devices|entities)(?:\/dashboard)?\/?$/.test(pathname))
    return pathname.split("/").slice(1,3).join("/");
  const device = pathname.match(/^\/config\/devices\/device\/([a-f0-9]{32})\/?$/i);
  if (device) return "Device/" + device[1];
  const [, panel, view = "default"] = pathname.split("/");
  return hass?.panels?.[panel]?.component_name === "lovelace" &&
    /^[a-z0-9_-]+$/i.test(view) ? panel + "/" + view : "";
}

export function initialData() {
  return {rows: [], purpose: trips[0], notes: "", enabled: true};
}

export function combined(clients, selected) {
  return Object.entries(clients).filter(([id]) => !selected || id === selected)
    .flatMap(([, client]) => client.rows);
}

function install() {
  const current = () => document.querySelector("home-assistant")?.hass;
  const owner = current().user.id;
  const key = "calm-insights-v1:" + owner;
  const idKey = key + ":client";
  if (!localStorage.getItem(idKey)) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    localStorage.setItem(idKey, Array.from(bytes, b => b.toString(16).padStart(2,"0")).join(""));
  }
  const client = localStorage.getItem(idKey);
  const defaultLabel = (/iPad|Tablet/i.test(navigator.userAgent) ? "Tablet" :
    /Mobile/i.test(navigator.userAgent) ? "Phone" : "Browser") + " " + client.slice(0,5);
  let pending, retry;
  async function sync() {
    if (!authorized() || localStorage.getItem(idKey) !== client) return;
    const data = read();
    if (!data.revision) save(data);
    await current().callWS({type:"ui_insights/sync", client, revision:data.revision,
      label:data.label || defaultLabel, notes:data.notes, rows:data.rows});
  }
  function schedule() {
    if (pending) return;
    pending = setTimeout(() => {
      pending = null;
      sync().catch(() => {
        clearTimeout(retry);
        retry = setTimeout(schedule, 30000);
      });
    }, 1500);
  }
  const read = () => {
    const data = prune(JSON.parse(localStorage.getItem(key) || "null") ??
      initialData(), Date.now());
    const trip = current()?.states["input_boolean.trip"];
    if (trip?.state !== "on" || data.cycle !== trip?.last_changed) data.purpose = trips[0];
    data.cycle = trip?.state === "on" ? trip.last_changed : undefined;
    return data;
  };
  const save = data => {
    try {
      data.revision = Math.max(Date.now(), (data.revision || 0) + 1);
      localStorage.setItem(key, JSON.stringify(data));
      schedule();
    }
    catch {
      clearInterval(timer);
      listeners.abort();
      dialog.remove();
      alert("Dashboard review stopped. Browser storage unavailable or full.");
    }
  };
  const dialog = document.createElement("dialog");
  dialog.style.cssText = "max-width:min(90vw,36rem);max-height:80dvh;overflow:auto;border:0;border-radius:16px;background:var(--card-background-color,Canvas);color:var(--primary-text-color,CanvasText)";
  dialog.innerHTML = `<h2>Dashboard review · 30 days</h2>
    <p>Owner report in Home Assistant. Counts overlap across contexts. Taps are attempts. Visibility samples are not proof of attention.</p>
    <label>Report for <select id="scope"></select></label>
    <p role="status"></p>
    <label>This client’s name <input maxlength="64"></label><br>
    <label>Current trip purpose <select></select></label>
    <p><label>What should we add, keep or change? Include when it matters.
    <textarea maxlength="1500" rows="4" style="width:95%"></textarea></label></p>
    <button>Save</button> <button></button> <button>Erase</button> <button>Close</button>
    <pre style="white-space:pre-wrap;overflow-wrap:anywhere;font:inherit"></pre>`;
  const select = dialog.querySelector("select:not(#scope)");
  const scope = dialog.querySelector("#scope");
  const label = dialog.querySelector("input");
  const status = dialog.querySelector("[role=status]");
  for (const name of trips) select.add(new Option(name, name));
  const notes = dialog.querySelector("textarea");
  const [commit, toggle, erase, close] = dialog.querySelectorAll("button");
  for (const el of [scope, label, select, commit, toggle, erase, close]) el.style.minHeight = "44px";
  let generation = 0;
  async function show() {
    const request = ++generation;
    const data = read();
    label.value = data.label || defaultLabel;
    select.value = data.purpose;
    select.disabled = current().states["input_boolean.trip"]?.state !== "on";
    notes.value = data.notes;
    toggle.textContent = data.enabled ? "Pause here" : "Start here";
    erase.textContent = "Erase this client";
    status.textContent = "Syncing with Home Assistant…";
    dialog.querySelector("pre").textContent = "";
    if (!dialog.open) dialog.showModal();
    let clients;
    try {
      await sync();
      if (!authorized()) return;
      clients = await current().callWS({type:"ui_insights/report"});
    } catch {
      if (request !== generation) return;
      status.textContent = "Sync unavailable. Showing this client only. Reopen to retry.";
      clients = {[client]: {...data, label:label.value}};
    }
    if (!authorized() || request !== generation) return;
    if (status.textContent.startsWith("Syncing")) status.textContent = "Synced · " + Object.keys(clients).length + " clients";
    const previous = scope.value;
    scope.replaceChildren(new Option("All devices",""));
    for (const [id, entry] of Object.entries(clients))
      scope.add(new Option(entry.label + (id === client ? " (here)" : ""),id));
    if (Object.hasOwn(clients, previous)) scope.value = previous;
    scope.onchange = () => {
      const feedback = Object.entries(clients).filter(([id,c]) => c.notes && (!scope.value || scope.value === id))
        .map(([,c]) => c.label + " · " + c.notes).join("\n");
      dialog.querySelector("pre").textContent = feedback + "\n" +
      (guidance(combined(clients, scope.value).map(row => {
        if (!row.item.startsWith("Device/")) return row;
        const device = current().devices?.[row.item.slice(7)];
        return {...row, item: device?.name_by_user || device?.name || row.item};
      })) || "No samples yet.");
    };
    scope.onchange();
  }
  function update(change) {
    const data = read();
    data.purpose = select.disabled ? trips[0] : select.value;
    data.notes = notes.value;
    data.label = label.value.trim() || defaultLabel;
    if (change) data.enabled = !data.enabled;
    save(data);
    show();
  }
  commit.onclick = () => { if (authorized()) update(false); };
  toggle.onclick = () => { if (authorized()) update(true); };
  erase.onclick = () => {
    if (authorized() && confirm("Erase this browser’s observations and feedback?")) {
      save({...initialData(), revision:read().revision, enabled:false});
      show();
    }
  };
  close.onclick = () => dialog.close();
  dialog.onclose = () => {
    if (location.hash === "#ui-insights") history.replaceState(history.state, "", location.pathname + location.search);
    hash = "";
  };
  document.body.append(dialog);
  const route = () => pageFor(current(), location.pathname);
  const authorized = () => current()?.user?.is_owner && current().user.id === owner;
  function record(kind, item) {
    if (!authorized() || document.hidden || dialog.open || !route()) return;
    const hass = current();
    if (kind !== "View" && !Object.hasOwn(hass.states, item)) return;
    const data = read();
    if (!data.enabled) return;
    observe(data, hass, kind, item, Date.now());
    save(data);
  }
  const listeners = new AbortController();
  function listen(type, fn) {
    window.addEventListener(type, fn, {capture:true, signal:listeners.signal});
  }
  listen("hass-more-info", e => record("Detail", e.detail?.entityId));
  listen("keydown", e => {
    if (authorized() && e.altKey && e.shiftKey && e.code === "KeyU" && !dialog.open) show();
  });
  listen("click", e => {
    if (!e.isTrusted || dialog.open || !authorized()) return;
    const path = e.composedPath();
    const card = path.find(el => el.config?.entity || el._config?.entity);
    const config = card?.config ?? card?._config;
    const control = path.some(el => ["ha-switch","ha-slider","ha-control-slider"].includes(el.localName))
      || ["toggle","perform-action","call-service"].includes(config?.tap_action?.action);
    const entity = config?.entity ?? path.find(el => el.stateObj?.entity_id)?.stateObj.entity_id;
    record(control ? "Control" : "Tap", entity);
  });
  let last = "", sampled = 0, hash = "";
  function tick() {
    if (!authorized()) {
      dialog.remove();
      listeners.abort();
      clearInterval(timer);
      return;
    }
    if (document.hidden) return;
    if (location.hash === "#ui-insights" && hash !== location.hash) show();
    hash = location.hash;
    const page = route();
    if (!page) { last = ""; return; }
    if (dialog.open) return;
    if (page === last && Date.now() - sampled < 60000) return;
    const fresh = read();
    if (!fresh.enabled) return;
    if (page !== last) observe(fresh, current(), "View", page, Date.now());
    sampled = Date.now();
    last = page;
    const seen = new Set();
    function scan(root) {
      for (const el of root.querySelectorAll("*")) {
        if (el.shadowRoot) scan(el.shadowRoot);
        if (el.localName !== "hui-card") continue;
        const id = el.config?.entity ?? el.firstElementChild?.config?.entity;
        if (!id || seen.has(id)) continue;
        const surface = el.firstElementChild ?? el;
        const box = surface.getBoundingClientRect();
        if (box.width && box.height && box.bottom > 0 && box.top < innerHeight &&
            box.right > 0 && box.left < innerWidth && surface.checkVisibility?.({visibilityProperty:true})) {
          seen.add(id);
          observe(fresh, current(), "Visible", id, sampled);
        }
      }
    }
    if (current().panels?.[location.pathname.split("/")[1]]?.component_name === "lovelace")
      scan(document.querySelector("home-assistant").shadowRoot);
    save(fresh);
  }
  const timer = setInterval(tick, 2000);
  schedule();
  tick();
}

if (typeof document !== "undefined") {
  const ready = setInterval(() => {
    const hass = document.querySelector("home-assistant")?.hass;
    if (!hass?.user || !document.body) return;
    clearInterval(ready);
    if (hass.user.is_owner) install();
  }, 1500);
}
