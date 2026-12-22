import {
  displayName,
  baseName,
  shot,
  eta,
  cheapest,
  bySort,
  term,
  categories,
  results,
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
const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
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
  token = sessionStorage.getItem("twiggy-session"),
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
  returnTo = "",
  draftOptions = {},
  loading = true;
let recognition, events, timer, initializing;
const Voice = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!Voice) one(".voice").hidden = true;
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
  if (t) sessionStorage.setItem("twiggy-session", t);
  else sessionStorage.removeItem("twiggy-session");
}
async function api(path, body, method) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const r = await fetch("/api/" + path, {
    headers,
    body: JSON.stringify(body),
    method: method || (body === undefined ? "GET" : "POST"),
  });
  if (!r.ok) {
    let msg = (await r.json().catch(() => ({}))).detail;
    if (r.status === 401 && path !== "login" && token) {
      session(null);
      location.reload();
    }
    if (Array.isArray(msg)) msg = msg[0]?.msg;
    throw Object.assign(
      new Error(msg || "Connection failed. Please try again."),
      { status: r.status },
    );
  }
  return path === "chat" ? r : r.json();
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
  await sync();
  await loadCatalog();
  watchOrders();
  watchGroup();
  if (sharedCode) await joinOrder();
}
function mealTime() {
  const hour = Math.floor((Date.now() / 3600000 + 5.5) % 24);
  if (hour >= 6 && hour < 11) return { title: "Breakfast", icon: "sunrise" };
  if (hour >= 11 && hour < 16) return { title: "Lunch", icon: "sun" };
  if (hour >= 16 && hour < 19) return { title: "Snack", icon: "coffee" };
  if (hour >= 19 && hour < 23) return { title: "Dinner", icon: "moon" };
  return { title: "Late-night", icon: "moon" };
}
function renderHeader() {
  $("group").classList.toggle("active", !!me.group || !!sharedCode);
  $("city").textContent = me.profile.city;
  $("helloCity").textContent = me.profile.city + "?";
  const slot = mealTime();
  $("mealPick").innerHTML =
    icon(slot.icon) + "<span>" + slot.title + " picks</span>";
  $("member").innerHTML =
    icon("user-round") +
    "<span>" +
    (me.guest ? "Sign in" : "Account") +
    "</span>";
  const amount = me.cart.items.reduce((n, d) => n + d.quantity, 0);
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
function renderDock() {
  const cart = me.cart.items.length;
  const genie = window.scrollY > 280 || $("discover").hidden;
  $("dock").innerHTML =
    (genie
      ? '<button class="geniebtn" data-act="chat" aria-label="Ask Genie">' +
        icon("sparkles") +
        "</button>"
      : "") +
    (cart
      ? '<button data-act="cart">' +
        icon("shopping-bag") +
        "View cart · " +
        money(me.cart.total) +
        "</button>"
      : "");
}
function arrowState() {
  const rail = $("rail");
  one('[data-act="prev"]').disabled = rail.scrollLeft <= 2;
  one('[data-act="next"]').disabled =
    rail.scrollLeft >= rail.scrollWidth - rail.clientWidth - 2;
  one(".arrows").hidden = rail.scrollWidth <= rail.clientWidth + 1;
}
function render() {
  renderHeader();
  const query = $("query").value.trim();
  $("discover").hidden = !!query || filters.saved;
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
    cuisine: f.cuisine,
  };
  const keys = Object.keys(labels).filter((k) => !!labels[k]);
  $("filters").setAttribute(
    "aria-pressed",
    keys.some((k) => k !== "dish"),
  );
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
    (f.saved || query || keys.length > 1
      ? '<button class="link" data-act="reset">Show all</button>'
      : "");
  if (loading) return;
  matches = results(catalog, filters, query, me.saved);
  const used = new Set();
  $("grid").innerHTML =
    matches
      .map((r) => {
        const name = displayName(r.name),
          favorite = me.saved.includes(r.id);
        const cover = chooseCover(r, used);
        const details =
          query || f.dish
            ? '<span class="match">' +
              r.matches.length +
              " matching " +
              (r.matches.length === 1 ? "dish" : "dishes") +
              "</span>"
            : "";
        return (
          '<article class="restaurant"><button class="open" data-act="menu" data-id="' +
          r.id +
          '" aria-label="View menu for ' +
          esc(r.name) +
          '"><span class="photo">' +
          shot(cover) +
          '<span class="eta">' +
          icon("clock") +
          eta(r) +
          ' min</span></span><span class="between resttitle"><span>' +
          esc(name) +
          "</span>" +
          rating(r.rating) +
          '</span><span class="between meta">' +
          esc(r.cuisine) +
          "<span>From " +
          money(cheapest(r)) +
          "</span></span>" +
          details +
          '</button><button aria-label="Save ' +
          esc(r.name) +
          '" class="heart" data-act="favorite" aria-pressed="' +
          favorite +
          '" data-id="' +
          r.id +
          '">' +
          icon("heart") +
          "</button></article>"
        );
      })
      .join("") ||
    (f.saved && !me.saved.length
      ? empty(
          "heart",
          "No saved restaurants yet",
          "Tap the heart on any restaurant to save it here.",
          "reset",
          "Explore restaurants",
        )
      : empty(
          "search",
          "No matches here",
          "Try a different dish or remove a filter. Your profile preferences always apply.",
          catalog.length ? "reset" : "profile",
          catalog.length ? "Clear filters" : "View preferences",
        ));
  renderDock();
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
  filters = initialFilters();
  $("query").value = "";
  render();
  window.scrollTo(0, 0);
}
function reveal() {
  render();
  $("restaurants").scrollIntoView({ behavior: "smooth", block: "start" });
}
function findRestaurant(id) {
  return catalog.find((r) => r.id === id);
}
function panel(key, title, body, foot = "", id = "", back = "") {
  current = key;
  currentId = id;
  $("notice").hidden = true;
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
  const list = r.matches
    .filter(
      (d) =>
        (!filters.veg || d.veg_type === "veg") &&
        (!filters.price || d.price <= filters.price) &&
        (!filters.time || d.eta_minutes <= filters.time) &&
        d.name.toLowerCase().includes(menuQuery.toLowerCase()),
    )
    .sort((a, b) => Number(rank.has(b.id)) - Number(rank.has(a.id)));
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
          "</h3><b>" +
          money(d.price) +
          "</b>" +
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
              icon("plus") +
              " Add</button>") +
          "</div></div>"
        );
      })
      .join("") || '<p class="muted">No menu items match this search.</p>';
  $("menuCart").innerHTML = me.cart.items.length
    ? primary(
        "cart",
        "View cart · " + money(me.cart.total) + " " + icon("arrow-right"),
      )
    : "";
}
function showMenu(id) {
  const r = findRestaurant(id);
  menuQuery = "";
  const selected = matches.find((v) => v.id === id);
  panel(
    "menu",
    esc(displayName(r.name)),
    '<div class="between"><span class="muted">' +
      esc(r.name) +
      " · " +
      esc(r.cuisine) +
      "</span>" +
      rating(r.rating) +
      '</div><label class="search">' +
      icon("search") +
      '<input id="menuSearch" type="search" placeholder="Search this menu" aria-label="Search this menu"></label>' +
      (selected &&
      selected.matches.length < r.matches.length &&
      ($("query").value.trim() || filters.dish)
        ? "<small>Showing dishes that match your filters first</small>"
        : "") +
      groupButton(r.id) +
      '<div id="dishes"></div><p class="tiny">Photos are illustrative. Menu labels cannot verify allergen cross-contact.</p>',
    '<div id="menuCart"></div>',
    id,
  );
  $("menuSearch").oninput = (e) => {
    menuQuery = e.target.value.trim();
    menuItems();
  };
  menuItems();
}
async function cartChange(action, id) {
  await ensureSession();
  const old = me.cart.items.find((d) => d.id === id);
  let mode = old ? "set" : "add";
  const quantity = old ? old.quantity + (action === "minus" ? -1 : 1) : 1;
  if (
    !old &&
    me.cart.items.length &&
    me.cart.items[0].restaurant_id !== currentId
  ) {
    if (
      !confirm(
        "This dish is from another restaurant. Replace your current cart?",
      )
    )
      return;
    mode = "replace";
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
    '<div class="total"><div class="between"><b>Order total</b><strong>' +
    money(c.total) +
    '</strong></div><p class="tiny">Estimated delivery · ' +
    c.eta_minutes +
    " min</p></div>"
  );
}
const disclaimer =
  '<div class="note">' +
  icon("info") +
  "<span>Simulated delivery. No payment or real dispatch. Allergen filters use menu labels only.</span></div>";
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
      groupButton(id) +
      '<button class="setting" data-act="address">' +
      icon("map-pin") +
      "<span>" +
      (esc(me.profile.address) || "Add delivery area") +
      "<small>" +
      esc(me.profile.city) +
      "</small></span>" +
      icon("pencil") +
      "</button>" +
      summary(c) +
      disclaimer,
    primary("preview", "Review order " + icon("arrow-right")),
  );
}
async function review() {
  if (!me.profile.address.trim()) return editProfile("cart", true);
  cartPreview = await tool("preview_order");
  chatConfirm = false;
  showReview(false);
}
function showReview(second) {
  const c = cartPreview;
  panel(
    "review",
    second ? "Confirm the total" : "Review order",
    "<h3>" +
      esc(findRestaurant(c.items[0].restaurant_id).name) +
      "</h3>" +
      lines(c.items) +
      '<p class="address">' +
      icon("map-pin") +
      " " +
      esc(c.address) +
      ", " +
      esc(me.profile.city) +
      "</p>" +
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
      disclaimer,
    primary(
      second ? "approve" : "place",
      (second ? "Confirm again" : "Yes, place order") + " · " + money(c.total),
    ),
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
function showOrders() {
  const list = me.orders
    .map((o) => {
      const active = !["CANCELLED", "DELIVERED"].includes(o.status);
      const now = Object.keys(stages).indexOf(o.status);
      const timeline = active
        ? '<ol class="timeline">' +
          Object.values(stages)
            .slice(0, -1)
            .map(
              (v, i) =>
                '<li class="' +
                (i < now ? "done" : i === now ? "now" : "") +
                '">' +
                v +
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
        timeline +
        '<div class="cartline">' +
        photo(o.items[0]) +
        "<span>" +
        o.items.map((d) => d.quantity + " × " + esc(d.name)).join(", ") +
        "</span></div>" +
        '<div class="tiny">' +
        esc(o.address) +
        "</div>" +
        (["PLACED", "ACCEPTED"].includes(o.status)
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
    list
      ? '<p class="tiny">Delivery is simulated. Status changes every minute.</p>' +
          list
      : empty(
          "receipt-text",
          "No orders yet",
          "Your orders and delivery updates will appear here.",
          "browse",
          "Explore menus",
        ),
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
  // Use the stream for immediate status changes and refresh older ongoing orders too.
  async function listen() {
    const res = await fetch("/api/events", {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal,
    });
    if (!res.ok) throw Error("Tracking unavailable");
    let data = "",
      last = Date.now();
    for await (const chunk of res.body.pipeThrough(new TextDecoderStream())) {
      const parts = (data + chunk).split("\n\n");
      data = parts.pop();
      if (
        parts.some((l) => l.startsWith("data:")) ||
        Date.now() - last > 20000
      ) {
        last = Date.now();
        const previous = me.orders;
        await sync();
        if (controller.signal.aborted) return;
        for (const o of me.orders) {
          const prior = previous.find((p) => p.order_id === o.order_id);
          if (prior && prior.status !== o.status) {
            chat.push({
              text: stages[o.status] + " · #" + o.order_id.slice(-8),
            });
            if (current === "chat") drawChat();
            if (current === "orders") showOrders();
          }
        }
        if (
          !me.orders.some((o) => !["CANCELLED", "DELIVERED"].includes(o.status))
        )
          return controller.abort();
      }
    }
  }
  listen()
    .catch(() => {})
    .finally(() => {
      if (!controller.signal.aborted)
        setTimeout(() => {
          if (events === controller) watchOrders();
        }, 8000);
    });
}
function showAuth(register = false) {
  const title = register ? "Create account" : "Sign in";
  const notice = register
    ? "Keep your current cart, preferences and saved restaurants."
    : "Access your account, saved dishes and order history.";
  panel(
    "auth",
    title,
    '<p class="muted">' +
      notice +
      '</p><form class="form" id="authForm"><label>Email address<input type="email" autocomplete="email" required maxlength="180" name="email" placeholder="you@example.com"></label><label>Password<input required minlength="10" maxlength="200" type="password" name="password" placeholder="At least 10 characters" autocomplete="' +
      (register ? "new-password" : "current-password") +
      '"></label><button class="primary">' +
      title +
      '</button></form><button class="alt" data-act="' +
      (register ? "login" : "signup") +
      '">' +
      (register
        ? "Already registered? Sign in"
        : "New here? Create an account") +
      "</button>" +
      '<button class="setting" data-act="profile">' +
      icon("sliders-horizontal") +
      "Food preferences" +
      icon("chevron-right") +
      '</button><button class="setting" data-act="orders">' +
      icon("receipt-text") +
      "Guest orders" +
      icon("chevron-right") +
      "</button>",
  );
  $("authForm").onsubmit = (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    exclusive(async () => {
      if (register) await ensureSession();
      else if (
        token &&
        (me.cart.items.length || me.orders.length || me.saved.length) &&
        !confirm(
          "Switch to the saved account? Your guest session will be left behind. Create an account instead to keep it.",
        )
      )
        return;
      const result = await api(register ? "register" : "login", body);
      events?.abort();
      session(result.token);
      chat = [];
      chatConfirm = false;
      cartPreview = null;
      $("panel").close();
      filters = initialFilters();
      $("query").value = "";
      await start();
      notify("Signed in");
    });
  };
}
function account() {
  if (me.guest) return showAuth();
  panel(
    "account",
    "My account",
    "<h3>" +
      esc(me.profile.city) +
      '</h3><p class="muted">' +
      esc(diets[me.profile.diet]) +
      " · " +
      money(me.profile.budget) +
      " budget</p>" +
      [
        ["orders", "receipt-text", "My orders"],
        ["saved", "heart", "Saved restaurants"],
        ["profile", "sliders-horizontal", "Food preferences"],
        ["address", "map-pin", "Delivery area"],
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
function editProfile(back = "", locationOnly = false) {
  returnTo = back;
  const p = me.profile;
  let coords = { lat: p.lat, lng: p.lng };
  panel(
    "profile",
    locationOnly ? "Delivery location" : "Food preferences",
    '<form class="form" id="prefForm"><label>City<select name="city">' +
      options(Object.fromEntries(cities.map((v) => [v, v])), p.city) +
      '</select></label><label>Delivery area<input name="address" placeholder="Neighbourhood or landmark" maxlength="300" value="' +
      esc(p.address) +
      '" ' +
      (back ? "required" : "") +
      "></label><small>Simulated delivery. A sample landmark is enough.</small>" +
      '<button type="button" id="locate" class="link">' +
      icon("locate-fixed") +
      (coords.lat != null
        ? "Update GPS location"
        : "Use my location for delivery estimates") +
      "</button>" +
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
  form.elements.city.onchange = () => {
    form.elements.address.value = "";
    coords = { lat: null, lng: null };
    $("locate").textContent = "Use my location for delivery estimates";
  };
  $("locate").onclick = () => {
    if (!navigator.geolocation)
      return notify("Location unavailable. We’ll use the city centre.");
    const city = form.elements.city.value;
    navigator.geolocation.getCurrentPosition(
      ({ coords: c }) => {
        if (!form.isConnected || form.elements.city.value !== city) return;
        coords = { lat: c.latitude, lng: c.longitude };
        $("locate").textContent = "Location set for this city";
      },
      () => notify("No location access. The city centre is the default."),
      { timeout: 8000 },
    );
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const next = {
      ...coords,
      city: data.get("city"),
      address: data.get("address").trim(),
      diet: data.get("diet"),
      budget: +data.get("budget"),
      allergens: data.getAll("allergy"),
    };
    if (returnTo && !next.address) return notify("Enter a delivery area.");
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
      filters = initialFilters();
      $("query").value = "";
      await loadCatalog();
      if (sharedCode) return joinOrder();
      if (returnTo === "cart" && me.cart.items.length) showCart();
      else if (returnTo === "chat" && me.cart.items.length)
        await send("preview");
      else {
        $("panel").close();
        notify("Preferences saved");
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
      group("price", "Price per dish", [
        [0, "Any price"],
        [150, "Up to ₹150"],
        [300, "Up to ₹300"],
        [500, "Up to ₹500"],
      ]) +
      group("time", "Delivery time", [
        [0, "Any time"],
        [30, "Within 30 min"],
        [45, "Within 45 min"],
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
    '<span class="genie">' + icon("sparkles") + "Ask Genie</span>",
    '<div class="between"><small>' +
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
      '</button></form><div class="between tiny"><span>Simulated delivery · No payment</span><button id="audio" data-act="sound">' +
      icon(replyAudio ? "volume-2" : "volume-x") +
      (replyAudio ? "Audio on" : "Audio off") +
      "</button></div>",
  );
  $("chatForm").onsubmit = (e) => {
    e.preventDefault();
    if ($("chatText").value.trim() && !busyChat)
      send($("chatText").value.trim()).catch(fail);
  };
  drawChat();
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
          "</span></span>" +
          icon("plus") +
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
  const log = $("messages");
  log.innerHTML =
    '<p class="bubble">Tell me a dish, budget or delivery time. I’ll show the cart before you order.</p>' +
    chat
      .map(
        (m) =>
          (m.tools?.length
            ? "<details><summary>" +
              m.tools.length +
              " tool " +
              (m.tools.length === 1 ? "call" : "calls") +
              "</summary>" +
              m.tools.map((t) => "<code>" + esc(t) + "</code>").join("") +
              "</details>"
            : "") +
          '<p class="bubble ' +
          (m.user ? "user" : "") +
          '">' +
          esc(m.text || "Finding a match…") +
          "</p>" +
          checkMarkup(m) +
          picksMarkup(m, m === chat.at(-1) && !busyChat),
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
  const picks = chat.at(-1)?.picks;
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
          ? action("Yes, confirm", "yes") +
            action("No, pause", "no") +
            (me.cart.items.length === 1 &&
            !chat.at(-1)?.text.includes("yes again")
              ? action("Make it two", "make it two") +
                action("Less spicy", "something less spicy")
              : "")
          : me.cart.items.length
            ? action("Make it two", "make it two") +
              action("Less spicy", "something less spicy") +
              action("Preview", "preview")
            : action("Spicy under ₹300", "Spicy under ₹300") +
              action("Vegetarian lunch", "Veg lunch") +
              (me.orders.length ? action("My usual", "My usual") : "")) +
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
        if (msg.tool) response.tools.push(msg.tool);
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
    if (replyAudio && window.speechSynthesis)
      speechSynthesis.speak(
        new SpeechSynthesisUtterance(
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
        ),
      );
  } catch (e) {
    response.text = e.message;
    await sync();
  } finally {
    busyChat = false;
    drawChat();
  }
}
function dictate(id) {
  if (!Voice) return;
  if (recognition) {
    recognition.stop();
    return;
  }
  recognition = new Voice();
  recognition.lang = "en-IN";
  const input = $(id),
    button = input.nextElementSibling;
  button.classList.add("listening");
  recognition.onresult = (e) => {
    input.value = e.results[0][0].transcript;
    input.focus();
  };
  recognition.onerror = () =>
    notify("Voice input unavailable. Type your request instead.");
  recognition.onend = () => {
    recognition = null;
    button.classList.remove("listening");
  };
  recognition.start();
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
    const code = sessionStorage.getItem(groupKey());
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
    " portions added by link</small>" +
    lines(me.cart.items);
}
async function beginGroup(rid) {
  await ensureSession();
  const r = await api("groups/start/" + rid, {});
  me.group = r.group;
  sessionStorage.setItem(groupKey(), r.code);
  await groupPanel();
}
async function watchGroup() {
  clearTimeout(groupTimer);
  if (!me.group || !token) return;
  groupTimer = setTimeout(async () => {
    try {
      if (document.hidden || busyChat || pending) return;
      const old = me.group?.added,
        sessionAtStart = token;
      const info = await api("me");
      if (sessionAtStart !== token || pending || busyChat) return;
      if (!info.group) {
        me.group = null;
        renderHeader();
        if (current === "host") await groupPanel();
        return;
      }
      if (old !== info.group.added) {
        me = info;
        renderHeader();
        chatConfirm = false;
        cartPreview = null;
        if (current === "host") hostCart();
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
async function joinOrder(dish_id) {
  await ensureSession();
  try {
    guestMenu = await api("groups/visit", { code: sharedCode, dish_id });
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
  if (dish_id && current === "guestMenu") {
    $("groupCount").textContent = g.count + " portions in the group cart";
    notify("Added to the host’s cart");
    return;
  }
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
      " portions in the group cart</span></p></div>" +
      '<p class="muted">Each tap adds one portion to the host’s cart. The host can remove items and place the order.</p><button data-act="profile" class="setting">' +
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
            '<button class="add" data-act="contribute" data-id="' +
            d.id +
            '">' +
            icon("plus") +
            "Add</button></div></div>",
        )
        .join("") || '<p class="muted">No dishes match both profiles.</p>'),
    primary("leave", "Done"),
  );
}
function leaveInvite() {
  sharedCode = null;
  guestMenu = null;
  history.replaceState(null, "", location.pathname + location.search);
  $("panel").close();
}

async function handle(act, id, b) {
  switch (act) {
    case "pickOption":
      return send("Option " + id);
    case "group":
      return groupPanel(id);
    case "renew":
    case "begin":
      return beginGroup(id);
    case "finish":
      await api("groups/current", undefined, "DELETE");
      if (me.group) sessionStorage.removeItem(groupKey());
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
    case "contribute":
      return joinOrder(id);
    case "now":
      return send("Show me " + mealTime().title.toLowerCase() + " picks");
    case "reload":
      return start();
    case "prev":
    case "next":
      return $("rail").scrollBy({
        left: (act === "next" ? 1 : -1) * $("rail").clientWidth * 0.7,
        behavior: "smooth",
      });
    case "dish":
      filters.dish = filters.dish === id ? "" : id;
      return reveal();
    case "veg":
      filters.veg = !filters.veg;
      return render();
    case "drop":
      filters[id] = initialFilters()[id];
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
      draftOptions[k] = k === "cuisine" ? id : Number(id);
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
      return location.reload();
    case "location":
      return editProfile("", true);
    case "profile":
      return editProfile();
    case "address":
      return editProfile(current === "cart" ? "cart" : "", true);
    case "saved":
      $("panel").close();
      filters = { ...initialFilters(), saved: !filters.saved };
      $("query").value = "";
      render();
      return window.scrollTo(0, 0);
    case "favorite": {
      await ensureSession();
      const saved = !me.saved.includes(id);
      me.saved = await api("saved/" + id + "?saved=" + saved, undefined, "PUT");
      render();
      return notify(saved ? "Saved to favourites" : "Removed from favourites");
    }
    case "menu":
      return showMenu(id);
    case "add":
    case "plus":
    case "minus":
      return cartChange(act, id);
    case "cart":
      await sync();
      return showCart();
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
      return showChat();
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
  if (busyChat && !["chat", "sound"].includes(b.dataset.act))
    return notify("Wait for Genie to finish this request.");
  exclusive(() => handle(b.dataset.act, b.dataset.id, b));
});
$("panel").addEventListener("click", (e) => {
  if (e.target === $("panel")) $("panel").close();
});
$("panel").onclose = () => {
  if (!$("panel").open) {
    current = "";
    currentId = "";
    $("notice").hidden = true;
    recognition?.abort();
  }
};
$("heroAsk").onsubmit = (e) => {
  e.preventDefault();
  const t = $("prompt").value.trim();
  $("prompt").value = "";
  exclusive(() => send(t));
};
$("query").oninput = () => {
  filters.dish = "";
  render();
  window.scrollTo(0, 0);
};
$("query").onkeydown = (e) => {
  if (e.key === "Enter") $("query").blur();
};
window.addEventListener("keydown", (e) => {
  if (
    e.key === "/" &&
    !$("panel").open &&
    document.activeElement.tagName !== "INPUT"
  ) {
    e.preventDefault();
    $("query").focus();
  }
});
$("rail").onscroll = arrowState;
window.addEventListener("resize", arrowState);
let below = false;
window.addEventListener(
  "scroll",
  () => {
    if (below !== window.scrollY > 280) {
      below = !below;
      renderDock();
    }
  },
  { passive: true },
);
start().catch(fail);
