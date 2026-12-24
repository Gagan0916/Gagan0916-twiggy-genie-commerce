import {
  displayName,
  baseName,
  shot,
  eta,
  cheapest,
  distance,
  bySort,
  term,
  categories,
  results,
  queryTest,
  parseQuery,
  chooseCover,
} from "./catalog.js";
const $ = (id) => document.getElementById(id);
const one = (selector) => document.querySelector(selector);
const icon = (id) =>
  '<svg class="ico" aria-hidden="true"><use href="/static/icons.svg#' +
  id +
  '"></use></svg>';
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.outerHTML = icon(el.dataset.icon)));
function esc(v) {
  return String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
const money = (n) => "₹" + n.toLocaleString("en-IN");
let cityCenters;
// Private browsing or a blocked storage policy should never blank the page.
const transient = new Map();
const store = {
  getItem(k) {
    try {
      return sessionStorage.getItem(k) ?? transient.get(k);
    } catch {
      return transient.get(k);
    }
  },
  setItem(k, v) {
    transient.set(k, v);
    try {
      sessionStorage.setItem(k, v);
    } catch {
      /* valid in this tab until reload */
    }
  },
  removeItem(k) {
    transient.delete(k);
    try {
      sessionStorage.removeItem(k);
    } catch {
      /* storage disabled */
    }
  },
};
const diets = {
  nonveg: "All dishes",
  veg: "Vegetarian",
  eggetarian: "Vegetarian + eggs",
  jain: "Jain",
};
const allergens = {
  dairy: "Dairy",
  egg: "Egg",
  gluten: "Gluten",
  peanut: "Peanuts",
  shellfish: "Shellfish",
  soy: "Soy",
  tree_nut: "Tree nuts",
};
const stages = {
  PLACED: "Order placed",
  ACCEPTED: "Order accepted",
  PREPARING: "Preparing your food",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
const initialFilters = () => ({
  saved: false,
  veg: false,
  dish: "",
  rating: 0,
  near: 0,
  price: 0,
  time: 0,
  cuisine: "",
  sort: "Recommended",
});
const blank = () => ({
  profile: {
    city: "Bengaluru",
    diet: "nonveg",
    budget: 500,
    address: "",
    allergens: [],
  },
  guest: true,
  saved: [],
  orders: [],
  cart: { items: [], total: 0 },
});
let me = blank(),
  token = store.getItem("twiggy-session"),
  catalog = [],
  matches = [],
  filters = initialFilters(),
  current = "",
  currentId = "",
  pending = false,
  cartPreview = null,
  chat = [],
  busyChat = false,
  replyAudio = false,
  chatConfirm = false,
  menuQuery = "",
  menuFilters = new Set(),
  returnTo = "",
  draftOptions = {},
  loading = true;
let recognition, events, timer, initializing;
const Voice = window.SpeechRecognition || window.webkitSpeechRecognition;

function notify(msg) {
  clearTimeout(timer);
  const to = $("panel").open ? $("panel") : document.body;
  to.append($("notice"));
  $("notice").textContent = msg;
  $("notice").hidden = false;
  timer = setTimeout(() => ($("notice").hidden = true), 4500);
}
function session(t) {
  token = t;
  if (t) store.setItem("twiggy-session", t);
  else store.removeItem("twiggy-session");
}
async function api(path, body, method) {
  const headers = { "Content-Type": "application/json" };
  const publicRequest = [
    "capabilities",
    "recovery/request",
    "recovery/reset",
  ].includes(path);
  if (token && !publicRequest) headers.Authorization = "Bearer " + token;
  if (path === "guest/resume") headers["X-Twiggy-Resume"] = "1";
  const r = await fetch("/api/" + path, {
    signal:
      path !== "chat" && AbortSignal.timeout
        ? AbortSignal.timeout(
            path === "guest/resume" && !entry.hidden ? 5000 : 22000,
          )
        : undefined,
    headers,
    body: JSON.stringify(body),
    method: method || (body === undefined ? "GET" : "POST"),
  });
  if (!r.ok) {
    let msg = (await r.json().catch(() => ({}))).detail;
    if (r.status === 401 && !publicRequest && path !== "login" && token) {
      session(null);
      store.removeItem("browse-as-guest");
      store.removeItem("remember-guest");
      store.removeItem("checkout-id");
      me = blank();
      events?.abort();
      renderHeader();
      if ($("boot").hidden) location.reload();
    }
    if (Array.isArray(msg)) msg = msg[0]?.msg;
    throw Object.assign(
      new Error(msg || "Connection failed. Please try again."),
      { status: r.status },
    );
  }
  return path === "chat" ? r : r.json();
}
let features = {};
async function loadFeatures() {
  try {
    features = await api("capabilities");
    $("paymentInfo").textContent =
      features.checkout === "stripe_live"
        ? "Stripe charges real money."
        : "No real payment is collected.";
  } catch {
    // A slow or unavailable backend must not block the login screen.
  }
}
const tool = (name, body = {}) => api("tools/" + name, body);
async function ensureSession() {
  if (token) return;
  initializing ??= api("guest", me.profile)
    .then((r) => session(r.token))
    .finally(() => {
      initializing = null;
    });
  await initializing;
}
async function loadCatalog() {
  loading = true;
  try {
    const r = token
      ? await tool("search_restaurants")
      : await api("catalog?city=" + encodeURIComponent(me.profile.city));
    catalog = r.restaurants;
    loading = false;
    render();
  } catch (e) {
    $("grid").innerHTML = empty(
      "refresh-cw",
      "Unable to load menus",
      "Check your connection and retry.",
      "reload",
      "Try again",
    );
    throw e;
  }
}
async function sync() {
  if (token) me = await api("me");
  renderHeader();
}
async function start() {
  // Keep the active form visible until the home page can accept taps.
  const fromForm = ["login", "signup"].includes(document.body.dataset.entry);
  if (!fromForm) showHome();
  $("boot").hidden = false;
  try {
    try {
      await sync();
    } catch (err) {
      if (err.status !== 401) throw err;
      if (!hasDestination()) {
        showAuth();
        showAuthError(
          "Your session expired. Please log in or continue as guest.",
        );
        return;
      }
    }
    chat = (me.conversation || []).flatMap((turn) => [
      { user: true, text: turn.user },
      {
        text: turn.reply,
        tools: turn.steps.map((step) => ({ ...step, name: step.tool })),
        picks: turn.picks,
        checks: turn.checks,
      },
    ]);
    chatConfirm = !!me.pending;
    await loadCatalog();
    watchOrders();
    watchGroup();
    if (fromForm) showHome();
  } catch (err) {
    if (fromForm) showHome();
    $("grid").innerHTML = empty(
      "refresh-cw",
      "Menus couldn’t load",
      "The server may still be waking up. Check your connection and retry.",
      "reload",
      "Retry",
    );
    throw err;
  } finally {
    $("boot").hidden = true;
    arrowState();
  }
  if (sharedCode) await joinOrder();
  else if (
    location.hash === "#checkout-return" ||
    location.hash === "#checkout-cancel"
  ) {
    const cancelled = location.hash === "#checkout-cancel";
    history.replaceState(null, "", location.pathname + location.search);
    if (cancelled) {
      store.removeItem("checkout-id");
      showCart();
      notify("Checkout cancelled. You haven’t placed an order.");
    } else if (token && store.getItem("checkout-id")) {
      await verifyCheckout();
    } else {
      showOrders();
      notify("Checkout session unavailable. Check your order history.");
    }
  }
}
function mealTime() {
  const hour = Math.floor((Date.now() / 3600000 + 5.5) % 24);
  if (hour >= 6 && hour < 11) return { title: "Breakfast", icon: "sunrise" };
  if (hour >= 11 && hour < 16) return { title: "Lunch", icon: "sun" };
  if (hour >= 16 && hour < 19) return { title: "Snack", icon: "coffee" };
  if (hour >= 19 && hour < 23) return { title: "Dinner", icon: "moon" };
  return { title: "Late-night", icon: "moon" };
}
function estimateOrigin() {
  return me.profile.lat != null && me.profile.lng != null
    ? "saved GPS"
    : "city centre";
}
function renderHeader() {
  $("group").classList.toggle("active", !!me.group || !!sharedCode);
  $("city").textContent = me.profile.city;
  $("helloCity").textContent = me.profile.city + "?";
  $("mainTitle").classList.toggle("longCity", me.profile.city.length > 10);
  $("location").title = [
    me.profile.address,
    me.profile.locality,
    me.profile.city,
    me.profile.pin,
  ]
    .filter(Boolean)
    .join(", ");
  $("member").setAttribute(
    "aria-label",
    me.guest ? "Log in or manage guest account" : "Account",
  );
  $("member").innerHTML =
    icon("user-round") +
    "<span>" +
    (me.guest ? "Sign in" : "Account") +
    "</span>";
  const amount = me.cart.items.reduce((n, d) => n + d.quantity, 0);
  const fastest = Math.min(
    ...catalog.flatMap((r) => r.matches.map((d) => d.eta_minutes)),
  );
  $("shortAddress").textContent =
    me.profile.address ||
    (Number.isFinite(fastest) ? "From " + fastest + " min" : "Choose address");
  $("cartLabel").textContent = amount ? money(me.cart.total) : "Cart";
  $("basketLink").setAttribute(
    "aria-label",
    amount
      ? "Open cart, " + portionCount() + ", " + money(me.cart.total)
      : "Open cart",
  );
  $("amount").hidden = !amount;
  $("amount").textContent = amount;
  const active = me.orders.find(
    (o) => !["CANCELLED", "DELIVERED"].includes(o.status),
  );
  $("tracking").hidden = !active;
  if (active)
    $("tracking").innerHTML =
      icon("motorbike") +
      stages[active.status] +
      " · Track order " +
      icon("arrow-right");
  renderDock();
}
function portionCount() {
  const count = me.cart.items.reduce((n, d) => n + d.quantity, 0);
  return count + (count === 1 ? " item" : " items");
}
function renderDock() {
  $("dock").innerHTML =
    '<button class="geniebtn" data-act="chat" aria-label="Ask Genie">' +
    icon("sparkles") +
    "Ask Genie</button>" +
    (me.cart.items.length
      ? `<button data-act="cart"><span>${portionCount()} · ${money(me.cart.total)}</span>View cart ${icon("shopping-bag")}</button>`
      : "");
}
function arrowState() {
  const rail = $("rail");
  one('[data-act="prev"]').disabled = rail.scrollLeft <= 2;
  one('[data-act="next"]').disabled =
    rail.scrollLeft >= rail.scrollWidth - rail.clientWidth - 2;
  one(".arrows").hidden = rail.scrollWidth <= rail.clientWidth + 1;
}
const shortcuts = { time: 30, rating: 4.5, price: 198, near: 5 };
let allRestaurants = false,
  dishView = false,
  limit = 12,
  people = 2;
function rankedMeals() {
  const restaurants = matches.filter((r) => !r.nameOnly);
  const list = restaurants.flatMap((r) => r.matches.map((d) => ({ r, d })));
  const sort = {
    "Lowest price": (a, b) => a.price - b.price,
    "Nearest first": (a, b) => a.distance_km - b.distance_km,
    "Fastest delivery": (a, b) => a.eta_minutes - b.eta_minutes,
    "Top rated": (a, b) => b.rating - a.rating,
  }[filters.sort];
  if (sort) return list.sort((a, b) => sort(a.d, b.d));
  // Rotate through restaurants so one long menu doesn't fill the first page.
  return restaurants
    .map((r) =>
      [...r.matches]
        .sort((a, b) => b.rating - a.rating)
        .map((d, index) => ({ r, d, index })),
    )
    .flat()
    .sort((a, b) => a.index - b.index);
}
function mealCard({ r, d }, label = "") {
  const diet = { veg: "Veg", egg: "Egg", nonveg: "Non-veg" }[d.veg_type];
  return `<button class="mealTile" data-act="focusMeal" data-id="${esc(d.id)}">
    <span class="mealPic">${shot(d.name)}<b>${label || diet}</b></span>
    <span class="mealText"><small>${esc(displayName(r.name))} · ${d.eta_minutes} min</small>
    <strong>${esc(d.name)}</strong>
    <small>${diet} · ${d.spice_level > 3 ? "Spicy" : d.spice_level < 3 ? "Mild" : "Medium spice"}</small>
    <span class="between"><b>${money(d.price)}</b> ${rating(d.rating)}</span></span></button>`;
}
function product({ d, r }) {
  const line = me.cart.items.find((i) => i.id === d.id);
  const label = { veg: "Veg", egg: "Egg", nonveg: "Non-veg" }[d.veg_type];
  return `<article class="productCard" data-dish="${d.id}">
 <button class="cover" data-act="focusMeal" data-id="${d.id}" aria-label="See ${esc(d.name)}">${shot(d.name)}<span class="productETA">${icon("clock")}${d.eta_minutes} min</span></button>
 <button class="heart" data-act="favorite" data-id="${r.id}" aria-label="Save ${esc(r.name)}" aria-pressed="${me.saved.includes(r.id)}">${icon("heart")}</button>
 <div class="description"><div class="between"><span class="foodkind"><i class="foodtype ${d.veg_type}"></i>${label}</span>${rating(d.rating)}</div>
 <button class="productTitle" data-act="focusMeal" data-id="${d.id}">${esc(d.name)}</button><div class="restaurantName">${esc(r.name)}</div>
 <div class="between productCost"><strong>${money(d.price)}</strong>${line ? stepper(line) : `<button class="add" data-act="add" data-id="${d.id}" aria-label="Add ${esc(d.name)}">ADD ${icon("plus")}</button>`}</div></div></article>`;
}
function matchingPlaces(query) {
  const { words: phrase, limits } = parseQuery(query);
  if (!phrase) return [];
  return results(catalog, filters, limits, me.saved).filter(
    (r) =>
      r.name.toLowerCase().includes(phrase) ||
      r.cuisine.toLowerCase().includes(phrase),
  );
}
function shelves(query) {
  const el = $("shelves"),
    names = $("separate");
  el.innerHTML = names.innerHTML = "";
  if (query && dishView) {
    const places = matchingPlaces(query);
    if (places.length)
      names.innerHTML = `<h2>Restaurant & cuisine matches</h2><div class="quickFilters">${places.map((r) => `<button data-act="menu" data-id="${r.id}">${icon("store")}${esc(r.name)} · ${esc(r.cuisine)}</button>`).join("")}</div>`;
    return;
  }
  if (query || filters.saved || filters.dish || dishView) return;
  const list = rankedMeals();
  const popular = [...list].sort(
    (a, b) => b.d.rating - a.d.rating || b.r.rating - a.r.rating,
  );
  const sets = [
    ["Popular near you", popular],
    ["Meals under ₹199", list.filter((x) => x.d.price < 199)],
    [
      "Fast delivery",
      list
        .filter((x) => x.d.eta_minutes <= 30)
        .sort((a, b) => a.d.eta_minutes - b.d.eta_minutes),
    ],
    [
      "Recommended for you",
      list
        .filter((x) => x.d.price <= me.profile.budget)
        .sort((a, b) => relevance(b) - relevance(a)),
    ],
  ];
  function relevance({ r, d }) {
    return (
      d.rating +
      Number(me.saved.includes(r.id)) +
      Number(me.usual?.items.includes(d.name) || false) +
      (me.profile.spice != null
        ? 1 - Math.abs(d.spice_level - me.profile.spice) / 5
        : 0) +
      Number(
        !!me.profile.meal_preference &&
          d.name
            .toLowerCase()
            .includes(me.profile.meal_preference.toLowerCase()),
      )
    );
  }
  const ids = new Set(
    me.orders
      .filter((o) => o.status !== "CANCELLED")
      .flatMap((o) => o.items.map((i) => i.id)),
  );
  if (ids.size) sets.push(["Order again", list.filter((x) => ids.has(x.d.id))]);
  const seen = new Set();
  el.innerHTML = sets
    .map(([heading, items], idx) => {
      const unique = new Map();
      for (const item of [
        ...items.filter((x) => !seen.has(x.d.id)),
        ...items,
      ]) {
        const n = baseName(item.d.name);
        if (!unique.has(n)) unique.set(n, item);
        if (unique.size === 6) break;
      }
      if (!unique.size) return "";
      for (const x of unique.values()) seen.add(x.d.id);
      return `<section class="shelf"><div class="between"><h2>${heading}</h2>${idx === 0 ? '<button class="link" data-act="allMeals">All dishes ' + icon("arrow-right") + "</button>" : ""}</div><div class="productGrid">${Array.from(unique.values(), product).join("")}</div></section>`;
    })
    .join("");
}
function showMeals() {
  const list = rankedMeals();
  $("grid").innerHTML =
    list
      .slice(0, limit)
      .map((item) => product(item))
      .join("") +
    (limit < list.length
      ? `<button class="moreMeals" data-act="moreMeals">Show more dishes · ${limit} of ${list.length}</button>`
      : "");
}
function compareMeals() {
  const list = rankedMeals();
  const picks = new Map();
  for (const [key, label, sign] of [
    ["price", "Lowest price", 1],
    ["eta_minutes", "Fastest", 1],
    ["rating", "Top rated", -1],
  ]) {
    const best = list.reduce((a, b) =>
      sign * (a.d[key] - b.d[key]) <= 0 ? a : b,
    );
    if (!picks.has(best)) picks.set(best, []);
    picks.get(best).push(label);
  }
  panel(
    "compareMeals",
    "Compare picks",
    `<p class="muted">Best across ${list.length} matching dishes. Ties follow your current sort. Tap a dish for allergens and ordering.</p>` +
      Array.from(picks, ([item, labels]) =>
        mealCard(item, labels.join(" · ")),
      ).join(""),
  );
}
function splitBill(total) {
  const share = Math.floor(total / people),
    extra = total % people;
  return `<div class="split"><div class="between"><b>Split estimate</b>
    <div><button data-act="fewer" aria-label="One fewer person" ${people <= 2 ? "disabled" : ""}>−</button>
    ${people} people <button data-act="another" aria-label="One more person" ${people >= 20 ? "disabled" : ""}>+</button></div></div>
    <span aria-live="polite">${extra ? extra + " × " + money(share + 1) + " + " + (people - extra) + " × " + money(share) : money(share) + " each"}</span></div>`;
}

function render() {
  limit = 12;
  $("places").setAttribute("aria-pressed", !dishView);
  $("meals").setAttribute("aria-pressed", dishView);
  renderHeader();
  const query = $("query").value.trim();
  $("discover").hidden = !!query || filters.saved;
  for (const b of $("mobileNav").querySelectorAll("button")) {
    if (b.dataset.act === (query ? "search" : "home"))
      b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  $("saved").setAttribute("aria-pressed", filters.saved);
  const types = categories(catalog);
  $("rail").innerHTML = types
    .map(
      ({ label, index }) =>
        '<button class="choice" data-act="dish" data-id="' +
        label +
        '" aria-pressed="' +
        (filters.dish === label) +
        '"><span aria-hidden="true" class="cutout" style="--x:' +
        ((index % 4) * 100) / 3 +
        "%;--y:" +
        Math.floor(index / 4) * 50 +
        '%"></span>' +
        label +
        "</button>",
    )
    .join("");
  $("pick").hidden = !types.length;
  arrowState();
  const f = filters;
  $("title").textContent = query
    ? "Results for “" + query + "”"
    : f.saved
      ? "Saved restaurants"
      : f.dish
        ? f.dish + " near you"
        : "Restaurants near you";
  $("veg").setAttribute(
    "aria-pressed",
    f.veg || ["veg", "jain"].includes(me.profile.diet),
  );
  $("veg").disabled = ["veg", "jain"].includes(me.profile.diet);
  const labels = {
    dish: f.dish,
    rating: f.rating && "Rated " + f.rating + "+",
    price: f.price && "Up to " + money(f.price),
    time: f.time && "Within " + f.time + " min",
    near: f.near && "Within " + f.near + " km",
    cuisine: f.cuisine,
  };
  const active = Object.keys(labels).filter((k) => !!labels[k]);
  const keys = active.filter((k) => f[k] !== shortcuts[k]);
  const count = active.filter((k) => k !== "dish").length + Number(f.veg);
  $("filterCount").hidden = !count;
  $("filterCount").textContent = String(count);
  $("filters").setAttribute(
    "aria-label",
    count ? "Filters, " + count + " active" : "Filters",
  );
  if (f.saved) {
    labels.saved = "Saved only";
    keys.unshift("saved");
  }
  for (const b of $("quickFilters").querySelectorAll("[data-act=fastFilter]")) {
    b.setAttribute("aria-pressed", f[b.dataset.id] === shortcuts[b.dataset.id]);
  }
  $("filters").setAttribute("aria-pressed", count > 0);
  $("sort").setAttribute("aria-pressed", f.sort !== "Recommended");
  one("#sort span").textContent = f.sort === "Recommended" ? "Sort by" : f.sort;
  $("applied").innerHTML =
    keys
      .map(
        (k) =>
          '<button class="remove" data-act="drop" data-id="' +
          k +
          '">' +
          esc(labels[k]) +
          icon("x") +
          "</button>",
      )
      .join("") +
    (count || f.dish || f.sort !== "Recommended"
      ? '<button class="link" data-act="clearFilters">Clear filters</button>'
      : "") +
    (query
      ? '<button class="link" data-act="clearQuery">Clear search</button>'
      : "");
  if (loading) return;
  matches = results(catalog, filters, query, me.saved);
  if (!dishView && query) {
    const ids = new Set(matches.map((r) => r.id));
    const places = matchingPlaces(query).filter((r) => !ids.has(r.id));
    // A restaurant name can match while none of its dishes match the search.
    matches.push(...places.map((r) => ({ ...r, nameOnly: true })));
  }
  shelves(query);
  $("grid").classList.toggle("productGrid", dishView && !!matches.length);
  if (!query && !f.saved && !f.dish && !dishView)
    $("title").textContent = "Top restaurants in " + me.profile.city;
  const total = dishView
    ? matches.reduce((n, r) => n + r.matches.length, 0)
    : matches.length;
  const unit = dishView
    ? total === 1
      ? "dish"
      : "dishes"
    : total === 1
      ? "restaurant"
      : "restaurants";
  $("resultCount").textContent = total + " " + unit;
  $("estimateOrigin").innerHTML = icon("map-pin") + "From " + estimateOrigin();
  $("estimateOrigin").setAttribute(
    "aria-label",
    "Delivery estimates from " + estimateOrigin() + ". Change location",
  );
  $("compare").hidden = !matches.some((r) => !r.nameOnly);
  if (dishView) {
    if (!query && !f.dish)
      $("title").textContent = f.saved
        ? "Dishes from saved restaurants"
        : "Dishes near you";
    if (matches.length) {
      showMeals();
      return renderDock();
    }
  }
  const used = new Set();
  const visible =
    allRestaurants ||
    query ||
    f.saved ||
    active.length ||
    f.veg ||
    f.sort !== "Recommended"
      ? matches
      : matches.slice(0, 8);
  $("grid").innerHTML =
    visible.map((r) => restaurantCard(r, used, query || f.dish)).join("") +
      (matches.length > visible.length
        ? `<button class="moreMeals" data-act="allRestaurants">See all ${matches.length} restaurants ${icon("chevron-down")}</button>`
        : "") ||
    (f.saved && !me.saved.length
      ? empty(
          "heart",
          "No saved restaurants yet",
          "Tap the heart on any restaurant to save it here.",
          "reset",
          "Explore restaurants",
        )
      : noResults(query));
  renderDock();
}
function noResults(query) {
  const title = "No matches in " + me.profile.city;
  if (!catalog.length)
    return empty(
      "search",
      title,
      "No open menus match your food preferences.",
      "profile",
      "View preferences",
    );
  const available = results(catalog, initialFilters(), query, me.saved);
  if (available.length && query) {
    const outsideSaved =
      filters.saved && !available.some((r) => me.saved.includes(r.id));
    return empty(
      "search",
      title,
      outsideSaved
        ? "Only restaurants outside your saved list have matching dishes."
        : "Try removing the extra filters. We’ll keep your search and food preferences.",
      outsideSaved ? "allPlaces" : "clearFilters",
      outsideSaved ? "Search all restaurants" : "Clear filters",
    );
  }
  if (!query)
    return empty(
      "search",
      title,
      "Try changing the filters. Your food preferences always apply.",
      "clearFilters",
      "Clear filters",
    );
  const { words, limits } = parseQuery(query);
  const other = words
    ? categories(results(catalog, filters, limits, me.saved)).slice(0, 4)
    : [];
  const explanation = matchingPlaces(query).length
    ? "We found a restaurant by name or cuisine, but no dishes that fit your search."
    : "No available dishes match this search.";
  if (!other.length)
    return empty(
      "search",
      title,
      explanation + " Try changing the dish or your limits.",
      "search",
      "Edit search",
    );
  return `<div class="empty alternatives"><h3>${esc(title)}</h3><p>${esc(explanation)}</p>
    <strong>Other dishes you can try</strong><div class="quickFilters">${other
      .map(
        ({ label }) =>
          `<button data-act="recent" data-id="${esc([label, limits].join(" ").trim())}">${esc(label)}${icon("arrow-up-right")}</button>`,
      )
      .join("")}</div></div>`;
}
function restaurantCard(r, used, matched) {
  const total = r.matches.length;
  const details =
    matched && !r.nameOnly
      ? `<span class="match">${total} matching ${total === 1 ? "dish" : "dishes"}</span>`
      : "";
  return `<article class="restaurant">
    <button class="open" data-act="menu" data-id="${r.id}" aria-label="View menu for ${esc(r.name)}">
      <span class="photo">${shot(chooseCover(r, used))}
        <span class="startingPrice">Items from ${money(cheapest(r))}</span>
      </span>
      <span class="resttitle">${esc(displayName(r.name))}</span>
      <span class="restStats">${rating(r.rating)}<span>·</span> From ${eta(r)} min</span>
      <span class="meta">${esc(r.cuisine)} · ${distance(r).toFixed(1)} km</span>
      ${details}
    </button>
    <button class="heart" data-act="favorite" aria-label="Save ${esc(r.name)}" aria-pressed="${me.saved.includes(r.id)}" data-id="${r.id}">${icon("heart")}</button>
  </article>`;
}
function rating(n) {
  return '<span class="rating">' + icon("star") + n.toFixed(1) + "</span>";
}
function empty(symbol, title, text, action, label) {
  return (
    '<div class="empty"><div class="symbol">' +
    icon(symbol) +
    "</div><h3>" +
    esc(title) +
    "</h3><p>" +
    esc(text) +
    '</p><button class="primary" data-act="' +
    action +
    '">' +
    label +
    "</button></div>"
  );
}
function reset() {
  dishView = allRestaurants = false;
  filters = initialFilters();
  $("query").value = "";
  render();
  window.scrollTo(0, 0);
}
function reveal() {
  render();
  $("restaurants").scrollIntoView({ block: "start" });
}
function findRestaurant(id) {
  return catalog.find((r) => r.id === id);
}
function panel(key, title, body, foot = "", id = "", back = "") {
  current = key;
  currentId = id;
  $("notice").hidden = true;
  if (recognition) recognition.abort();
  $("panel").className = key;
  $("panelBody").innerHTML =
    '<div class="panelhead">' +
    (back
      ? '<button data-act="' +
        back +
        '" aria-label="Back">' +
        icon("arrow-left") +
        "</button>"
      : "") +
    '<h2 id="panelTitle">' +
    title +
    '</h2><button class="round" data-act="close" aria-label="Close panel">' +
    icon("x") +
    '</button></div><div class="scroll" id="content">' +
    body +
    "</div>" +
    (foot ? '<div class="foot">' + foot + "</div>" : "");
  if (!$("panel").open) $("panel").showModal();
}
function primary(act, label, id = "", extra = "") {
  return (
    '<button class="primary" data-act="' +
    act +
    '" data-id="' +
    esc(id) +
    '" ' +
    extra +
    ">" +
    label +
    "</button>"
  );
}
function stepper(item) {
  return (
    '<span class="stepper"><button data-act="minus" data-id="' +
    item.id +
    '" aria-label="Remove one ' +
    esc(item.name) +
    '">' +
    icon("minus") +
    "</button><b>" +
    item.quantity +
    '</b><button data-act="plus" data-id="' +
    item.id +
    '" aria-label="Add one ' +
    esc(item.name) +
    '">' +
    icon("plus") +
    "</button></span>"
  );
}
function photo(d) {
  return '<span class="thumb">' + shot(d.name) + "</span>";
}
function menuItems() {
  const r = findRestaurant(currentId);
  const matchesNow = matches.find((r) => r.id === currentId);
  const rank = new Set((matchesNow?.matches || []).map((d) => d.id));
  const priority =
    matchesNow && ($("query").value.trim() || filters.dish) && !menuQuery;
  const test = queryTest(menuQuery);
  const withinLimits = queryTest(parseQuery($("query").value).limits);
  const list = r.matches
    .filter(
      (d) =>
        (!filters.veg || d.veg_type === "veg") &&
        (!filters.price || d.price <= filters.price) &&
        (!filters.time || d.eta_minutes <= filters.time) &&
        (!menuFilters.has("veg") || d.veg_type === "veg") &&
        (!menuFilters.has("mild") || d.spice_level <= 2) &&
        (!menuFilters.has("rated") || d.rating >= 4.5) &&
        withinLimits(d, r) &&
        test(d, r),
    )
    .sort((a, b) => Number(rank.has(b.id)) - Number(rank.has(a.id)));
  $("menuCount").textContent =
    list.length + (list.length === 1 ? " dish" : " dishes");
  $("menuETA").textContent = list.length
    ? "From " + eta({ matches: list }) + " min · "
    : "";
  $("matchFirst").hidden = !priority || !list.some((d) => !rank.has(d.id));
  let rest = false;
  $("dishes").innerHTML =
    list
      .map((d) => {
        const existing = me.cart.items.find((v) => v.id === d.id);
        let section = "";
        if (priority && !rank.has(d.id) && !rest) {
          rest = true;
          section = '<h3 class="divider">More on the menu</h3>';
        }
        const info = [
          d.jain_friendly ? "Jain-friendly" : "",
          d.spice_level > 3 ? "Spicy" : d.spice_level < 3 ? "Mild" : "",
          d.eta_minutes + " min",
        ]
          .filter(Boolean)
          .join(" · ");
        return (
          section +
          '<div class="dish"><div><div class="rowinfo"><i class="foodtype ' +
          d.veg_type +
          '"></i>' +
          { veg: "Veg", egg: "Egg", nonveg: "Non-veg" }[d.veg_type] +
          " · " +
          info +
          "</div><h3>" +
          esc(d.name) +
          '</h3><div class="menuCost"><b>' +
          money(d.price) +
          "</b>" +
          rating(d.rating) +
          "</div>" +
          `<p class="tiny etaDetail">${d.prep_minutes} min prep + ${d.travel_minutes} min travel</p>` +
          (d.allergens.length
            ? '<p class="tiny">Contains ' +
              d.allergens.map((a) => esc(allergens[a] || a)).join(", ") +
              "</p>"
            : "") +
          '</div><div class="product">' +
          photo(d) +
          (existing
            ? stepper(existing)
            : '<button class="add" data-act="add" data-id="' +
              d.id +
              '">' +
              "ADD " +
              icon("plus") +
              "</button>") +
          "</div></div>"
        );
      })
      .join("") || '<p class="muted">No menu items match this search.</p>';
  $("menuCart").innerHTML = me.cart.items.length
    ? primary(
        "cart",
        `<span>${portionCount()} · ${money(me.cart.total)}</span>View cart ${icon("shopping-bag")}`,
      )
    : "";
}
function showMenu(id) {
  const r = findRestaurant(id);
  if (!r)
    return notify(
      "This menu is unavailable. Refresh to see current restaurants.",
    );
  menuQuery = "";
  menuFilters.clear();
  const { limits } = parseQuery($("query").value);
  const options = [
    [
      "veg",
      "Veg only",
      "leaf",
      !filters.veg &&
        r.matches.some((d) => d.veg_type !== "veg") &&
        r.matches.some((d) => d.veg_type === "veg"),
    ],
    ["rated", "4.5+", "star", r.matches.some((d) => d.rating >= 4.5)],
    ["mild", "Mild", "", r.matches.some((d) => d.spice_level <= 2)],
  ].filter(([, , , available]) => available);
  panel(
    "menu",
    esc(displayName(r.name)),
    `<div class="storeSummary">
      <div><div class="menuFacts">${rating(r.rating)} ${esc(r.cuisine)}</div>
        <p>${icon("motorbike")}<span><span id="menuETA"></span>${distance(r).toFixed(1)} km</span></p>
        <small>Estimates use straight-line distance from ${estimateOrigin()}.</small>
      </div>
      <button class="round" aria-label="Save ${esc(r.name)}" data-act="favorite" data-id="${r.id}" aria-pressed="${me.saved.includes(r.id)}">${icon("heart")}</button>
    </div>
    ${groupButton(r.id)}
    <div class="menuTools">
      <label class="search">${icon("search")}<input id="menuSearch" type="search" placeholder="Search this menu" aria-label="Search this menu"></label>
      <div class="pills">${options
        .map(
          ([key, label, symbol]) =>
            `<button data-act="menuFilter" data-id="${key}" aria-pressed="false">${symbol ? icon(symbol) : ""}${label}</button>`,
        )
        .join("")}
        <span id="menuCount" role="status"></span>
      </div>
    </div>
    <small id="matchFirst" hidden>Matching dishes appear first</small>
    ${limits ? `<p class="tiny">Search limits apply · ${esc(limits)}</p>` : ""}
    <div id="dishes"></div><p class="tiny">Photos are illustrative. Menu labels cannot verify allergen cross-contact.</p>`,
    '<div id="menuCart"></div>',
    id,
  );
  $("menuSearch").oninput = (e) => {
    menuQuery = e.target.value.trim();
    menuItems();
    alignMenuTools();
  };
  menuItems();
}
function alignMenuTools() {
  // A sticky control's offsetTop follows the scroll position. The next
  // section stays in the document flow and marks the first menu result.
  const controls = one(".menuTools");
  const firstRow =
    controls.nextElementSibling.offsetTop - controls.offsetHeight;
  $("content").scrollTop = Math.min($("content").scrollTop, firstRow);
}
function confirmRestaurantChange(next) {
  const dialog =
    $("cartSwitchTemplate").content.firstElementChild.cloneNode(true);
  document.body.append(dialog);
  const previous =
    me.cart.restaurant_name ||
    findRestaurant(me.cart.items[0].restaurant_id)?.name ||
    "your current restaurant";
  $("switchInfo").textContent =
    `Your cart has ${portionCount()} from ${previous} (${money(me.cart.total)}). Ordering from ${next.name} will remove those items.` +
    (me.group ? " This will also close your group order." : "");
  dialog.returnValue = "keep";
  return new Promise((resolve) => {
    dialog.onclose = () => {
      dialog.remove();
      resolve(dialog.returnValue === "replace");
    };
    dialog.showModal();
  });
}
async function cartChange(action, id) {
  await ensureSession();
  const old = me.cart.items.find((d) => d.id === id);
  let mode = old ? "set" : "add";
  const quantity = old ? old.quantity + (action === "minus" ? -1 : 1) : 1;
  if (!old && me.cart.items.length) {
    const next = catalog.find((r) => r.matches.some((d) => d.id === id));
    if (!next) return notify("Refresh the menu to see available dishes.");
    if (me.cart.items[0].restaurant_id !== next.id) {
      if (!(await confirmRestaurantChange(next))) return;
      mode = "replace";
    }
  }
  me.cart = await tool("add_to_cart", { dish_id: id, quantity, mode });
  chatConfirm = false;
  cartPreview = null;
  if (
    me.group &&
    me.cart.items.length &&
    me.group.rid !== me.cart.items[0].restaurant_id
  )
    await sync();
  renderHeader();
  if (!current) {
    const oldLimit = limit;
    render();
    if (dishView && oldLimit > limit) {
      limit = oldLimit;
      showMeals();
    }
    return;
  }
  if (current === "menu") menuItems();
  else showCart();
}
function lines(items, editable = false) {
  return items
    .map(
      (d) =>
        '<div class="cartline">' +
        photo(d) +
        "<div><strong>" +
        esc(d.name) +
        '</strong><p class="tiny">' +
        d.quantity +
        " × " +
        money(d.price) +
        "</p></div>" +
        (editable ? stepper(d) : "<b>" + money(d.quantity * d.price) + "</b>") +
        "</div>",
    )
    .join("");
}
function summary(c) {
  return (
    `<div class="total"><div class="between tiny">Subtotal <b>${money(c.subtotal ?? c.total)}</b></div><div class="between tiny">Delivery <b>${money(c.delivery_fee ?? 0)}</b></div><div class="between tiny">Taxes <b>${money(c.taxes ?? 0)}</b></div>` +
    '<div class="between"><b>Order total</b><strong>' +
    money(c.total) +
    '</strong></div><p class="tiny">Estimated delivery · ' +
    c.eta_minutes +
    " min · From " +
    estimateOrigin() +
    "</p></div>"
  );
}
function disclaimer() {
  return (
    '<div class="note">' +
    icon("info") +
    "<span>Simulated delivery. " +
    (me.checkout === "stripe_live"
      ? "Stripe will charge real money. "
      : "No real payment. ") +
    "Allergen filters use menu labels only.</span></div>"
  );
}
function showCart() {
  const c = me.cart;
  if (!c.items.length)
    return panel(
      "cart",
      "Your cart",
      empty(
        "shopping-bag",
        "Your cart is empty",
        "Explore the menus or let Genie find a meal.",
        "browse",
        "Find food",
      ),
    );
  const id = c.items[0].restaurant_id;
  panel(
    "cart",
    "Your cart",
    '<div class="between"><h3>' +
      esc(findRestaurant(id)?.name) +
      '</h3><button class="link" data-act="menu" data-id="' +
      id +
      '">Add more</button></div>' +
      lines(c.items, true) +
      '<button class="link" data-act="clearCart">Clear cart</button>' +
      splitBill(c.total) +
      (me.guest
        ? `<div class="guestInfo"><b>Guest checkout</b>
        <p>No account needed. By default, guest orders stay in this tab.</p>
        <label><input id="rememberGuest" type="checkbox" ${store.getItem("remember-guest") ? "checked" : ""}>Remember this guest on this device for 24 hours</label>
        </div>`
        : "") +
      groupButton(id) +
      '<button class="setting" data-act="address">' +
      icon("map-pin") +
      "<span>" +
      (esc(
        [me.profile.address, me.profile.locality, me.profile.pin]
          .filter(Boolean)
          .join(", "),
      ) || "Add delivery address") +
      "<small>" +
      esc(me.profile.city) +
      "</small></span>" +
      icon("pencil") +
      "</button>" +
      summary(c) +
      disclaimer(),
    primary(
      "preview",
      (me.guest ? "Review as guest " : "Review order ") + icon("arrow-right"),
    ),
  );
  if (me.guest)
    $("rememberGuest").onchange = async (event) => {
      const box = event.target;
      box.disabled = true;
      try {
        await api("guest/remember?enabled=" + box.checked, undefined, "PUT");
        if (box.checked) store.setItem("remember-guest", "yes");
        else store.removeItem("remember-guest");
      } catch (error) {
        box.checked = !box.checked;
        fail(error);
      } finally {
        box.disabled = false;
      }
    };
}
async function review() {
  if (!me.profile.address.trim()) return editProfile("cart", true);
  cartPreview = await tool("preview_order");
  chatConfirm = false;
  showReview(false);
}
function showReview(second) {
  const c = cartPreview;
  const test = c.checkout === "stripe_test";
  const live = c.checkout === "stripe_live";
  const label =
    c.requires_extra_confirmation && !second
      ? "Approve total"
      : live
        ? "Pay with Stripe"
        : test
          ? "Continue to Stripe test"
          : second
            ? "Confirm again"
            : "Place demo order";
  panel(
    "review",
    second ? "Confirm the total" : "Review order",
    "<h3>" +
      esc(findRestaurant(c.items[0].restaurant_id).name) +
      "</h3>" +
      lines(c.items) +
      '<button class="setting address" data-act="address">' +
      icon("map-pin") +
      " " +
      esc(c.address) +
      ", " +
      esc(me.profile.city) +
      icon("pencil") +
      "</button>" +
      summary(c) +
      (c.requires_extra_confirmation
        ? '<p class="warning">This total exceeds ' +
          money(c.confirmation_limit ?? Math.min(2000, me.profile.budget)) +
          ". " +
          (second
            ? "Confirm once more to place this order."
            : "A second confirmation is required.") +
          "</p>"
        : "") +
      (test
        ? '<p class="note">Stripe test mode · Use test details only. No real charge or delivery. Complete within five minutes.</p>'
        : live
          ? '<p class="warning">Real payment · You will be charged on Stripe. Delivery is still simulated. Pay within five minutes. Contact the merchant for refunds.</p>'
          : disclaimer()),
    primary(second ? "approve" : "place", label + " · " + money(c.total)),
    "",
    "cart",
  );
}
async function place(second) {
  if (!cartPreview) return review();
  try {
    const o = await tool("place_order", {
      confirmation_id: cartPreview.confirmation_id,
      extra_confirmed: second,
    });
    if (o.approved && ["stripe_test", "stripe_live"].includes(o.checkout))
      return openCheckout(o.confirmation_id);
    if (!o.order_id) return showReview(true);
    cartPreview = null;
    chatConfirm = false;
    await sync();
    showOrders();
    watchOrders();
  } catch (err) {
    if (err.status === 400) {
      cartPreview = null;
      await sync();
      showCart();
    }
    throw err;
  }
}
async function openCheckout(id) {
  // A cross-origin checkout comes back to this tab. Require sessionStorage
  // rather than sending bearer credentials or confirmation IDs in URLs.
  try {
    if (sessionStorage.getItem("twiggy-session") !== token) throw Error();
    sessionStorage.setItem("checkout-id", id);
  } catch {
    throw Error("Allow tab storage before starting checkout.");
  }
  const { url } = await api("checkout/start", { confirmation_id: id });
  if (new URL(url).origin !== "https://checkout.stripe.com")
    throw Error("Invalid checkout destination.");
  location.assign(url);
}
async function verifyCheckout() {
  const id = store.getItem("checkout-id");
  if (!id) return showCart();
  panel(
    "verification",
    "Checking payment",
    '<p role="status">Checking your approved total with Stripe…</p>',
  );
  try {
    await api("checkout/verify", { confirmation_id: id });
    await sync();
    store.removeItem("checkout-id");
    showOrders();
    watchOrders();
  } catch (err) {
    panel(
      "verification",
      "Check your order",
      `<p>${esc(err.message)}</p><p class="tiny">Check guest or account orders before trying checkout again.</p>
      <button class="setting" data-act="orders">My orders</button>
      <button class="setting" data-act="cart">Back to cart</button>`,
      primary("verifyCheckout", "Check again"),
    );
  }
}
function showOrders() {
  const list = me.orders
    .map((o) => {
      const active = !["CANCELLED", "DELIVERED"].includes(o.status);
      const now = Object.keys(stages).indexOf(o.status);
      const timeline =
        active || o.status === "DELIVERED"
          ? '<ol class="timeline">' +
            Object.values(stages)
              .slice(0, -1)
              .map(
                (v, i) =>
                  '<li class="' +
                  (i < now ? "done" : i === now ? "now" : "") +
                  '">' +
                  v +
                  (o.timeline?.[i]
                    ? " · " +
                      new Date(o.timeline[i].at * 1000).toLocaleTimeString(
                        "en-IN",
                        { hour: "2-digit", minute: "2-digit" },
                      )
                    : "") +
                  "</li>",
              )
              .join("") +
            "</ol>"
          : "";
      const when = new Date(o.created * 1000).toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
      });
      return (
        '<article class="order"><div class="between"><h3>' +
        esc(stages[o.status]) +
        "</h3><b>" +
        money(o.total) +
        "</b></div><small>" +
        when +
        " · #" +
        o.order_id.slice(-8) +
        "</small>" +
        `<p class="tiny">${esc(o.restaurant_name)} · Estimated ${o.eta_minutes} min</p>` +
        (o.payment_status === "paid_verified"
          ? '<p class="verified">Stripe payment verified</p>'
          : o.payment_status === "test_verified"
            ? '<p class="verified">Stripe test payment verified</p>'
            : '<p class="tiny">Demo order · No charge</p>') +
        timeline +
        '<div class="cartline">' +
        photo(o.items[0]) +
        "<span>" +
        o.items.map((d) => d.quantity + " × " + esc(d.name)).join(", ") +
        "</span></div>" +
        '<div class="tiny">' +
        esc(o.address) +
        "</div>" +
        (o.payment_status === "paid_verified" && active
          ? '<p class="tiny">Contact the merchant for cancellations and refunds.</p>'
          : ["PLACED", "ACCEPTED"].includes(o.status)
            ? '<button class="link" data-act="cancel" data-id="' +
              o.order_id +
              '">Cancel order</button>'
            : !active
              ? '<button class="link" data-act="reorder" data-id="' +
                o.order_id +
                '">' +
                icon("rotate-ccw") +
                "Order again</button>"
              : "") +
        "</article>"
      );
    })
    .join("");
  panel(
    "orders",
    "My orders",
    (me.payment_reviews || [])
      .map(
        (r) =>
          `<p class="warning">Payment of ${money(r.amount / 100)} needs review. Do not pay again. Contact the merchant with reference ${esc(r.reference)}.</p>`,
      )
      .join("") +
      (list || me.payment_reviews?.length
        ? '<p class="tiny">Delivery is simulated. Status changes every minute.</p>' +
          list
        : empty(
            "receipt-text",
            "No orders yet",
            "Your orders and delivery updates will appear here.",
            "browse",
            "Explore menus",
          )),
  );
}
function watchOrders() {
  events?.abort();
  if (
    !token ||
    !me.orders.some((o) => !["CANCELLED", "DELIVERED"].includes(o.status))
  )
    return;
  const controller = new AbortController();
  events = controller;
  // The server pushes changes for all orders owned by the current session.
  function updateTracking(next) {
    const changes = next.orders.filter(
      (o) =>
        me.orders.find((p) => p.order_id === o.order_id)?.status !== o.status,
    );
    me = next;
    renderHeader();
    for (const o of changes)
      chat.push({
        text:
          stages[o.status] +
          " · #" +
          o.order_id.slice(-8) +
          " · " +
          o.restaurant_name +
          " · " +
          new Date().toLocaleTimeString("en-IN"),
        tracking: true,
      });
    if (current === "chat") drawChat();
    if (current === "orders") showOrders();
    if (!me.orders.some((o) => !["CANCELLED", "DELIVERED"].includes(o.status)))
      controller.abort();
  }
  async function listen() {
    const res = await fetch("/api/events", {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal,
    });
    if (!res.ok) throw Error("Tracking unavailable");
    let data = "";
    for await (const chunk of res.body.pipeThrough(new TextDecoderStream())) {
      const parts = (data + chunk).split("\n\n");
      data = parts.pop();
      for (const event of parts) {
        if (!event.startsWith("data:")) continue;
        if (controller.signal.aborted) return;
        const updates = JSON.parse(event.slice(5)).orders;
        const changes = updates.filter((o) => {
          const prior = me.orders.find((p) => p.order_id === o.order_id);
          return prior && prior.status !== o.status;
        });
        if (
          !changes.length &&
          updates.every((o) => me.orders.some((p) => p.order_id === o.order_id))
        )
          continue;
        const next = await api("me");
        if (controller.signal.aborted) return;
        updateTracking(next);
      }
    }
  }
  listen()
    .catch(() => {})
    .finally(() => {
      if (!controller.signal.aborted)
        setTimeout(async () => {
          if (events !== controller || controller.signal.aborted) return;
          try {
            const next = await api("me");
            if (events === controller && !controller.signal.aborted)
              updateTracking(next);
          } catch {}
          if (events === controller && !controller.signal.aborted)
            watchOrders();
        }, 5000);
    });
}
// The entrance only chooses a view. Account and cart access still use the API session.
const entry = $("entry");
const authForm = $("authForm");
const switchAuth = $("switchAuth");
const guestContinue = one(".guestContinue");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const hasDestination = () =>
  !!sharedCode ||
  ["#checkout-return", "#checkout-cancel"].includes(location.hash);

async function launch() {
  loadFeatures();
  if (openResetLink()) return;
  const firstVisit =
    !token && location.hash === "#login" && !store.getItem("browse-as-guest");
  // Keep the splash for the login link. A slow guest lookup should show
  // the storefront and its loading state on the ordinary home route.
  if (!token && !firstVisit) showHome();
  // Start session recovery during the staggered letter animation.
  const intro = new Promise((resolve) => {
    if (!firstVisit || reducedMotion.matches) return resolve();
    const skip = $("skipIntro");
    const finish = () => {
      skip.hidden = true;
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(finish, 1100);
    skip.hidden = false;
    skip.onclick = finish;
  });

  if (!token) {
    try {
      const guest = await api("guest/resume", {});
      if (guest.token) {
        session(guest.token);
        store.setItem("remember-guest", "yes");
      }
    } catch (err) {
      // The login screen must remain usable if guest recovery is offline.
      if (!hasDestination()) {
        showAuth();
        showAuthError(
          "Couldn’t restore your guest session. Reload to retry, or log in.",
        );
        return;
      }
    }
  }
  if (firstVisit && !token) {
    await intro;
    showAuth();
  } else {
    await start();
  }
}

function showHome() {
  authForm.reset();
  $("password").type = "password";
  entry.hidden = true;
  delete document.body.dataset.entry;
  document.title = "Twiggy • Food delivery with Genie";
  one('meta[name="theme-color"]').content = "#ff5200";
  window.scrollTo(0, 0);
  arrowState();
}

function showAuthError(message) {
  $("authError").textContent = message;
  $("authError").hidden = false;
}

function showAuth(register = false) {
  const fromHome = entry.hidden;
  const switching = !fromHome && document.body.dataset.entry !== "splash";
  if ($("panel").open) $("panel").close();
  if (fromHome) {
    authForm.reset();
    $("notice").hidden = true;
  }
  entry.hidden = false;
  document.body.dataset.entry = register ? "signup" : "login";
  one('meta[name="theme-color"]').content = "#ff5200";
  $("skipIntro").hidden = true;
  $("entryFallback").hidden = true;
  one(".entryContent").inert = false;
  $("forgot").hidden = register;
  $("entryTitle").textContent = register ? "Join Twiggy!" : "Welcome back!";
  $("entryHint").textContent = register
    ? features.persistent
      ? "Save your orders and favourites. Use a unique password."
      : token
        ? "Keep your guest cart and orders. Demo accounts may reset."
        : "Use sample details and a unique password. Demo accounts may reset."
    : "Log in to your Twiggy account.";
  $("switchHint").textContent = register
    ? "Already have an account?"
    : "New to Twiggy?";
  switchAuth.dataset.act = register ? "login" : "signup";
  switchAuth.textContent = register ? "Log in" : "Sign up";
  $("entrySubmit").textContent = register ? "Sign up" : "Log in";
  document.title = $("entrySubmit").textContent + " • Twiggy";
  $("authError").hidden = true;
  const password = $("password");
  password.value = "";
  password.type = "password";
  password.autocomplete = register ? "new-password" : "current-password";
  password.placeholder = register
    ? "At least 10 characters"
    : "Enter your password";
  $("revealPassword").setAttribute("aria-label", "Show password");
  if (switching && !reducedMotion.matches) {
    one(".entryInner").animate(
      [
        { opacity: 0.4, transform: "translateY(10px)" },
        { opacity: 1, transform: "none" },
      ],
      { duration: 230, easing: "ease-out" },
    );
  }
  window.scrollTo(0, 0);
  if (switching || fromHome) $("entryTitle").focus({ preventScroll: true });
}

$("revealPassword").onclick = (event) => {
  const reveal = $("password").type === "password";
  $("password").type = reveal ? "text" : "password";
  event.currentTarget.setAttribute(
    "aria-label",
    reveal ? "Hide password" : "Show password",
  );
};

async function enterStore(asGuest) {
  const label = asGuest ? $("guestLabel") : $("entrySubmit");
  const previous = label.textContent;
  label.textContent = "Opening menus…";
  entry.inert = true;
  try {
    await start();
  } finally {
    entry.inert = false;
    if (asGuest || entry.hidden) label.textContent = previous;
  }
}

authForm.onsubmit = (event) => {
  event.preventDefault();
  const register = document.body.dataset.entry === "signup";
  const body = Object.fromEntries(new FormData(authForm));
  const submit = authForm.querySelector(".primary");
  exclusive(async () => {
    if (
      !register &&
      token &&
      (me.cart.items.length || me.orders.length || me.saved.length) &&
      !confirm(
        "Switch accounts? Create an account instead to keep your guest history and cart.",
      )
    )
      return;
    $("authError").hidden = true;
    submit.disabled = switchAuth.disabled = guestContinue.disabled = true;
    $("entrySubmit").textContent = register
      ? "Creating account…"
      : "Logging in…";
    authForm.setAttribute("aria-busy", "true");
    let result;
    try {
      // A guest upgrades in place. New visitors don't need a temporary account.
      if (!register) result = await api("login", body);
      else if (token) result = await api("register", body);
      else result = await api("signup", { ...body, profile: me.profile });
    } catch (err) {
      showAuthError(
        err.status === 401
          ? "Email or password didn’t match. Try again."
          : err.status === 409
            ? "This email is already registered. Log in instead."
            : err.status === 422
              ? "Enter a complete email address and a password of at least 10 characters."
              : err.status
                ? err.message
                : "Couldn’t connect. Check your connection and try again.",
      );
      return;
    } finally {
      authForm.removeAttribute("aria-busy");
      submit.disabled = switchAuth.disabled = guestContinue.disabled = false;
      $("entrySubmit").textContent = register ? "Sign up" : "Log in";
    }
    events?.abort();
    session(result.token);
    store.removeItem("remember-guest");
    store.removeItem("browse-as-guest");
    store.removeItem("checkout-id");
    chat = [];
    chatConfirm = false;
    cartPreview = null;
    filters = initialFilters();
    dishView = false;
    $("query").value = "";
    $("password").value = "";
    await enterStore(false);
    if (!me.guest) notify(register ? "Account created" : "Logged in");
  });
};

function openResetLink() {
  if (!location.hash.startsWith("#reset=")) return false;
  const secret = location.hash.slice(7);
  history.replaceState(null, "", location.pathname + "#login");
  showAuth();
  recoveryForm("link", secret);
  return true;
}
window.addEventListener("hashchange", openResetLink);

function recoveryForm(mode, secret) {
  const email = mode === "email",
    backup = mode === "backup",
    code = mode === "code";
  const title = backup
    ? "Account recovery"
    : email
      ? "Forgot password?"
      : "Reset password";
  const hint = backup
    ? "Create a single-use backup code in case you lose access to your email. A new code replaces the old one."
    : email
      ? "Enter your account email for a one-time reset link."
      : code
        ? "Enter the backup code you saved from Account recovery."
        : "Choose a new password for your Twiggy account.";
  const passwordField = (id, label, current = false) =>
    `<label>${label}<input id="${id}" type="password" autocomplete="${current ? "current-password" : "new-password"}" required minlength="10" maxlength="200" placeholder="At least 10 characters"></label>`;
  panel(
    "recovery",
    title,
    `<form id="recoveryForm" class="form">
    <p class="muted">${hint}</p>
    ${email ? `<label>Email address<input id="recoveryEmail" autocomplete="email" type="email" required maxlength="180" value="${esc($("entryEmail").value)}"></label>` : ""}
    ${code ? '<label>Recovery code<input id="recoveryCode" type="password" autocomplete="off" required minlength="32" maxlength="96"></label>' : ""}
    ${email ? "" : passwordField("newSecret", backup ? "Current password" : "New password", backup)}
    ${email || backup ? "" : passwordField("confirmSecret", "Confirm new password")}
    <p id="recoveryError" role="alert" class="warning" hidden></p>
    <button class="primary" type="submit">${email ? "Send reset link" : backup ? "Create backup code" : "Update password"}</button>
    ${email ? '<button class="link" type="button" data-act="useCode">Use a backup code</button>' : ""}
    ${code && features.email_recovery === false ? "<small>Email recovery is unavailable on this server. A backup code must be created while signed in.</small>" : ""}
    </form>`,
  );
  const form = $("recoveryForm");
  form.querySelector("input").focus();
  form.onsubmit = (e) => {
    e.preventDefault();
    exclusive(async () => {
      const error = $("recoveryError");
      error.hidden = true;
      const submit = form.querySelector('[type="submit"]');
      submit.disabled = true;
      try {
        const password = $("newSecret")?.value;
        if (email) {
          const result = await api("recovery/request", {
            email: $("recoveryEmail").value,
          });
          if (form.isConnected)
            panel(
              "recovery",
              "Check your inbox",
              `<p role="status">${esc(result.message)}</p><button class="setting" data-act="useCode">Use a backup code</button>`,
              primary("close", "Back to sign in"),
            );
        } else if (backup) {
          const result = await api("recovery/backup", { password });
          if (form.isConnected) {
            panel(
              "recovery",
              "Save your code",
              `<p>Store this code privately in your password manager. You can use it once within a year. It won’t be shown again.</p><code id="backupValue">${esc(result.code)}</code><button class="link" id="copyBackup">Copy code</button>`,
              primary("close", "Done"),
            );
            $("copyBackup").onclick = async (e) => {
              const button = e.currentTarget;
              try {
                await navigator.clipboard.writeText(result.code);
                button.textContent = "Copied";
              } catch {
                $("backupValue") &&
                  notify("Select the code to copy it manually.");
              }
            };
          }
        } else {
          if (password !== $("confirmSecret").value)
            throw Error("Passwords don’t match.");
          const result = await api("recovery/reset", {
            token: secret || $("recoveryCode").value.trim(),
            password,
          });
          session(null);
          events?.abort();
          for (const key of [
            "browse-as-guest",
            "remember-guest",
            "checkout-id",
          ])
            store.removeItem(key);
          me = blank();
          showAuth();
          $("entryHint").textContent = result.message;
          $("entryEmail").focus();
        }
      } catch (err) {
        error.textContent = err.message;
        error.hidden = false;
      } finally {
        submit.disabled = false;
        if (!form.isConnected) form.reset();
      }
    });
  };
}

function guestAccount() {
  panel(
    "guestAccount",
    "Guest account",
    primary("login", "Log in") +
      '<button class="alt" data-act="signup">Create account</button>' +
      [
        ["address", "map-pin", "Delivery address"],
        ["profile", "sliders-horizontal", "Food preferences"],
        ["memory", "sparkles", "Genie memory"],
        ["group", "users-round", "Group order"],
        ["orders", "receipt-text", "Guest orders"],
        ...(token ? [["logout", "log-out", "End guest session"]] : []),
      ]
        .map(
          ([act, symbol, label]) =>
            `<button class="setting" data-act="${act}">${icon(symbol)}${label}${icon("chevron-right")}</button>`,
        )
        .join(""),
  );
}
function memoryPanel() {
  const m = me.memory || {};
  panel(
    "memory",
    "Genie memory",
    `<h3>${me.profile.memory_enabled === false ? "Memory off" : "Your preferences"}</h3><p>${money(me.profile.budget)} budget · ${esc(me.profile.meal_preference || "Any meal")} · Spice ${me.profile.spice ?? "any"}</p>
 <h3>Frequent dishes</h3><p>${m.frequent?.map(([name, n]) => esc(name) + " × " + n).join("<br>") || "No eligible orders remembered yet."}</p>
 ${m.typical_total ? `<p>Typical order · ${money(m.typical_total)}</p>` : ""}
 ${me.usual ? `<h3>${esc(me.usual.restaurant)}</h3><p>${esc(me.usual.items.join(", "))} · ${money(me.usual.total)} · ${me.usual.eta_minutes} min</p>${primary("suggest", "Review my usual", "My usual")}` : ""}
 <button class="setting" data-act="profile">Edit memory preferences</button>
 <button class="setting" data-act="forget">Forget past choices and clear chats</button><small>Order history, saved restaurants, diet and allergies stay on your account.</small>`,
  );
}
function account() {
  if (me.guest) return guestAccount();
  panel(
    "account",
    "My account",
    "<h3>" +
      esc(me.profile.full_name || me.profile.city) +
      '</h3><p class="muted">' +
      esc(me.email) +
      " · " +
      esc(diets[me.profile.diet]) +
      " · " +
      money(me.profile.budget) +
      " budget</p>" +
      [
        ["orders", "receipt-text", "My orders"],
        ["backupCode", "shield-check", "Account recovery"],
        ["saved", "heart", "Saved restaurants"],
        ["profile", "sliders-horizontal", "Food preferences"],
        ["memory", "sparkles", "Genie memory"],
        ["group", "users-round", "Group order"],
        ["address", "map-pin", "Delivery address"],
        ["logout", "log-out", "Sign out"],
      ]
        .map(
          ([act, s, label]) =>
            '<button class="setting" data-act="' +
            act +
            '">' +
            icon(s) +
            label +
            icon("chevron-right") +
            "</button>",
        )
        .join(""),
  );
}
function options(dict, current) {
  return Object.entries(dict)
    .map(
      ([k, v]) =>
        '<option value="' +
        esc(k) +
        '" ' +
        (current === k ? "selected" : "") +
        ">" +
        esc(v) +
        "</option>",
    )
    .join("");
}
async function editProfile(back = "", locationOnly = false) {
  cityCenters ??= await api("cities");
  const cities = Object.keys(cityCenters);
  returnTo = back;
  const p = me.profile;
  let coords = { lat: p.lat, lng: p.lng };
  panel(
    "profile",
    locationOnly ? "Delivery location" : "Food preferences",
    `<form class="form" id="prefForm">
       ${me.addresses?.length ? `<label>Saved addresses<select id="book"><option value="">Choose an address</option>${me.addresses.map((a, i) => `<option value="${i}">${esc(a.address)} · ${esc(a.city)}</option>`).join("")}</select></label><button id="forgetAddress" type="button" class="link" hidden>Remove selected address</button><small>Saving sets your default delivery address.</small>` : ""}
       <label>Find your city<input type="search" id="cityFilter" placeholder="Search ${cities.length} cities, e.g. Vizag" autocomplete="off"></label>
       <label>City<select required name="city">${options(Object.fromEntries(cities.map((v) => [v, v])), p.city)}</select></label>
       <label>House, street or landmark<input name="address" autocomplete="address-line1" placeholder="12, Lake Road" maxlength="300" value="${esc(p.address)}" ${back ? "required" : ""}></label>
       <div class="addressParts">
         <label>Locality<input name="locality" autocomplete="address-line2" maxlength="100" placeholder="Area" value="${esc(p.locality)}"></label>
         <label>PIN code<input name="pin" autocomplete="postal-code" inputmode="numeric" pattern="[1-9][0-9]{5}" title="Enter a six-digit Indian PIN code" maxlength="6" placeholder="6 digits" value="${esc(p.pin)}"></label>
       </div>
       <small>Use a sample address. Locality and PIN are optional.</small>
       <button type="button" id="locate" class="link">${icon("locate-fixed")}
         ${coords.lat != null ? "Update GPS location" : "Use GPS for delivery estimates"}
       </button>
       <small id="gpsStatus" role="status">${coords.lat != null ? "Using GPS for estimates. Editing the address resets GPS." : "Estimates use the city centre. You can enter an address without GPS."}</small>` +
      '<div class="form" ' +
      (locationOnly ? "hidden" : "") +
      '><label>Diet<select name="diet">' +
      options(diets, p.diet) +
      '</select></label><label>Default budget (₹)<input name="budget" type="number" min="1" max="100000" value="' +
      p.budget +
      '" required></label><fieldset><legend>Exclude allergens</legend><div class="pills">' +
      Object.entries(allergens)
        .map(
          ([k, v]) =>
            '<label><input type="checkbox" name="allergy" value="' +
            k +
            '" ' +
            (p.allergens.includes(k) ? "checked" : "") +
            ">" +
            v +
            "</label>",
        )
        .join("") +
      "</div></fieldset><small>Filters rely on menu labels. Cross-contact cannot be verified.</small></div></form>",
    '<button class="primary" form="prefForm">Save ' +
      (locationOnly ? "location" : "preferences") +
      "</button>",
  );
  const form = $("prefForm");
  const fields = form.elements;
  const prefs = fields.diet.closest(".form");
  prefs.insertAdjacentHTML(
    "afterbegin",
    `<label>Full name<input name="full_name" autocomplete="name" value="${esc(p.full_name)}" maxlength="100"></label><label>Phone<input name="phone" autocomplete="tel" type="tel" maxlength="19" value="${esc(p.phone)}"></label><label>Favourite meal<input name="meal_preference" maxlength="64" value="${esc(p.meal_preference)}" placeholder="e.g. Dosa"></label><label>Spice preference<select name="spice"><option value="">Any</option>${[0, 1, 2, 3, 4, 5].map((n) => `<option value="${n}" ${p.spice === n ? "selected" : ""}>${n} ${n === 0 ? " · mild" : n === 5 ? " · hottest" : ""}</option>`).join("")}</select></label><label><input type="checkbox" name="memory" ${p.memory_enabled === false ? "" : "checked"}> Remember past choices</label>`,
  );
  if ($("book")) {
    $("book").onchange = () => {
      const a = me.addresses[$("book").value];
      $("forgetAddress").hidden = !a;
      if (!a) return;
      // A previous city search may have removed this city from the select.
      $("cityFilter").value = "";
      fields.city.innerHTML = options(
        Object.fromEntries(cities.map((v) => [v, v])),
        a.city,
      );
      changeCity();
      for (const key of ["address", "locality", "pin"])
        fields[key].value = a[key] || "";
      coords = { lat: a.lat, lng: a.lng };
      $("locate").textContent =
        a.lat == null
          ? "Use GPS for delivery estimates"
          : "Update GPS location";
      $("gpsStatus").textContent =
        a.lat == null
          ? "Estimates use the city centre."
          : "Using saved coordinates.";
    };
    $("forgetAddress").onclick = () =>
      exclusive(async () => {
        if (!confirm("Remove this saved address?")) return;
        await api("addresses/" + $("book").value, undefined, "DELETE");
        await sync();
        await loadCatalog();
        await editProfile(back, locationOnly);
      });
  }
  const drafts = new Map();
  let selectedCity = p.city;
  const list = Object.keys(cityCenters);
  const aliases = {
    Bengaluru: "bangalore",
    Visakhapatnam: "vizag",
    Gurugram: "gurgaon",
    Mysuru: "mysore",
    Mumbai: "bombay",
    Delhi: "new delhi",
    Rajahmundry: "rajamahendravaram",
  };
  let locationVersion = 0;
  const resetGPS = () => {
    locationVersion++;
    coords = { lat: null, lng: null };
    $("locate").textContent = "Use GPS for delivery estimates";
    $("gpsStatus").textContent =
      "Estimates use the city centre. You can enter an address without GPS.";
  };
  for (const field of ["address", "locality", "pin"])
    fields[field].oninput = resetGPS;
  function changeCity() {
    if (selectedCity)
      drafts.set(selectedCity, {
        address: fields.address.value,
        locality: fields.locality.value,
        pin: fields.pin.value,
        coords,
      });
    selectedCity = fields.city.value;
    const saved = drafts.get(selectedCity);
    fields.address.value = saved?.address || "";
    fields.locality.value = saved?.locality || "";
    fields.pin.value = saved?.pin || "";
    resetGPS();
    if (saved?.coords.lat != null) {
      coords = saved.coords;
      $("locate").textContent = "Update GPS location";
      $("gpsStatus").textContent =
        "Using GPS for estimates. Editing the address resets GPS.";
    }
  }
  fields.city.onchange = changeCity;
  $("cityFilter").oninput = (event) => {
    const term = event.target.value.trim().toLowerCase();
    const choices = list.filter(
      (city) =>
        city.toLowerCase().includes(term) || aliases[city]?.includes(term),
    );
    const selected = fields.city.value || p.city;
    fields.city.innerHTML = options(
      Object.fromEntries(choices.map((c) => [c, c])),
      selected,
    );
    if (!choices.length)
      fields.city.innerHTML = '<option value="">No matching city</option>';
    if (fields.city.value !== selectedCity) changeCity();
  };
  $("locate").onclick = () => {
    if (!navigator.geolocation || !window.isSecureContext)
      return notify("GPS unavailable. Enter your address manually.");
    const city = fields.city.value;
    if (!city) return notify("Choose a city first.");
    const version = ++locationVersion;
    $("gpsStatus").textContent = "Checking your location…";
    navigator.geolocation.getCurrentPosition(
      ({ coords: c }) => {
        if (!form.isConnected || locationVersion !== version) return;
        const [lat, lng] = cityCenters[city];
        const distance =
          111 *
          Math.hypot(
            lat - c.latitude,
            (lng - c.longitude) * Math.cos((lat * Math.PI) / 180),
          );
        if (distance > 55) {
          resetGPS();
          return notify(
            "GPS is too far from " +
              city +
              ". Check your city or enter an address manually.",
          );
        }
        coords = { lat: c.latitude, lng: c.longitude };
        $("locate").textContent = "Update GPS location";
        $("gpsStatus").textContent =
          "Using GPS for estimates. Editing the address resets GPS.";
      },
      () => {
        if (locationVersion !== version || !form.isConnected) return;
        resetGPS();
        notify("No GPS access. Enter your address manually.");
      },
      { timeout: 8000 },
    );
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const next = {
      ...coords,
      full_name: data.get("full_name"),
      phone: data.get("phone"),
      memory_enabled: data.has("memory"),
      meal_preference: data.get("meal_preference"),
      spice: data.get("spice") === "" ? null : +data.get("spice"),
      city: data.get("city"),
      address: data.get("address").trim(),
      locality: data.get("locality").trim(),
      pin: data.get("pin").trim(),
      diet: data.get("diet"),
      budget: +data.get("budget"),
      allergens: data.getAll("allergy"),
    };
    if (!next.address && (returnTo || next.locality || next.pin))
      return notify("Enter a house, street or landmark.");
    exclusive(async () => {
      if (!token) session((await api("guest", next)).token);
      else
        try {
          await api("profile", next, "PUT");
        } catch (err) {
          if (err.status !== 409) throw err;
          if (!confirm(err.message)) return;
          await api("profile?clear=true", next, "PUT");
        }
      chatConfirm = false;
      cartPreview = null;
      await sync();
      if (p.city !== next.city || !locationOnly) {
        filters = initialFilters();
        $("query").value = "";
      }
      await loadCatalog();
      if (sharedCode) return joinOrder();
      if (returnTo === "cart" && me.cart.items.length) showCart();
      else if (returnTo === "chat" && me.cart.items.length)
        await send("preview");
      else {
        $("panel").close();
        notify(locationOnly ? "Delivery location saved" : "Preferences saved");
      }
    });
  };
}
function showFilters() {
  draftOptions = { ...filters };
  const cuisines = ["", ...new Set(catalog.map((r) => r.cuisine))];
  const group = (key, title, rows) =>
    "<fieldset><legend>" +
    title +
    '</legend><div class="pills">' +
    rows
      .map(
        ([v, label]) =>
          '<button data-act="option" data-key="' +
          key +
          '" data-id="' +
          esc(v) +
          '" aria-pressed="' +
          (draftOptions[key] === v) +
          '">' +
          esc(label) +
          "</button>",
      )
      .join("") +
    "</div></fieldset>";
  panel(
    "filters",
    "Filters",
    '<div class="form">' +
      (["veg", "jain"].includes(me.profile.diet)
        ? `<small>${esc(diets[me.profile.diet])} preferences apply to every result.</small>`
        : group("veg", "Food preference", [
            [false, "All eligible dishes"],
            [true, "Veg only"],
          ])) +
      group("price", "Price per dish", [
        [0, "Any price"],
        [150, "Up to ₹150"],
        [198, "Under ₹199"],
        [300, "Up to ₹300"],
        [500, "Up to ₹500"],
      ]) +
      group("time", "Delivery time", [
        [0, "Any time"],
        [30, "Within 30 min"],
        [45, "Within 45 min"],
      ]) +
      group("near", "Distance from " + estimateOrigin(), [
        [0, "Any distance"],
        [3, "Within 3 km"],
        [5, "Within 5 km"],
        [10, "Within 10 km"],
      ]) +
      group("rating", "Restaurant rating", [
        [0, "All ratings"],
        [4, "4.0+"],
        [4.5, "4.5+"],
      ]) +
      group(
        "cuisine",
        "Cuisine",
        cuisines.map((v) => [v, v || "All cuisines"]),
      ) +
      '<button class="setting" data-act="profile">' +
      icon("leaf") +
      "Diet and allergens" +
      icon("chevron-right") +
      "</button></div>",
    '<div class="between"><button data-act="clearFilters">Reset</button>' +
      primary("applyFilters", "Apply filters") +
      "</div>",
  );
}
function showSort() {
  panel(
    "sort",
    "Sort by",
    Object.keys(bySort)
      .map(
        (v) =>
          '<button class="setting" data-act="sortOption" data-id="' +
          v +
          '">' +
          v +
          (filters.sort === v ? icon("check") : "") +
          "</button>",
      )
      .join(""),
  );
}
function showChat() {
  panel(
    "chat",
    '<span class="genie"><img width="36" height="36" src="/static/mark.svg" alt=""> Ask Genie</span>',
    '<p id="modeLabel" class="tiny">' +
      (me.offline === false
        ? "AI planner available"
        : "Offline mode · Local ordering assistant") +
      '</p><div class="between"><small>' +
      esc(me.profile.city) +
      " · " +
      esc(filters.veg ? "Vegetarian" : diets[me.profile.diet]) +
      " · " +
      money(me.profile.budget) +
      '</small><button class="link" data-act="profile">Edit</button></div><div id="messages" aria-live="polite"></div>',
    '<div id="basket"></div><form class="ask" id="chatForm"><input id="chatText" maxlength="800" aria-label="Message Genie" placeholder="Tell me what you’re craving…" autocomplete="off">' +
      (Voice
        ? '<button type="button" class="voice" data-act="mic" data-id="chatText" aria-label="Start voice input">' +
          icon("mic") +
          "</button>"
        : "") +
      '<button class="send" aria-label="Send message">' +
      icon("arrow-right") +
      '</button></form><div class="between tiny"><span>Simulated delivery</span><select id="speechLanguage" aria-label="Voice language"><option value="en-IN">English</option><option value="hi-IN">हिन्दी</option><option value="te-IN">తెలుగు</option></select><button data-act="stopSpeaking">Stop</button><button id="audio" data-act="sound">' +
      icon(replyAudio ? "volume-2" : "volume-x") +
      (replyAudio ? "Audio on" : "Audio off") +
      "</button></div>",
  );
  $("panelBody").insertAdjacentHTML(
    "beforeend",
    '<aside id="liveCart"></aside>',
  );
  $("speechLanguage").value = store.getItem("speech-language") || "en-IN";
  $("speechLanguage").onchange = () =>
    store.setItem("speech-language", $("speechLanguage").value);
  if (!window.speechSynthesis) {
    $("audio").disabled = true;
    $("audio").textContent = "Audio unavailable";
    one("[data-act=stopSpeaking]").hidden = true;
  }
  $("chatForm").onsubmit = (e) => {
    e.preventDefault();
    if ($("chatText").value.trim() && !busyChat)
      send($("chatText").value.trim()).catch(fail);
  };
  drawChat();
}
function swapDetails(d) {
  if (!d.swap) return "";
  const delta = d.swap.price_change;
  const cost = delta
    ? money(Math.abs(delta)) + (delta > 0 ? " more" : " less")
    : "Same price";
  return (
    '<small class="swapDetails">' +
    (d.swap.restaurant_change ? "New restaurant · " : "") +
    esc(cost) +
    " · Spice " +
    esc(d.spice_level) +
    "/5</small>"
  );
}
function picksMarkup(message, active) {
  if (!message.picks?.length) return "";
  return (
    '<div class="picks">' +
    message.picks
      .map(
        (d, i) =>
          '<button class="pickOption" data-act="pickOption" data-id="' +
          (i + 1) +
          '" ' +
          (!active ? "disabled" : "") +
          ">" +
          photo(d) +
          "<span><b>" +
          (i + 1) +
          ". " +
          (d.portions > 1 ? d.portions + " × " : "") +
          esc(d.name) +
          "</b><small>" +
          esc(d.restaurant) +
          " · ★ " +
          d.rating.toFixed(1) +
          '</small><span class="facts">' +
          money(d.price * d.portions) +
          " · " +
          d.eta_minutes +
          " min · " +
          esc({ veg: "Veg", egg: "Egg", nonveg: "Non-veg" }[d.veg_type]) +
          "</span>" +
          swapDetails(d) +
          "</span>" +
          icon(d.swap ? "arrow-right" : "plus") +
          "</button>",
      )
      .join("") +
    "</div>"
  );
}
function checkMarkup(m) {
  return m.checks?.length
    ? '<div class="checks">' +
        m.checks
          .map(
            (c) =>
              (c.includes("above") ? '<span class="overLimit">' : "<span>") +
              icon(
                c.includes("above")
                  ? "info"
                  : c.includes("min")
                    ? "clock"
                    : "check",
              ) +
              esc(c) +
              "</span>",
          )
          .join("") +
        "</div>"
    : "";
}
function drawChat() {
  if (current !== "chat") return;
  $("liveCart").innerHTML =
    `<h2>My cart</h2>${me.cart.items.length ? `<p>${esc(me.cart.restaurant_name)}</p>${lines(me.cart.items)}${summary(me.cart)}${primary("cart", "Review cart")}` : '<p class="muted">Food you add appears here.</p>'}<p class="tiny">Delivery is simulated. Menu labels cannot rule out kitchen cross-contact.</p>`;
  const log = $("messages");
  const opened = new Set(
    [...log.querySelectorAll("details[open]")].map((d) => d.dataset.step),
  );
  const lastReply = chat.findLast((m) => !m.tracking);
  log.innerHTML =
    '<p class="bubble">Tell me a dish, budget or delivery time. I’ll show the cart before you order.</p>' +
    chat
      .map(
        (m, index) =>
          (m.tools?.length
            ? '<details data-step="' +
              index +
              '" ' +
              (opened.has(String(index)) ? "open" : "") +
              "><summary>" +
              m.tools.length +
              " tool " +
              (m.tools.length === 1 ? "call" : "calls") +
              "</summary>" +
              m.tools
                .map(
                  (t) =>
                    "<div><code>" +
                    esc(t.name) +
                    "</code>" +
                    esc(t.summary) +
                    " · " +
                    esc(t.status || "ok") +
                    (Object.keys(t.inputs || {}).length
                      ? "<small>" + esc(JSON.stringify(t.inputs)) + "</small>"
                      : "") +
                    "</div>",
                )
                .join("") +
              "</details>"
            : "") +
          '<p class="bubble ' +
          (m.user ? "user" : m.tracking ? "trackingUpdate" : "") +
          '">' +
          esc(m.text || "Finding a match…") +
          "</p>" +
          checkMarkup(m) +
          picksMarkup(m, m === lastReply && !busyChat),
      )
      .join("");
  const action = (label, t) =>
    '<button data-act="suggest" data-id="' +
    esc(t) +
    '">' +
    label +
    "</button>";
  if (chatConfirm && me.cart.items.length) {
    log.insertAdjacentHTML(
      "beforeend",
      '<div class="chatItems">' + lines(me.cart.items) + "</div>",
    );
  }
  const picks = lastReply?.picks;
  if (!busyChat && picks?.length > 1) {
    const varied = (key) => new Set(picks.map((d) => d[key])).size > 1;
    log.insertAdjacentHTML(
      "beforeend",
      '<div class="quick">' +
        (varied("eta_minutes")
          ? action("Pick fastest", "the fastest one")
          : "") +
        (varied("price") ? action("Pick cheapest", "the cheapest one") : "") +
        (varied("rating")
          ? action("Pick top rated", "the highest rated one")
          : "") +
        "</div>",
    );
  }
  if (!busyChat && !picks?.length) {
    log.insertAdjacentHTML(
      "beforeend",
      '<div class="quick">' +
        (chatConfirm
          ? (me.second
              ? action("Confirm " + money(me.cart.total), "confirm total")
              : action("Yes, confirm", "yes")) +
            action("No, pause", "no") +
            (me.cart.items.length === 1 && !me.second
              ? action("Make it two", "make it two") +
                action("Less spicy", "something less spicy")
              : "")
          : me.cart.items.length
            ? action("Make it two", "make it two") +
              action("Less spicy", "something less spicy") +
              action("Preview", "preview")
            : action("Spicy under ₹300", "Spicy under ₹300") +
              action(
                mealTime().title + " picks",
                "Show me " + mealTime().title.toLowerCase() + " picks",
              ) +
              (!chat.length
                ? action("Dinner in 25 min", "Find dinner in 25 minutes") +
                  action("Jain-friendly", "Something Jain-friendly") +
                  action("Two meals under ₹500", "Two meals under ₹500") +
                  action(
                    "Mujhe spicy biryani chahiye",
                    "Mujhe spicy biryani chahiye",
                  )
                : "") +
              (me.usual
                ? action(
                    "My usual from " + esc(me.usual.restaurant),
                    "My usual",
                  )
                : "")) +
        "</div>",
    );
  }
  $("basket").innerHTML = me.cart.items.length
    ? '<button data-act="cart">' +
      icon("shopping-bag") +
      "View cart · " +
      money(me.cart.total) +
      icon("chevron-right") +
      "</button>"
    : "";
  one("#chatForm .send").disabled = busyChat;
  $("content").scrollTop = $("content").scrollHeight;
}
async function send(text) {
  if (busyChat) return;
  if (!text) return showChat();
  if (
    ["yes", "yes please", "confirm", "haan", "han", "haan ji"].includes(
      text
        .toLowerCase()
        .trim()
        .replace(/[.!?]+$/, ""),
    ) &&
    chatConfirm &&
    !me.profile.address.trim()
  )
    return editProfile("chat", true);
  busyChat = true;
  chatConfirm = false;
  const response = { tools: [], text: "" };
  chat.push({ user: true, text }, response);
  if (current !== "chat") showChat();
  else {
    $("chatText").value = "";
    drawChat();
  }
  try {
    await ensureSession();
    const r = await api("chat", { text, veg_only: filters.veg });
    let buffer = "";
    for await (const part of r.body.pipeThrough(new TextDecoderStream())) {
      const lines = (buffer + part).split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const msg = JSON.parse(line);
        if (msg.tool)
          response.tools.push({
            ...msg,
            name: msg.tool,
            summary: msg.summary || "",
          });
        if (msg.offline && $("modeLabel"))
          $("modeLabel").textContent =
            "Offline mode · Local ordering assistant";
        if (msg.picks)
          Object.assign(response, {
            picks: msg.picks,
            checks: msg.checks,
            approval: msg.approval,
          });
        if (msg.word) response.text += msg.word;
      }
      drawChat();
    }
    await sync();
    watchOrders();
    chatConfirm = me.cart.items.length > 0 && response.approval;
    if (replyAudio && window.speechSynthesis) {
      const utterance = new SpeechSynthesisUtterance(
        response.text +
          " " +
          (response.picks || [])
            .map(
              (p, i) =>
                i +
                1 +
                ". " +
                p.name +
                ", " +
                p.portions * p.price +
                " rupees, " +
                p.eta_minutes +
                " minutes.",
            )
            .join(" "),
      );
      utterance.lang = store.getItem("speech-language") || "en-IN";
      speechSynthesis.speak(utterance);
    }
  } catch (e) {
    response.text = e.message;
    await sync();
  } finally {
    busyChat = false;
    drawChat();
  }
}
function dictate(id) {
  const input = $(id);
  if (!Voice || !window.isSecureContext) {
    input.focus();
    return notify(
      "Voice needs a supported browser on HTTPS or localhost. You can type here.",
    );
  }
  if (recognition) {
    recognition.stop();
    return;
  }
  const button = one('[data-act="mic"][data-id="' + id + '"]');
  const label = button.getAttribute("aria-label");
  const mic = new Voice();
  recognition = mic;
  mic.lang = store.getItem("speech-language") || "en-IN";
  mic.interimResults = false;
  button.classList.add("listening");
  button.setAttribute("aria-label", "Stop listening");
  button.setAttribute("aria-pressed", "true");
  const finish = () => {
    if (recognition !== mic) return;
    clearTimeout(timeout);
    recognition = null;
    button.classList.remove("listening");
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-pressed", "false");
  };
  const timeout = setTimeout(() => {
    finish();
    mic.abort();
    notify("No speech detected. Try again or type your search.");
  }, 15000);
  mic.onresult = (e) => {
    if (recognition !== mic || !input.isConnected) return;
    const text = e.results[e.resultIndex || 0][0].transcript.trim();
    input.value = id === "query" ? text.replace(/[.,!?]+$/, "") : text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    if (id !== "query") input.focus();
    else searchNow();
    finish();
  };
  mic.onerror = (event) => {
    if (recognition !== mic) return;
    finish();
    if (event.error === "aborted") return;
    const messages = {
      "not-allowed":
        "Microphone blocked. Allow it in site settings or type here.",
      "no-speech": "No speech detected. Try again.",
      "audio-capture": "No microphone detected. You can type here.",
      network: "Voice service unavailable. Check your connection or type here.",
    };
    notify(
      messages[event.error] || "Voice input unavailable. Try typing here.",
    );
    input.focus();
  };
  mic.onend = finish;
  try {
    mic.start();
  } catch {
    finish();
    input.focus();
    notify("Couldn’t start your microphone. You can type here.");
  }
}
function fail(e) {
  notify(e.message || "Please try again.");
}
async function exclusive(op) {
  if (pending) return;
  pending = true;
  const loadingTimer = setTimeout(
    () => document.body.classList.add("working"),
    350,
  );
  try {
    await op();
  } catch (e) {
    fail(e);
  } finally {
    clearTimeout(loadingTimer);
    document.body.classList.remove("working");
    pending = false;
  }
}
// An invitation is deliberately separate from the signed-in account token.
let sharedCode = location.hash.match(/^#join=([\w-]{43})$/)?.[1],
  guestMenu = null,
  groupTimer = null;
const groupKey = () => "invite-" + me.group.expires;
const groupButton = (rid) =>
  '<button class="joinLine" data-act="group" data-id="' +
  rid +
  '">' +
  icon("users-round") +
  (me.group ? "Manage group order" : "Start a group order") +
  icon("chevron-right") +
  "</button>";
async function groupPanel(rid = "") {
  if (sharedCode && !rid) return joinOrder();
  await sync();
  if (me.group) {
    const code = store.getItem(groupKey());
    const r = findRestaurant(me.group.rid);
    const link = location.origin + "/#join=" + code;
    const stamp = new Date(me.group.expires * 1000).toLocaleTimeString(
      "en-IN",
      { hour: "numeric", minute: "2-digit" },
    );
    panel(
      "host",
      "Group order",
      '<div class="ticket"><span class="eyebrow">' +
        icon("users-round") +
        " YOU’RE HOSTING</span><h2>" +
        esc(r?.name) +
        "</h2><p>" +
        esc(me.profile.city) +
        " · Open until " +
        esc(stamp) +
        "</p></div>" +
        (code
          ? '<div class="invitation"><label for="shareUrl">Invite friends</label><div class="flex"><input id="shareUrl" readonly value="' +
            esc(link) +
            '"><button class="round" aria-label="Copy link" data-act="copy">' +
            icon("copy") +
            "</button></div>" +
            '<button data-act="copy" class="primary">' +
            icon("link") +
            "Copy invite link</button></div>"
          : primary("renew", "Create a fresh link", me.group.rid)) +
        '<p class="tiny">Anyone with the link can add dishes until it closes. Only you can approve the order. Every change needs a fresh review.</p><div id="hostCart"></div><button data-act="finish" class="link">Close link and keep cart</button>',
      '<div class="flex"><button data-act="menu" class="link" data-id="' +
        me.group.rid +
        '">Add food</button>' +
        primary("cart", "View cart") +
        "</div>",
    );
    hostCart();
    watchGroup();
    return;
  }
  const locked = me.cart.items[0]?.restaurant_id;
  const choices = catalog.filter(
    (r) => (!locked || r.id === locked) && (!rid || rid === r.id),
  );
  panel(
    "selectGroup",
    "Group order",
    '<div class="ticket"><span class="eyebrow">' +
      icon("users-round") +
      " ONE SHARED CART</span><h2>Bring your people.</h2><p>Pick a restaurant and share a 30-minute invite. Everyone adds their own dishes. You review and confirm.</p></div>" +
      "<h3>" +
      (locked ? "Your current restaurant" : "Choose a restaurant") +
      "</h3>" +
      (choices
        .map(
          (r) =>
            '<button class="groupPlace" data-act="begin" data-id="' +
            r.id +
            '">' +
            photo(r.matches[0]) +
            "<span>" +
            esc(r.name) +
            "<small>" +
            esc(r.cuisine) +
            " · " +
            eta(r) +
            " min</small></span>" +
            icon("chevron-right") +
            "</button>",
        )
        .join("") ||
        '<p class="muted">Use the restaurant in your cart or change your filters first.</p>'),
  );
}
function hostCart() {
  if (!$("hostCart") || !me.group) return;
  $("hostCart").innerHTML =
    '<div class="between"><h3>Shared cart</h3><b>' +
    money(me.cart.total) +
    "</b></div><small>" +
    me.group.added +
    (me.group.added === 1 ? " portion" : " portions") +
    " added by link</small>" +
    groupSummary(me.group) +
    lines(me.cart.items);
}
async function beginGroup(rid) {
  await ensureSession();
  const r = await api("groups/start/" + rid, {});
  me.group = r.group;
  store.setItem(groupKey(), r.code);
  await groupPanel();
}
async function watchGroup() {
  clearTimeout(groupTimer);
  if (!me.group || !token) return;
  groupTimer = setTimeout(async () => {
    try {
      if (document.hidden || busyChat || pending) return;
      const old = me.group?.revision,
        sessionAtStart = token;
      const info = await api("me");
      if (sessionAtStart !== token || pending || busyChat) return;
      if (!info.group) {
        me.group = null;
        renderHeader();
        if (current === "host") await groupPanel();
        return;
      }
      if (old !== info.group.revision) {
        me = info;
        renderHeader();
        chatConfirm = false;
        cartPreview = null;
        if (current === "host") hostCart();
        if (!current) {
          const oldLimit = limit;
          render();
          if (dishView && oldLimit > limit) {
            limit = oldLimit;
            showMeals();
          }
          return;
        }
        if (current === "menu") menuItems();
        if (current === "review" || current === "cart") showCart();
        if (current === "chat") drawChat();
        notify("Shared cart updated. Review the new total.");
      }
    } catch (err) {
      if (current === "host") fail(err);
    } finally {
      watchGroup();
    }
  }, 5000);
}
let inviteTimer;
function groupSummary(g) {
  return `<div class="groupBill">${g.participants.map((m) => `<div class="between">${esc(m.name)} <b>${money(m.subtotal)}</b></div>`).join("")}<div class="between"><strong>Total</strong><strong>${money(g.total)}</strong></div></div>`;
}
async function joinOrder(dish_id, quantity, alias, poll = false) {
  clearTimeout(inviteTimer);
  const previously = guestMenu;
  const scroll = $("content")?.scrollTop || 0;
  await ensureSession();
  try {
    guestMenu = await api("groups/visit", {
      code: sharedCode,
      dish_id,
      quantity,
      alias,
    });
  } catch (err) {
    if (err.status === 410) {
      leaveInvite();
      return panel(
        "closed",
        "Group order",
        empty(
          "clock",
          "Invitation closed",
          "Ask the host for another link.",
          "close",
          "Got it",
        ),
      );
    }
    throw err;
  }
  const g = guestMenu;
  if (poll && current !== "guestMenu") return;
  inviteTimer = setTimeout(() => {
    if (current === "guestMenu" && !pending)
      joinOrder(undefined, undefined, undefined, true).catch(fail);
  }, 6000);
  if (
    poll &&
    g.revision === previously?.revision &&
    g.total === previously?.total
  )
    return;
  panel(
    "guestMenu",
    "Join group order",
    '<div class="ticket"><span class="eyebrow">' +
      icon("users-round") +
      " GROUP INVITATION</span><h2>" +
      esc(g.name) +
      "</h2><p>" +
      esc(g.city) +
      ' · <span id="groupCount">' +
      g.count +
      (g.count === 1 ? " portion" : " portions") +
      " in the group cart</span></p></div>" +
      groupSummary(g) +
      `<button class="setting" data-act="alias">${icon("pencil")}${esc(g.alias)} · Edit display name</button>` +
      '<p class="muted">Edit your own portions. Only the host can approve checkout.</p><button data-act="profile" class="setting">' +
      icon("leaf") +
      "Diet and allergens" +
      icon("chevron-right") +
      "</button>" +
      (g.items
        .map(
          (d) =>
            '<div class="dish"><div><span class="rowinfo"><i class="foodtype ' +
            d.veg_type +
            '"></i>' +
            esc(d.veg_type) +
            " · " +
            d.eta_minutes +
            " min</span><h3>" +
            esc(d.name) +
            "</h3>" +
            money(d.price) +
            (d.allergens.length
              ? '<p class="tiny">Contains ' +
                d.allergens.map((a) => esc(allergens[a])).join(", ") +
                "</p>"
              : "") +
            '</div><div class="product">' +
            photo(d) +
            (g.mine[d.id]
              ? stepper({ ...d, quantity: g.mine[d.id] })
                  .replaceAll('data-act="minus"', 'data-act="groupMinus"')
                  .replaceAll('data-act="plus"', 'data-act="groupPlus"')
              : `<button class="add" data-act="contribute" data-id="${d.id}">${icon("plus")}Add</button>`) +
            "</div></div>",
        )
        .join("") || '<p class="muted">No dishes match both profiles.</p>'),
    primary("leave", "Done"),
  );
  if (dish_id || alias || poll) $("content").scrollTop = scroll;
}
function leaveInvite() {
  sharedCode = null;
  guestMenu = null;
  history.replaceState(null, "", location.pathname + location.search);
  $("panel").close();
}

async function handle(act, id, b) {
  switch (act) {
    case "clearCart":
      if (confirm("Clear the whole cart and close any open invitation?")) {
        await tool("clear_cart");
        await sync();
        cartPreview = null;
        chatConfirm = false;
        return showCart();
      }
      return;
    case "recover":
      return recoveryForm(features.email_recovery === false ? "code" : "email");
    case "backupCode":
      return recoveryForm("backup");
    case "useCode":
      return recoveryForm("code");
    case "memory":
      return memoryPanel();
    case "forget":
      if (
        token &&
        confirm("Forget remembered orders and clear chat history?")
      ) {
        await api("memory", undefined, "DELETE");
        chat = [];
        chatConfirm = false;
        await sync();
        memoryPanel();
      }
      return;
    case "stopSpeaking":
      window.speechSynthesis?.cancel();
      return;
    case "home":
      dishView = false;
      return reset();
    case "search":
      focusSearch();
      return;
    case "openPlace":
      $("query").value = [
        displayName(findRestaurant(id).name),
        parseQuery($("query").value).limits,
      ]
        .join(" ")
        .trim();
      rememberSearch();
      searchNow();
      return showMenu(id);
    case "clearRecent":
      store.removeItem("recent-" + (me.user_id || "guest"));
      return focusSearch();
    case "recent":
      $("query").value = id;
      searchNow();
      rememberSearch();
      return;
    case "fastFilter": {
      const value = shortcuts[id];
      filters[id] = filters[id] === value ? initialFilters()[id] : value;
      return render();
    }
    case "allRestaurants":
      allRestaurants = true;
      render();
      return $("grid")
        .children[8]?.querySelector("button")
        ?.focus({ preventScroll: true });
    case "allMeals":
      dishView = true;
      return reveal();
    case "places":
    case "meals":
      dishView = act === "meals";
      return render();
    case "moreMeals":
      limit += 12;
      showMeals();
      return $("grid").children[limit - 12].focus({ preventScroll: true });
    case "compare":
      return compareMeals();
    case "focusMeal": {
      const item = rankedMeals().find(({ d }) => d.id === id);
      if (!item) return notify("Refresh your picks to see available dishes.");
      showMenu(item.r.id);
      $("menuSearch").value = menuQuery = item.d.name;
      return menuItems();
    }
    case "another":
    case "fewer":
      people = Math.max(2, Math.min(20, people + (act === "another" ? 1 : -1)));
      b.closest(".split").outerHTML = splitBill(me.cart.total);
      return;
    case "pickOption":
      return send("Option " + id);
    case "group":
      return groupPanel(id);
    case "renew":
    case "begin":
      return beginGroup(id);
    case "finish":
      await api("groups/current", undefined, "DELETE");
      if (me.group) store.removeItem(groupKey());
      await sync();
      watchGroup();
      return showCart();
    case "copy":
      try {
        await navigator.clipboard.writeText($("shareUrl").value);
        notify("Group link copied");
      } catch {
        $("shareUrl").select();
        notify("Select Copy to share this link");
      }
      return;
    case "leave":
      return leaveInvite();
    case "alias": {
      const name = prompt(
        "Group display name (visible to the group)",
        guestMenu.alias,
      );
      if (name) return joinOrder(undefined, undefined, name);
      return;
    }
    case "groupPlus":
    case "groupMinus":
      return joinOrder(id, guestMenu.mine[id] + (act === "groupPlus" ? 1 : -1));
    case "contribute":
      return joinOrder(id);
    case "reload":
      return start();
    case "prev":
    case "next":
      return $("rail").scrollBy({
        left: (act === "next" ? 1 : -1) * $("rail").clientWidth * 0.7,
        behavior: reducedMotion.matches ? "instant" : "smooth",
      });
    case "dish":
      dishView = true;
      filters.dish = filters.dish === id ? "" : id;
      return reveal();
    case "veg":
      filters.veg = !filters.veg;
      return render();
    case "drop":
      filters[id] = initialFilters()[id];
      return render();
    case "clearQuery":
      $("query").value = "";
      return searchNow();
    case "allPlaces":
      filters = initialFilters();
      return render();
    case "reset":
      return reset();
    case "sort":
      return showSort();
    case "sortOption":
      filters.sort = id;
      $("panel").close();
      return render();
    case "filters":
      return showFilters();
    case "option": {
      const k = b.dataset.key;
      draftOptions[k] =
        k === "cuisine" ? id : k === "veg" ? id === "true" : Number(id);
      b.parentElement
        .querySelectorAll("button")
        .forEach((v) => v.setAttribute("aria-pressed", v === b));
      return;
    }
    case "clearFilters":
      draftOptions = { ...initialFilters(), saved: filters.saved };
      break;
    case "applyFilters":
      break;
    case "continueGuest":
      store.setItem("browse-as-guest", "yes");
      return enterStore(true);
    case "member":
      return account();
    case "login":
      return showAuth();
    case "signup":
      return showAuth(true);
    case "logout":
      if (me.group) await api("groups/current", undefined, "DELETE");
      await api("logout", {});
      session(null);
      store.removeItem("browse-as-guest");
      store.removeItem("remember-guest");
      store.removeItem("checkout-id");
      history.replaceState(null, "", location.pathname + "#login");
      return location.reload();
    case "location":
      return editProfile("", true);
    case "profile":
      return editProfile();
    case "address":
      return editProfile(
        ["cart", "review"].includes(current) ? "cart" : "",
        true,
      );
    case "saved":
      $("panel").close();
      dishView = false;
      filters = { ...initialFilters(), saved: !filters.saved };
      $("query").value = "";
      render();
      return window.scrollTo(0, 0);
    case "favorite": {
      await ensureSession();
      const saved = !me.saved.includes(id);
      me.saved = await api("saved/" + id + "?saved=" + saved, undefined, "PUT");
      if (current === "menu") b.setAttribute("aria-pressed", saved);
      render();
      return notify(saved ? "Saved to favourites" : "Removed from favourites");
    }
    case "menuFilter":
      if (menuFilters.has(id)) menuFilters.delete(id);
      else menuFilters.add(id);
      b.setAttribute("aria-pressed", menuFilters.has(id));
      menuItems();
      return alignMenuTools();
    case "menu":
      return showMenu(id);
    case "add":
    case "plus":
    case "minus":
      return cartChange(act, id);
    case "cart":
      await sync();
      return showCart();
    case "verifyCheckout":
      return verifyCheckout();
    case "preview":
      return review();
    case "approve":
    case "place":
      return place(act === "approve");
    case "orders":
      await sync();
      return showOrders();
    case "reorder":
      me.cart = await api("reorder/" + id, {});
      chatConfirm = false;
      renderHeader();
      return showCart();
    case "cancel":
      if (confirm("Cancel this order?")) {
        try {
          await tool("cancel_order", { order_id: id });
        } finally {
          await sync();
          showOrders();
          watchOrders();
        }
      }
      return;
    case "browse":
      $("panel").close();
      filters = initialFilters();
      $("query").value = "";
      return reveal();
    case "chat":
      showChat();
      if (b.closest(".hero") && $("query").value.trim()) {
        $("chatText").value = $("query").value.trim();
        $("chatText").focus();
      }
      return;
    case "suggest":
      return send(id);
    case "sound":
      replyAudio = !replyAudio;
      if (!replyAudio) window.speechSynthesis?.cancel();
      $("audio").innerHTML =
        icon(replyAudio ? "volume-2" : "volume-x") +
        (replyAudio ? "Audio on" : "Audio off");
      return;
    case "mic":
      return dictate(id);
    default:
      return;
  }
  filters = draftOptions;
  $("panel").close();
  render();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  e.preventDefault();
  if (b.dataset.act === "close") {
    $("panel").close();
    return;
  }
  if (busyChat && !["chat", "sound", "stopSpeaking"].includes(b.dataset.act))
    return notify("Wait for Genie to finish this request.");
  exclusive(() => handle(b.dataset.act, b.dataset.id, b));
});
$("panel").addEventListener("click", (e) => {
  if (e.target === $("panel")) $("panel").close();
});
$("panel").onclose = () => {
  if (!$("panel").open) {
    if (current === "recovery") $("panelBody").replaceChildren();
    if (!loading) render();
    current = "";
    currentId = "";
    $("notice").hidden = true;
    recognition?.abort();
    window.speechSynthesis?.cancel();
  }
};
function focusSearch() {
  window.scrollTo({ top: 0, behavior: "instant" });
  $("query").focus({ preventScroll: true });
}
let searchTimeout;
function recentSearches() {
  return JSON.parse(store.getItem("recent-" + (me.user_id || "guest")) || "[]");
}
function rememberSearch() {
  const q = $("query").value.trim().slice(0, 90);
  if (q)
    store.setItem(
      "recent-" + (me.user_id || "guest"),
      JSON.stringify(
        [q, ...recentSearches().filter((s) => s !== q)].slice(0, 5),
      ),
    );
}
function hints() {
  const q = $("query").value.trim();
  const box = $("hints");
  if (document.activeElement !== $("query")) {
    box.hidden = true;
    return;
  }
  const food = new Set();
  const places = q ? matchingPlaces(q).slice(0, 2) : [];
  if (q) {
    for (const r of matches) {
      if (r.nameOnly) continue;
      for (const d of r.matches) {
        food.add(baseName(d.name));
        if (food.size === 4) break;
      }
      if (food.size === 4) break;
    }
  }
  const names = q ? [...food] : recentSearches();
  const { limits } = parseQuery(q);
  box.innerHTML =
    names
      .map(
        (n) =>
          `<button data-act="recent" data-id="${esc([n, limits].join(" ").trim())}">${q ? '<span class="thumb">' + shot(n) + "</span>" : icon("clock")}<span>${esc(n)}</span>${icon("arrow-up-right")}</button>`,
      )
      .join("") +
    places
      .map(
        (r) =>
          `<button data-act="openPlace" data-id="${r.id}">${icon("store")}<span>${esc(r.name)}<small>${esc(r.cuisine)} · From ${eta(r)} min</small></span>${icon("arrow-up-right")}</button>`,
      )
      .join("");
  if (!q && names.length)
    box.insertAdjacentHTML(
      "beforeend",
      '<button class="link" data-act="clearRecent">Clear recent searches</button>',
    );
  box.hidden = !box.childElementCount;
}
function searchNow() {
  clearTimeout(searchTimeout);
  filters.dish = "";
  dishView = !!$("query").value.trim();
  render();
  hints();
  window.scrollTo(0, 0);
}
$("query").onfocus = hints;
$("query").onblur = () => {
  rememberSearch();
  setTimeout(() => {
    if (
      !$("hints").contains(document.activeElement) &&
      document.activeElement !== $("query")
    )
      $("hints").hidden = true;
  }, 150);
};
$("query").oninput = () => {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(searchNow, 160);
};
$("query").onkeydown = (e) => {
  if (e.key === "ArrowDown" && !$("hints").hidden) {
    e.preventDefault();
    $("hints").firstElementChild.focus();
  } else if (e.key === "Escape" && !$("hints").hidden) {
    e.preventDefault();
    $("hints").hidden = true;
  } else if (e.key === "Enter") {
    searchNow();
    $("query").blur();
  }
};
$("hints").onfocusout = (e) => {
  if (!$("hints").contains(e.relatedTarget) && e.relatedTarget !== $("query"))
    $("hints").hidden = true;
};
$("hints").onkeydown = (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const sibling =
      e.key === "ArrowDown"
        ? e.target.nextElementSibling
        : e.target.previousElementSibling;
    (sibling || $("query")).focus();
  } else if (e.key === "Escape") {
    $("query").focus();
    $("hints").hidden = true;
  }
};
window.addEventListener("keydown", (e) => {
  if (
    entry.hidden &&
    e.key === "/" &&
    !one("dialog[open]") &&
    document.activeElement.tagName !== "INPUT"
  ) {
    e.preventDefault();
    focusSearch();
  }
});
$("rail").onscroll = arrowState;
window.addEventListener("resize", arrowState);
function updateMasthead() {
  const compact = window.scrollY > one(".hero").offsetHeight - 24;
  $("masthead").classList.toggle("compact", compact);
  $("dock").classList.toggle("compact", compact);
}
window.addEventListener("resize", updateMasthead);
window.addEventListener("scroll", updateMasthead, { passive: true });
exclusive(launch);
