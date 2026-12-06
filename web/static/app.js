// FoodBridge console: vanilla JS over the Python API in web/server.py.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const state = {
  data: null,
  role: localStorage.getItem("fb.role") || "kitchen",
  view: localStorage.getItem("fb.view") || "dispatch",
  kitchen: localStorage.getItem("fb.kitchen") || "",
  selected: null,
  preview: null,
  dispatched: null,
  clockOffset: 0,
};

const CATEGORY_LABEL = {
  vegetarian: "Vegetarian",
  vegan: "Vegan",
  "non-vegetarian": "Non-veg",
  bakery: "Bakery",
  fruit: "Fruit",
  dairy: "Dairy",
};

// ---------- helpers ----------

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const catLabel = (c) => CATEGORY_LABEL[c] || c.charAt(0).toUpperCase() + c.slice(1);
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const num = (n) => Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });

function parseLocal(str) {
  const [d, t] = str.split(" ");
  const [y, m, day] = d.split("-").map(Number);
  const [h, mi] = t.split(":").map(Number);
  return new Date(y, m - 1, day, h, mi);
}
const now = () => new Date(Date.now() + state.clockOffset);
const minutesUntil = (str) => Math.floor((parseLocal(str) - now()) / 60000);
const pad = (n) => String(n).padStart(2, "0");
const toLocalInput = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;

function fmtLeft(min) {
  if (min <= 0) return "Expired";
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}
function fmtShort(min) {
  if (min <= 0) return "Expired";
  if (min < 60) return `${min} min`;
  const m = min % 60;
  return m ? `${Math.floor(min / 60)}h ${m}m` : `${Math.floor(min / 60)} h`;
}
function fmtDay(str) {
  const d = parseLocal(str);
  const today = now();
  const startOf = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((startOf(today) - startOf(d)) / 86400000);
  const time = str.slice(11);
  if (diff === 0) return `Today ${time}`;
  if (diff === 1) return `Yesterday ${time}`;
  return `${d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} ${time}`;
}
const timeTone = (min) => (min <= 60 ? "critical" : min <= 180 ? "warning" : "idle");

async function api(path, body) {
  const res = await fetch(path, body === undefined
    ? { headers: { Accept: "application/json" } }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error || `Request failed (${res.status})`);
  return json;
}

let toastTimer;
function toast(message) {
  const el = $("[data-toast]");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), 4200);
}

const ngoName = (id) => state.data.ngos.find((n) => n.ngo_id === id)?.ngo_name || id;
const foodById = (id) => state.data.foods.find((f) => f.food_id === id);

// ---------- data ----------

async function load() {
  state.data = await api("/api/state");
  state.clockOffset = parseLocal(state.data.now) - new Date(new Date().setSeconds(0, 0));
  if (!state.kitchen || !state.data.kitchens.includes(state.kitchen)) state.kitchen = state.data.kitchens[0];
  renderAll();
}

function renderAll() {
  renderClock();
  renderKitchenSelect();
  renderKitchenList();
  renderDispatch();
  renderNgos();
  renderHistory();
  renderCounts();
}

// ---------- shell: roles, tabs, clock ----------

function applyRole() {
  $$(".roles__btn").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.role === state.role)));
  const coordinator = state.role === "coordinator";
  $("[data-coordinator-only]").hidden = !coordinator;
  $("#view-kitchen").hidden = coordinator;
  $$(".tab").forEach((tab) => {
    const on = tab.dataset.view === state.view;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
  });
  ["dispatch", "ngos", "history"].forEach((v) => ($(`#view-${v}`).hidden = !coordinator || state.view !== v));
  localStorage.setItem("fb.role", state.role);
  localStorage.setItem("fb.view", state.view);
}

function renderClock() {
  const d = now();
  $("[data-clock]").innerHTML = `<span class="clock__date">${d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} · </span>${pad(d.getHours())}:${pad(d.getMinutes())}`;
  $$("[data-left]").forEach((el) => {
    const min = minutesUntil(el.dataset.left);
    el.textContent = el.hasAttribute("data-short") ? fmtShort(min) : fmtLeft(min);
  });
}

function renderCounts() {
  const waiting = state.data.foods.filter((f) => f.status === "ready" || f.status === "awaiting_approval").length;
  $('[data-count="dispatch"]').textContent = waiting || "";
  $('[data-count="ngos"]').textContent = `${state.data.summary.ngos_available}/${state.data.summary.ngos_total}`;
}

// ---------- kitchen ----------

function buildKitchen() {
  const view = $("#view-kitchen");
  view.innerHTML = `
    <div class="view__head">
      <div>
        <h1 id="kitchen-title">Log leftover food</h1>
        <p class="lead">Log what is left as soon as service ends. The coordinator matches each batch to a nearby NGO that can collect it before its safe-until time.</p>
      </div>
      <button type="button" class="btn btn--secondary" data-kitchen-toggle aria-expanded="false" aria-controls="kitchen-form-card">Add a kitchen</button>
    </div>
    <div class="card" id="kitchen-form-card" style="margin-bottom:24px" hidden>
      <form class="form" data-kitchen-form novalidate>
        <div class="card__head" style="margin:0"><h2>New kitchen</h2></div>
        <div class="field">
          <label for="k-name">Name</label>
          <input class="input" id="k-name" name="kitchen_name" autocomplete="off" maxlength="60" placeholder="South Campus Canteen" aria-describedby="k-name-hint k-name-err">
          <p class="field__hint" id="k-name-hint">The cafeteria, mess or hostel kitchen as staff call it.</p>
          <p class="field__error" id="k-name-err"></p>
        </div>
        <div class="btn-row">
          <button class="btn btn--primary" type="submit">Add kitchen</button>
          <button class="btn btn--secondary" type="button" data-kitchen-cancel>Cancel</button>
        </div>
        <p class="form__status" role="status" data-kitchen-status></p>
      </form>
    </div>
    <div class="grid">
      <div class="span-5 card">
        <form class="form" data-food-form novalidate>
          <div class="field">
            <label for="f-kitchen">Kitchen</label>
            <select class="select" id="f-kitchen" name="location"></select>
          </div>
          <div class="field">
            <label for="f-name">Dish</label>
            <input class="input" id="f-name" name="food_name" autocomplete="off" placeholder="Veg biryani" aria-describedby="f-name-err">
            <p class="field__error" id="f-name-err"></p>
          </div>
          <fieldset class="chips" aria-describedby="f-cat-err">
            <legend>Type of food</legend>
            ${state.data.categories.map((c) => `<label class="chip"><input type="radio" name="category" value="${esc(c)}"><span>${esc(catLabel(c))}</span></label>`).join("")}
            <p class="field__error" id="f-cat-err" style="flex-basis:100%"></p>
          </fieldset>
          <div class="row-2">
            <div class="field">
              <label for="f-qty">Portions</label>
              <input class="input mono" id="f-qty" name="total_quantity" type="number" min="1" step="1" inputmode="numeric" placeholder="40" aria-describedby="f-qty-hint f-qty-err">
              <p class="field__hint" id="f-qty-hint">One portion feeds one person.</p>
              <p class="field__error" id="f-qty-err"></p>
            </div>
            <div class="field">
              <label for="f-safe">Safe to eat until</label>
              <input class="input mono" id="f-safe" name="safe_until" type="datetime-local" aria-describedby="f-safe-err">
              <div class="quick" aria-label="Quick times">
                ${[1, 2, 4, 6].map((h) => `<button type="button" data-plus="${h}" aria-label="${h} hours from now">+${h} h</button>`).join("")}
              </div>
              <p class="field__error" id="f-safe-err"></p>
            </div>
          </div>
          <label class="check">
            <input type="checkbox" name="donation_approved" checked>
            <span><b>Safety check done</b><small>Covered, kept hot or cold, nothing past its use-by date. Unchecked batches wait for the coordinator to approve them.</small></span>
          </label>
          <button class="btn btn--primary btn--block" type="submit">Log surplus food</button>
          <p class="form__status" role="status" data-form-status></p>
        </form>
      </div>
      <div class="span-7">
        <div data-k-impact></div>
        <div class="card">
          <div class="card__head">
            <h2>Batches from <span data-k-name></span></h2>
            <p>Last 24 hours</p>
          </div>
          <ul class="batches" data-k-list></ul>
        </div>
      </div>
    </div>`;

  const select = $("#f-kitchen");
  renderKitchenSelect();
  select.addEventListener("change", () => {
    state.kitchen = select.value;
    localStorage.setItem("fb.kitchen", state.kitchen);
    renderKitchenList();
  });

  const toggle = $("[data-kitchen-toggle]");
  const card = $("#kitchen-form-card");
  const setOpen = (open) => {
    card.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    if (open) $("#k-name").focus();
  };
  toggle.addEventListener("click", () => setOpen(card.hidden));
  $("[data-kitchen-cancel]").addEventListener("click", () => setOpen(false));

  $("[data-kitchen-form]").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const status = $("[data-kitchen-status]");
    const name = form.kitchen_name.value.trim().replace(/\s+/g, " ");
    let nameMsg = "";
    if (!name) nameMsg = "Write the kitchen's name.";
    else if (state.data.kitchens.some((k) => k.toLowerCase() === name.toLowerCase())) nameMsg = `${name} is already on the list.`;
    setError(form.kitchen_name, $("#k-name-err"), nameMsg);
    if (nameMsg) {
      status.dataset.tone = "bad";
      status.textContent = "Some fields need fixing.";
      form.kitchen_name.focus();
      return;
    }
    try {
      const saved = await api("/api/kitchens", { kitchen_name: name });
      status.dataset.tone = "good";
      status.textContent = "";
      form.reset();
      setOpen(false);
      state.kitchen = saved.kitchen_name;
      localStorage.setItem("fb.kitchen", state.kitchen);
      toast(`Added ${saved.kitchen_name}. You're logging food for it now.`);
      await load();
    } catch (err) {
      status.dataset.tone = "bad";
      status.textContent = `Not added: ${err.message}`;
    }
  });

  view.addEventListener("click", (e) => {
    const plus = e.target.closest("[data-plus]");
    if (!plus) return;
    const d = now();
    d.setMinutes(d.getMinutes() + Number(plus.dataset.plus) * 60);
    $("#f-safe").value = toLocalInput(d);
  });

  $("[data-food-form]").addEventListener("submit", submitFood);
}

function renderKitchenSelect() {
  const select = $("#f-kitchen");
  if (!select) return;
  select.innerHTML = state.data.kitchens.map((k) => `<option${k === state.kitchen ? " selected" : ""}>${esc(k)}</option>`).join("");
}

function setError(input, errEl, message) {
  if (input) input.setAttribute("aria-invalid", message ? "true" : "false");
  errEl.textContent = message || "";
}

async function submitFood(e) {
  e.preventDefault();
  const form = e.currentTarget;
  const status = $("[data-form-status]", form);
  const data = Object.fromEntries(new FormData(form));
  const errors = [];

  const name = $("#f-name");
  const qty = $("#f-qty");
  const safe = $("#f-safe");
  const nameMsg = data.food_name.trim() ? "" : "Write the dish name, for example Dal and rice.";
  const catMsg = data.category ? "" : "Pick the type of food so it only goes to NGOs that take it.";
  const qtyMsg = Number(data.total_quantity) > 0 ? "" : "Write how many portions are left, as a number.";
  let safeMsg = "";
  if (!data.safe_until) safeMsg = "Pick the time it stops being safe to eat.";
  else if (new Date(data.safe_until) <= now()) safeMsg = "Pick a time later than now.";

  setError(name, $("#f-name-err"), nameMsg);
  setError(null, $("#f-cat-err"), catMsg);
  setError(qty, $("#f-qty-err"), qtyMsg);
  setError(safe, $("#f-safe-err"), safeMsg);
  if (nameMsg) errors.push(name);
  if (catMsg) errors.push($('input[name="category"]', form));
  if (qtyMsg) errors.push(qty);
  if (safeMsg) errors.push(safe);

  if (errors.length) {
    status.dataset.tone = "bad";
    status.textContent = `${plural(errors.length, "field")} need${errors.length === 1 ? "s" : ""} fixing.`;
    errors[0].focus();
    return;
  }

  status.dataset.tone = "";
  const slow = setTimeout(() => (status.textContent = "Sending"), 300);
  try {
    const saved = await api("/api/foods", {
      ...data,
      location: state.kitchen,
      donation_approved: form.donation_approved.checked,
    });
    clearTimeout(slow);
    status.dataset.tone = "good";
    status.textContent = saved.donation_approved
      ? `Logged ${plural(saved.total_quantity, "portion")} of ${saved.food_name} as ${saved.food_id}. The coordinator can match it now.`
      : `Logged ${saved.food_name} as ${saved.food_id}. It waits for the coordinator's safety approval.`;
    form.food_name.value = "";
    form.total_quantity.value = "";
    form.safe_until.value = "";
    $$('input[name="category"]', form).forEach((r) => (r.checked = false));
    await load();
  } catch (err) {
    clearTimeout(slow);
    status.dataset.tone = "bad";
    status.textContent = `Not logged: ${err.message}`;
  }
}

function batchStatus(food) {
  const left = minutesUntil(food.safe_until);
  if (food.status === "distributed") return `<span class="pill pill--good">All sent to NGOs</span>`;
  if (food.status === "expired") {
    return food.allocated_quantity
      ? `<span class="pill pill--critical">Expired · ${num(food.remaining_quantity)} lost</span>`
      : `<span class="pill pill--critical">Expired · not collected</span>`;
  }
  if (food.status === "awaiting_approval") return `<span class="pill pill--warning">Needs safety approval</span>`;
  const tone = timeTone(left) === "idle" ? "idle" : timeTone(left);
  return `<span class="pill pill--${tone}">Waiting for a match · <span data-left="${esc(food.safe_until)}">${fmtLeft(left)}</span> left</span>`;
}

function renderKitchenList() {
  if (!$("[data-k-list]")) return;
  const { foods, allocations } = state.data;
  $("[data-k-name]").textContent = state.kitchen;
  const dayAgo = now().getTime() - 86400000;
  const mine = foods
    .filter((f) => f.location === state.kitchen)
    .filter((f) => f.status === "ready" || f.status === "awaiting_approval" || parseLocal(f.safe_until).getTime() >= dayAgo)
    .sort((a, b) => parseLocal(b.safe_until) - parseLocal(a.safe_until));

  const list = $("[data-k-list]");
  if (!mine.length) {
    list.innerHTML = `<li><div class="empty" style="grid-column:1/-1"><b>Nothing logged in the last 24 hours</b>Log leftovers with the form and they will show up here.</div></li>`;
  } else {
    list.innerHTML = mine
      .map((f) => {
        const sent = allocations.filter((a) => a.food_id === f.food_id);
        const to = sent.length
          ? `<p class="batches__to">Sent to ${sent.map((a) => `<b>${esc(ngoName(a.ngo_id))}</b> <span class="mono">${num(a.quantity_allocated)}</span>`).join(" · ")}</p>`
          : "";
        return `<li>
          <div>
            <p class="batches__name">${esc(f.food_name)}</p>
            <p class="batches__meta"><span class="mono">${num(f.total_quantity)}</span> portions · ${esc(catLabel(f.category))} · safe until ${esc(fmtDay(f.safe_until).replace(/^Today /, ""))} · <span class="mono">${esc(f.food_id)}</span></p>
          </div>
          <div>${batchStatus(f)}</div>
          ${to}
        </li>`;
      })
      .join("");
  }

  const weekAgo = now().getTime() - 7 * 86400000;
  const myIds = new Set(foods.filter((f) => f.location === state.kitchen).map((f) => f.food_id));
  const reached = allocations
    .filter((a) => myIds.has(a.food_id) && parseLocal(a.allocation_time).getTime() >= weekAgo)
    .reduce((s, a) => s + a.quantity_allocated, 0);
  $("[data-k-impact]").innerHTML = reached
    ? `<p class="impact"><b>${num(reached)}</b> portions from ${esc(state.kitchen)} reached NGOs in the last 7 days.</p>`
    : "";
}

// ---------- coordinator: dispatch ----------

function buildDispatch() {
  $("#view-dispatch").innerHTML = `
    <div class="view__head">
      <div>
        <h1>Surplus food waiting for pickup</h1>
        <p class="lead">Batches closest to their safe-until time come first. Pick one to see which NGOs can reach it in time, then dispatch.</p>
      </div>
    </div>
    <dl class="stats" data-stats></dl>
    <div class="grid">
      <div class="span-7">
        <div class="queue" data-queue></div>
        <div data-missed></div>
      </div>
      <div class="span-5 panel" data-panel aria-live="polite"></div>
    </div>`;

  $("#view-dispatch").addEventListener("click", async (e) => {
    const item = e.target.closest("[data-food]");
    if (item) return selectFood(item.dataset.food);
    if (e.target.closest("[data-approve]")) return approve(state.selected);
    if (e.target.closest("[data-dispatch]")) return doDispatch(state.selected);
    if (e.target.closest("[data-next]")) {
      state.dispatched = null;
      state.selected = null;
      renderDispatch();
    }
  });
}

function queueFoods() {
  return state.data.foods
    .filter((f) => f.status === "ready" || f.status === "awaiting_approval")
    .sort((a, b) => parseLocal(a.safe_until) - parseLocal(b.safe_until));
}

function renderDispatch() {
  if (!$("[data-queue]")) return;
  const s = state.data.summary;
  $("[data-stats]").innerHTML = `
    <div class="stat"><dt>Portions waiting</dt><dd>${num(s.waiting)}</dd></div>
    <div class="stat${s.urgent ? " stat--critical" : ""}"><dt>Batches under 2 hours</dt><dd>${s.urgent}</dd></div>
    <div class="stat"><dt>Portions rescued, 7 days</dt><dd>${num(s.rescued_week)}</dd></div>
    <div class="stat"><dt>Portions lost, 7 days</dt><dd>${num(s.lost_week)}</dd></div>`;

  const queue = queueFoods();
  if (!state.dispatched && (!state.selected || !queue.some((f) => f.food_id === state.selected))) {
    state.selected = queue[0]?.food_id || null;
    state.preview = null;
  }

  $("[data-queue]").innerHTML = queue.length
    ? queue
        .map((f) => {
          const left = minutesUntil(f.safe_until);
          const tone = timeTone(left);
          let side;
          if (f.status === "awaiting_approval") side = `<span class="pill pill--warning">Needs safety approval</span>`;
          else if (f.eligible_count === 0) side = `<span class="pill pill--critical">No NGO can reach it</span>`;
          else side = `<span class="pill pill--idle">${plural(f.eligible_count, "NGO")} can take it</span>`;
          const partial = f.allocated_quantity ? ` of ${num(f.total_quantity)}` : "";
          return `<button type="button" class="qitem" data-food="${esc(f.food_id)}" aria-current="${f.food_id === state.selected}">
            <span class="qitem__time${tone === "idle" ? "" : ` qitem__time--${tone}`}">
              <b data-left="${esc(f.safe_until)}" data-short>${fmtShort(left)}</b>
              <span>left · until ${esc(f.safe_until.slice(11))}</span>
            </span>
            <span>
              <span class="qitem__name">${esc(f.food_name)}</span>
              <span class="qitem__meta" style="display:block">${esc(f.location)} · ${esc(catLabel(f.category))} · <span class="mono">${esc(f.food_id)}</span></span>
            </span>
            <span class="qitem__side">
              <span class="qitem__qty">${num(f.remaining_quantity)}${partial} portions</span>
              ${side}
            </span>
          </button>`;
        })
        .join("")
    : `<div class="empty"><b>Nothing waiting for pickup</b>Every batch the kitchens logged has been matched to an NGO.</div>`;

  const weekAgo = now().getTime() - 7 * 86400000;
  const missed = state.data.foods
    .filter((f) => f.status === "expired" && parseLocal(f.safe_until).getTime() >= weekAgo)
    .sort((a, b) => parseLocal(b.safe_until) - parseLocal(a.safe_until));
  $("[data-missed]").innerHTML = missed.length
    ? `<details class="more">
        <summary>Expired before pickup, last 7 days (${missed.length})</summary>
        <ul class="excluded">${missed
          .map((f) => `<li><span>${esc(f.food_name)} · ${esc(f.location)}</span><span><span class="mono">${num(f.remaining_quantity)}</span> portions lost · ${esc(fmtDay(f.safe_until))}</span></li>`)
          .join("")}</ul>
      </details>`
    : "";

  renderPanel();
}

async function selectFood(id) {
  state.selected = id;
  state.dispatched = null;
  state.preview = null;
  $$(".qitem").forEach((q) => q.setAttribute("aria-current", String(q.dataset.food === id)));
  renderPanel();
  if (window.matchMedia("(max-width: 960px)").matches) $("[data-panel]").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function renderPanel() {
  const panel = $("[data-panel]");
  if (!panel) return;

  if (state.dispatched) return renderDispatched(panel);

  const food = state.selected && foodById(state.selected);
  if (!food) {
    panel.innerHTML = `<div class="card"><h2>Match a batch to NGOs</h2><p class="muted" style="margin-top:8px">When kitchens log leftovers they show up on the left. FoodBridge ranks the NGOs that can reach each batch in time and splits the portions between them.</p></div>`;
    return;
  }

  if (!state.preview || state.preview.food_id !== food.food_id) {
    panel.innerHTML = `<div class="card"><h2>${esc(food.food_name)}</h2><p class="muted" style="margin-top:8px">Ranking NGOs…</p></div>`;
    try {
      const preview = await api(`/api/foods/${food.food_id}/preview`, {});
      if (state.selected !== food.food_id) return;
      state.preview = preview;
    } catch (err) {
      panel.innerHTML = `<div class="card"><h2>${esc(food.food_name)}</h2><p class="notice notice--critical">${esc(err.message)}</p></div>`;
      return;
    }
  }

  const p = state.preview;
  const left = minutesUntil(food.safe_until);
  const matched = p.plan.filter((n) => n.quantity > 0).length;
  const total = food.remaining_quantity;
  const w = state.data.weights;

  const planHtml = p.plan.length
    ? `<ol class="plan">${p.plan
        .map((n, i) => {
          const parts = n.parts;
          const tipText = `Urgency ${parts.urgency} + need ${parts.demand} + closeness ${parts.distance} = ${n.priority_score}`;
          return `<li${n.quantity ? "" : " data-zero"}>
            <span class="plan__rank">${i + 1}</span>
            <div>
              <p class="plan__name">${esc(n.ngo_name)}</p>
              <div class="score">
                <span class="score__bar" role="img" aria-label="Priority ${n.priority_score}: ${tipText}">
                  <i class="seg-u" style="width:${parts.urgency}%" data-tip="Urgency ${parts.urgency}"></i>
                  <i class="seg-n" style="width:${parts.demand}%" data-tip="Unmet need ${parts.demand}"></i>
                  <i class="seg-c" style="width:${parts.distance}%" data-tip="Closeness ${parts.distance}"></i>
                </span>
                <span class="score__val">${n.priority_score}</span>
              </div>
              <p class="plan__sub">${num(n.distance_km)} km · ${num(n.travel_minutes)} min away · arrives ${esc(n.arrival)} · still needs ${num(n.remaining_demand)}</p>
            </div>
            <p class="plan__qty">${n.quantity ? num(n.quantity) : "0"}<small>${n.quantity ? "portions" : "none left"}</small></p>
          </li>`;
        })
        .join("")}</ol>`
    : `<div class="empty"><b>No NGO can take this batch right now</b>See the reasons below.</div>`;

  let summary;
  if (!p.approved) summary = "";
  else if (p.allocated === 0) summary = `<p class="summary-line">None of the ${plural(total, "portion")} can be matched.</p>`;
  else if (p.remaining > 0)
    summary = `<p class="summary-line"><b>${num(p.allocated)} of ${num(total)}</b> portions matched to ${plural(matched, "NGO")}. ${num(p.remaining)} have no taker yet.</p>`;
  else summary = `<p class="summary-line">All <b>${num(total)}</b> portions matched to ${plural(matched, "NGO")}.</p>`;

  const reasons = p.approved && p.remaining > 0 && p.reasons.length
    ? `<ul class="reasons">${p.reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`
    : "";

  const excluded = p.excluded.length
    ? `<details class="more">
        <summary>${plural(p.excluded.length, "NGO")} can't take this batch</summary>
        <ul class="excluded">${p.excluded.map((x) => `<li><span>${esc(x.ngo_name)}</span><span>${esc(x.reason)}</span></li>`).join("")}</ul>
      </details>`
    : "";

  const canDispatch = p.approved && p.allocated > 0;

  panel.innerHTML = `<div class="card">
    <h2>${esc(food.food_name)}</h2>
    <p class="panel__meta">
      <span><span class="mono">${num(total)}</span> portions</span>
      <span>${esc(food.location)}</span>
      <span>${esc(catLabel(food.category))}</span>
      <span>Safe until ${esc(food.safe_until.slice(11))} (<span data-left="${esc(food.safe_until)}">${fmtLeft(left)}</span> left)</span>
    </p>
    ${p.approved ? "" : `<div class="notice notice--warning"><span class="notice__glyph" aria-hidden="true">!</span><span><b>Safety check not confirmed.</b> Approve it once the kitchen confirms the food is safe to donate.</span></div>`}
    <div class="panel__section">
      <div class="card__head" style="margin-bottom:8px">
        <h3>Ranked NGOs</h3>
        <div class="legend" aria-label="Priority score parts">
          <span><i class="seg-u"></i>Urgency ${Math.round(w.urgency * 100)}%</span>
          <span><i class="seg-n"></i>Unmet need ${Math.round(w.demand * 100)}%</span>
          <span><i class="seg-c"></i>Closeness ${Math.round(w.distance * 100)}%</span>
        </div>
      </div>
      ${planHtml}
      ${summary}
      ${reasons}
      ${excluded}
    </div>
    <div class="panel__actions">
      ${p.approved
        ? `<button type="button" class="btn btn--primary btn--block" data-dispatch${canDispatch ? "" : " disabled"}>Dispatch ${plural(p.allocated, "portion")}</button>
           <p>Saves the allocation and lowers each NGO's remaining need and storage.</p>`
        : `<button type="button" class="btn btn--primary btn--block" data-approve>Approve for donation</button>`}
    </div>
  </div>`;
}

function renderDispatched(panel) {
  const { food, result } = state.dispatched;
  const rows = result.allocations
    .map((a) => `<li><span>${esc(ngoName(a.ngo_id))} <span class="mono muted">${esc(a.allocation_id)}</span></span><span class="mono">${num(a.quantity_allocated)}</span></li>`)
    .join("");
  const total = result.allocations.reduce((s, a) => s + a.quantity_allocated, 0);
  panel.innerHTML = `<div class="card">
    <h2>${esc(food.food_name)}</h2>
    <div class="notice notice--good"><span class="notice__glyph" aria-hidden="true">✓</span><span><b>Dispatched ${plural(total, "portion")}</b> to ${plural(result.allocations.length, "NGO")}.${result.remaining > 0 ? ` ${num(result.remaining)} still waiting for a taker.` : ""}</span></div>
    <div class="panel__section">
      <h3>Saved allocations</h3>
      <ul class="excluded">${rows}</ul>
    </div>
    <div class="panel__actions">
      <button type="button" class="btn btn--secondary btn--block" data-next>Match the next batch</button>
    </div>
  </div>`;
}

async function approve(id) {
  try {
    await api(`/api/foods/${id}/approval`, { approved: true });
    state.preview = null;
    toast("Approved for donation.");
    await load();
  } catch (err) {
    toast(err.message);
  }
}

async function doDispatch(id) {
  const btn = $("[data-dispatch]");
  if (btn) btn.disabled = true;
  const food = { ...foodById(id) };
  try {
    const result = await api(`/api/foods/${id}/dispatch`, {});
    state.dispatched = { food, result };
    state.preview = null;
    toast(`Dispatched ${food.food_name} to ${plural(result.allocations.length, "NGO")}.`);
    await load();
  } catch (err) {
    toast(err.message);
    if (btn) btn.disabled = false;
  }
}

// ---------- coordinator: NGOs ----------

function buildNgos() {
  const view = $("#view-ngos");
  view.innerHTML = `
    <div class="view__head">
      <div>
        <h1>Partner NGOs</h1>
        <p class="lead">What each NGO takes, how much it still needs today and how far away it is. Turn pickups off when an NGO can't collect.</p>
      </div>
      <button type="button" class="btn btn--secondary" data-ngo-toggle aria-expanded="false" aria-controls="ngo-form-card">Add an NGO</button>
    </div>
    <div class="card" id="ngo-form-card" style="margin-bottom:24px" hidden>
      <form class="form" data-ngo-form novalidate>
        <div class="card__head" style="margin:0"><h2>New NGO</h2></div>
        <div class="field">
          <label for="n-name">Name</label>
          <input class="input" id="n-name" name="ngo_name" autocomplete="organization" aria-describedby="n-name-err">
          <p class="field__error" id="n-name-err"></p>
        </div>
        <fieldset class="chips" aria-describedby="n-cat-err">
          <legend>Food they take</legend>
          ${state.data.categories.map((c) => `<label class="chip"><input type="checkbox" name="accepted_categories" value="${esc(c)}"><span>${esc(catLabel(c))}</span></label>`).join("")}
          <p class="field__error" id="n-cat-err" style="flex-basis:100%"></p>
        </fieldset>
        <div class="row-3">
          <div class="field"><label for="n-need">Portions needed today</label><input class="input mono" id="n-need" name="required_quantity" type="number" min="1" inputmode="numeric"></div>
          <div class="field"><label for="n-cap">Storage, portions</label><input class="input mono" id="n-cap" name="capacity" type="number" min="1" inputmode="numeric"></div>
          <div class="field"><label for="n-urg">Urgency, 0 to 100</label><input class="input mono" id="n-urg" name="urgency" type="number" min="0" max="100" inputmode="numeric"></div>
          <div class="field"><label for="n-km">Distance, km</label><input class="input mono" id="n-km" name="distance_km" type="number" min="0" step="0.1" inputmode="decimal"></div>
          <div class="field"><label for="n-min">Travel time, min</label><input class="input mono" id="n-min" name="travel_minutes" type="number" min="0" inputmode="numeric"></div>
        </div>
        <p class="field__error" id="n-num-err"></p>
        <label class="check"><input type="checkbox" name="available" checked><span><b>Taking pickups today</b></span></label>
        <div class="btn-row">
          <button class="btn btn--primary" type="submit">Add NGO</button>
          <button class="btn btn--secondary" type="button" data-ngo-cancel>Cancel</button>
        </div>
        <p class="form__status" role="status" data-ngo-status></p>
      </form>
    </div>
    <div class="table-wrap" data-ngo-table></div>`;

  const toggle = $("[data-ngo-toggle]");
  const card = $("#ngo-form-card");
  const setOpen = (open) => {
    card.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    if (open) $("#n-name").focus();
  };
  toggle.addEventListener("click", () => setOpen(card.hidden));
  $("[data-ngo-cancel]").addEventListener("click", () => setOpen(false));

  $("[data-ngo-form]").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const status = $("[data-ngo-status]");
    const cats = $$('input[name="accepted_categories"]:checked', form).map((i) => i.value);
    const nameMsg = form.ngo_name.value.trim() ? "" : "Write the NGO's name.";
    const catMsg = cats.length ? "" : "Pick at least one kind of food they take.";
    const numbers = ["required_quantity", "capacity", "urgency", "distance_km", "travel_minutes"];
    const numMsg = numbers.every((n) => form[n].value !== "") ? "" : "Fill in all five numbers.";
    setError(form.ngo_name, $("#n-name-err"), nameMsg);
    setError(null, $("#n-cat-err"), catMsg);
    $("#n-num-err").textContent = numMsg;
    numbers.forEach((n) => form[n].setAttribute("aria-invalid", String(form[n].value === "")));
    const firstBad = nameMsg ? form.ngo_name : catMsg ? $('input[name="accepted_categories"]', form) : numMsg ? numbers.map((n) => form[n]).find((i) => !i.value) : null;
    if (firstBad) {
      status.dataset.tone = "bad";
      status.textContent = "Some fields need fixing.";
      firstBad.focus();
      return;
    }
    try {
      const body = Object.fromEntries(numbers.map((n) => [n, form[n].value]));
      const saved = await api("/api/ngos", {
        ...body,
        ngo_name: form.ngo_name.value,
        accepted_categories: cats,
        available: form.available.checked,
      });
      status.dataset.tone = "good";
      status.textContent = "";
      form.reset();
      setOpen(false);
      toast(`Added ${saved.ngo_name} as ${saved.ngo_id}.`);
      await load();
    } catch (err) {
      status.dataset.tone = "bad";
      status.textContent = `Not added: ${err.message}`;
    }
  });

  view.addEventListener("change", async (e) => {
    const sw = e.target.closest("[data-avail]");
    if (!sw) return;
    try {
      await api(`/api/ngos/${sw.dataset.avail}/availability`, { available: sw.checked });
      toast(`${ngoName(sw.dataset.avail)} ${sw.checked ? "is taking pickups" : "is paused for today"}.`);
      state.preview = null;
      await load();
    } catch (err) {
      sw.checked = !sw.checked;
      toast(err.message);
    }
  });
}

function renderNgos() {
  const wrap = $("[data-ngo-table]");
  if (!wrap) return;
  const ngos = [...state.data.ngos].sort((a, b) => (b.priority_score ?? 0) - (a.priority_score ?? 0) || a.ngo_id.localeCompare(b.ngo_id));
  wrap.innerHTML = `<table>
    <thead><tr>
      <th scope="col">NGO</th><th scope="col">Takes</th><th scope="col">Need today</th>
      <th scope="col" class="num">Storage left</th><th scope="col" class="num">Urgency</th>
      <th scope="col" class="num">Distance</th><th scope="col" class="num">Priority</th><th scope="col">Pickups</th>
    </tr></thead>
    <tbody>${ngos
      .map((n) => {
        const pct = n.required_quantity ? Math.round((n.remaining_demand / n.required_quantity) * 100) : 0;
        return `<tr>
          <td class="cell-name"><b>${esc(n.ngo_name)}</b><span class="mono">${esc(n.ngo_id)}</span></td>
          <td><div class="tags">${n.categories.map((c) => `<span class="tag">${esc(catLabel(c))}</span>`).join("")}</div></td>
          <td><div class="meter" role="img" aria-label="${num(n.remaining_demand)} of ${num(n.required_quantity)} portions still needed">
            <div class="meter__track"><div class="meter__fill" style="width:${pct}%"></div></div>
            <p class="meter__label">${num(n.remaining_demand)} of ${num(n.required_quantity)} left</p>
          </div></td>
          <td class="num mono">${num(n.remaining_capacity)} / ${num(n.capacity)}</td>
          <td class="num mono">${num(n.urgency)}</td>
          <td class="num mono">${num(n.distance_km)} km · ${num(n.travel_minutes)} min</td>
          <td class="num mono">${n.priority_score ?? "—"}</td>
          <td><label class="switch"><input type="checkbox" data-avail="${esc(n.ngo_id)}"${n.available ? " checked" : ""}><span class="switch__track"></span><span>${n.available ? "On" : "Paused"}</span><span class="sr-only" style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)"> pickups for ${esc(n.ngo_name)}</span></label></td>
        </tr>`;
      })
      .join("")}</tbody></table>`;
}

// ---------- coordinator: history ----------

function buildHistory() {
  $("#view-history").innerHTML = `
    <div class="view__head">
      <div>
        <h1>Allocation history</h1>
        <p class="lead">Every dispatch FoodBridge has saved, newest first, with where the food came from and where it went.</p>
      </div>
    </div>
    <div class="grid" style="margin-bottom:24px">
      <div class="span-7 card"><div class="card__head"><h2>Portions received per NGO</h2><p>Last 7 days</p></div><ul class="bars" data-bars-ngo></ul></div>
      <div class="span-5 card"><div class="card__head"><h2>Portions given per kitchen</h2><p>Last 7 days</p></div><ul class="bars" data-bars-kitchen></ul></div>
    </div>
    <div class="table-wrap" data-history-table></div>`;
}

function barList(entries) {
  if (!entries.length) return `<li><div class="empty" style="grid-column:1/-1">No dispatches in the last 7 days.</div></li>`;
  const max = Math.max(...entries.map((e) => e[1]));
  return entries
    .map(([label, value]) => `<li><span class="bars__name" title="${esc(label)}">${esc(label)}</span>
      <span class="bars__row"><span class="bars__fill" style="width:${(value / max) * 82}%" data-tip="${esc(label)}: ${num(value)} portions"></span><span class="bars__val">${num(value)}</span></span></li>`)
    .join("");
}

function renderHistory() {
  const table = $("[data-history-table]");
  if (!table) return;
  const { allocations } = state.data;
  const weekAgo = now().getTime() - 7 * 86400000;
  const recent = allocations.filter((a) => parseLocal(a.allocation_time).getTime() >= weekAgo);

  const byNgo = {};
  const byKitchen = {};
  for (const a of recent) {
    byNgo[ngoName(a.ngo_id)] = (byNgo[ngoName(a.ngo_id)] || 0) + a.quantity_allocated;
    const k = foodById(a.food_id)?.location || "Unknown";
    byKitchen[k] = (byKitchen[k] || 0) + a.quantity_allocated;
  }
  const sorted = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]);
  $("[data-bars-ngo]").innerHTML = barList(sorted(byNgo));
  $("[data-bars-kitchen]").innerHTML = barList(sorted(byKitchen));

  const rows = [...allocations].sort((a, b) => parseLocal(b.allocation_time) - parseLocal(a.allocation_time) || b.allocation_id.localeCompare(a.allocation_id));
  table.innerHTML = rows.length
    ? `<table>
      <thead><tr><th scope="col">When</th><th scope="col">Food</th><th scope="col">NGO</th><th scope="col" class="num">Portions</th><th scope="col" class="num">Priority</th><th scope="col">ID</th></tr></thead>
      <tbody>${rows
        .map((a) => {
          const f = foodById(a.food_id);
          return `<tr>
            <td class="mono" style="white-space:nowrap">${esc(fmtDay(a.allocation_time))}</td>
            <td class="cell-name"><b>${esc(f?.food_name || a.food_id)}</b><span>${esc(f?.location || "")}</span></td>
            <td>${esc(ngoName(a.ngo_id))}</td>
            <td class="num mono">${num(a.quantity_allocated)}</td>
            <td class="num mono">${a.priority_score}</td>
            <td class="mono muted">${esc(a.allocation_id)}</td>
          </tr>`;
        })
        .join("")}</tbody></table>`
    : `<div class="empty" style="margin:16px"><b>No allocations yet</b>Dispatch a batch and it will appear here.</div>`;
}

// ---------- tooltip ----------

function initTooltip() {
  const tip = $("[data-tooltip]");
  document.addEventListener("pointermove", (e) => {
    const target = e.target.closest?.("[data-tip]");
    if (!target) return (tip.hidden = true);
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    const x = Math.min(e.clientX + 12, window.innerWidth - tip.offsetWidth - 8);
    tip.style.left = `${x}px`;
    tip.style.top = `${e.clientY - tip.offsetHeight - 10}px`;
  });
}

// ---------- init ----------

function initShell() {
  $$(".roles__btn").forEach((b) =>
    b.addEventListener("click", () => {
      state.role = b.dataset.role;
      applyRole();
    }),
  );

  const tabs = $$(".tab");
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => {
      state.view = tab.dataset.view;
      applyRole();
    });
    tab.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      state.view = next.dataset.view;
      applyRole();
      next.focus();
    });
  });

  $("[data-home]").addEventListener("click", (e) => {
    e.preventDefault();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  let armed = null;
  $("[data-reset]").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!armed) {
      btn.textContent = "Click again to replace all data";
      armed = setTimeout(() => {
        armed = null;
        btn.textContent = "Reset demo data";
      }, 4000);
      return;
    }
    clearTimeout(armed);
    armed = null;
    btn.textContent = "Reset demo data";
    try {
      await api("/api/demo/reset", {});
      state.selected = null;
      state.preview = null;
      state.dispatched = null;
      toast("Demo data reset.");
      await load();
    } catch (err) {
      toast(err.message);
    }
  });
}

async function init() {
  // ?role=coordinator&view=ngos opens a view directly (handy for links and screenshots)
  const params = new URLSearchParams(location.search);
  if (["kitchen", "coordinator"].includes(params.get("role"))) state.role = params.get("role");
  if (["dispatch", "ngos", "history"].includes(params.get("view"))) state.view = params.get("view");
  initShell();
  initTooltip();
  try {
    state.data = await api("/api/state");
  } catch (err) {
    $("#view-kitchen").innerHTML = `<div class="empty" style="margin-top:48px"><b>Can't reach the FoodBridge server</b>Start it with <span class="mono">python3 web/server.py</span> and reload this page.</div>`;
    return;
  }
  state.clockOffset = parseLocal(state.data.now) - new Date(new Date().setSeconds(0, 0));
  if (!state.kitchen || !state.data.kitchens.includes(state.kitchen)) state.kitchen = state.data.kitchens[0];
  buildKitchen();
  buildDispatch();
  buildNgos();
  buildHistory();
  applyRole();
  renderAll();

  setInterval(renderClock, 15000);
  setInterval(() => load().catch(() => {}), 60000);
}

init();
