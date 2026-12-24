// Each row references four cells in one of the locally hosted photo sheets.
const sheets = [
  [
    "Mysore Masala Dosa",
    "Butter Chicken",
    "Veg Hakka Noodles",
    "Gulab Jamun",
    "Idli Sambar",
    "Medu Vada",
    "Lemon Rice",
    "Rava Upma",
    "Chettinad Chicken",
    "Paneer Butter Masala",
    "Kadai Paneer",
    "Chole Bhature",
    "Dal Makhani",
    "Aloo Paratha",
    "Rogan Josh",
    "Jeera Rice",
  ],
  [
    "Pani Puri",
    "Pav Bhaji",
    "Chicken Kathi Roll",
    "Vada Pav",
    "Dabeli",
    "Bhel Puri",
    "Chocolate Brownie",
    "Fruit Custard",
    "Peanut Chikki",
    "Rasmalai",
    "Veg Manchurian",
    "Kung Pao Chicken",
    "Schezwan Fried Rice",
    "Chilli Paneer",
    "Egg Fried Rice",
    "Masala Dosa",
  ],
  [
    "Hyderabadi Chicken Biryani",
    "Egg Biryani",
    "Mutton Biryani",
    "Veg Dum Biryani",
    "Paneer Biryani",
    "Grilled Chicken Bowl",
    "Millet Khichdi",
    "Quinoa Salad",
    "Sprouts Chaat",
    "Paneer Tikka Salad",
    "Fish Fry",
    "Prawn Curry",
    "Crab Masala",
    "Veg Thali",
  ],
];
export const baseName = (name) => name.split(" (")[0];
export const displayName = (name) => name.replace(/\s+\d+$/, "");
export function shot(name) {
  const dish = baseName(name);
  const sheet = sheets.findIndex((group) => group.includes(dish));
  if (sheet < 0) return "";
  const index = sheets[sheet].indexOf(dish);
  return (
    '<span aria-hidden="true" class="shot" style="--image:url(/static/m' +
    (sheet + 1) +
    ".webp);--x:" +
    ((index % 4) * 100) / 3 +
    "%;--y:" +
    (Math.floor(index / 4) * 100) / 3 +
    '%"></span>'
  );
}
const shortcuts = [
  "Dosa",
  "Paneer",
  "Noodles",
  "Pani Puri",
  "Idli",
  "Fried Rice",
  "Brownie",
  "Gulab Jamun",
  "Biryani",
  "Salad",
  "Fish",
  "Rolls",
];
export const term = (dish) => (dish === "Rolls" ? "Kathi Roll" : dish);
export function categories(catalog) {
  const names = catalog.flatMap((r) => r.matches.map((d) => d.name));
  return [8, 0, 1, 2, 3, 9, 4, 6, 11, 5, 7, 10]
    .map((index) => ({ label: shortcuts[index], index }))
    .filter((x) => names.some((n) => n.includes(term(x.label))));
}
export const eta = (r) => Math.min(...r.matches.map((d) => d.eta_minutes));
export const distance = (r) => r.matches[0].distance_km;
export const cheapest = (r) => Math.min(...r.matches.map((d) => d.price));
export const bySort = {
  Recommended: (a, b) => b.rating - a.rating,
  "Fastest delivery": (a, b) => eta(a) - eta(b),
  "Top rated": (a, b) => b.rating - a.rating,
  "Nearest first": (a, b) => distance(a) - distance(b),
  "Lowest price": (a, b) => cheapest(a) - cheapest(b),
};
export function results(catalog, f, query, saved) {
  const test = queryTest(query);
  const list = [];
  for (const r of catalog) {
    if (
      (f.saved && !saved.includes(r.id)) ||
      r.rating < f.rating ||
      (f.near && distance(r) > f.near) ||
      (f.cuisine && r.cuisine !== f.cuisine)
    )
      continue;
    const matches = r.matches.filter((d) => {
      return (
        (!f.veg || d.veg_type === "veg") &&
        (!f.price || d.price <= f.price) &&
        (!f.time || d.eta_minutes <= f.time) &&
        (!f.dish || d.name.includes(term(f.dish))) &&
        test(d, r)
      );
    });
    if (matches.length) list.push({ ...r, matches });
  }
  list.sort(bySort[f.sort]);
  if (f.sort === "Recommended") {
    // Show a choice of cuisines among the highest rated restaurants.
    const seen = new Set(),
      picks = [],
      rest = [];
    for (const r of list) {
      if (seen.has(r.cuisine)) rest.push(r);
      else {
        seen.add(r.cuisine);
        picks.push(r);
      }
    }
    return picks.concat(rest);
  }
  return list;
}
const coverNames = [
  "Mysore Masala Dosa",
  "Gulab Jamun",
  "Paneer Butter Masala",
  "Veg Hakka Noodles",
  "Pav Bhaji",
  "Veg Dum Biryani",
  "Egg Biryani",
  "Mutton Biryani",
  "Grilled Chicken Bowl",
  "Fish Fry",
];
export function chooseCover(r, used) {
  const options = [...new Set(r.matches.map((d) => baseName(d.name)))];
  const choices = [
    ...coverNames.filter((k) => options.includes(k)),
    ...options,
  ];
  const chosen = choices.find((n) => !used.has(n)) || choices[0];
  used.add(chosen);
  return chosen;
}

const aliases = {
  biriyani: "biryani",
  briyani: "biryani",
  biryanis: "biryani",
  dosai: "dosa",
  dosas: "dosa",
  idly: "idli",
  rolls: "roll",
  golgappa: "pani puri",
  puchka: "pani puri",
  murgh: "chicken",
  mithai: "dessert",
  sweets: "dessert",
};
function nearWord(a, b) {
  if (b.includes(a)) return true;
  if (a.length < 5 || Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (a[i] === b[i] && i < a.length) i++;
  if (a.length === b.length)
    return (
      a.slice(i + 1) === b.slice(i + 1) ||
      (a[i] === b[i + 1] &&
        a[i + 1] === b[i] &&
        a.slice(i + 2) === b.slice(i + 2))
    );
  return (
    a.slice(i + Number(a.length > b.length)) ===
    b.slice(i + Number(b.length > a.length))
  );
}
// Keep the same clause and boundary rules as discovery.search_limits.
// Capture the original constraints so choosing a suggestion keeps them intact.
export function parseQuery(query) {
  const limits = [],
    traits = [];
  let minutes = Infinity,
    price = Infinity;
  function cap(bound, value) {
    return (
      Number(value) - Number(["under", "below", "less than"].includes(bound))
    );
  }
  const words = query
    .toLowerCase()
    .replace(/(\d),(?=\d{3}\b)/g, "$1")
    .replace(/\bnon[ -]?veg(?:etarian)?\b/g, "nonveg")
    .replace(
      /\b(?:(under|below|up to|within|less than|in)\s*)?(\d+)\s*(?:minutes?|mins?)\b/g,
      (clause, bound, value) => {
        minutes = Math.min(minutes, cap(bound, value));
        limits.push(clause);
        return " ";
      },
    )
    .replace(
      /(?:\b(under|below|up to|within|less than|budget)\s*(?:₹|rs\.?|inr)?|₹|\b(?:rs\.?|inr))\s*(\d+)\b(?:\s*rupees?\b)?/g,
      (clause, bound, value) => {
        price = Math.min(price, cap(bound, value));
        limits.push(clause);
        return " ";
      },
    )
    .replace(/\b(veg|vegetarian|nonveg|jain|eggetarian|spicy)\b/g, (term) => {
      traits.push(term);
      return " ";
    })
    .replace(/\b(food|friendly|in|meals?|dishes|and)\b/g, " ")
    .replace(/[.,-]/g, " ")
    .trim()
    .replace(/\s+/g, " ");
  return {
    words,
    traits,
    limits: [...traits, ...limits].join(" "),
    price,
    minutes,
  };
}
export function queryTest(query) {
  const { words, traits, price, minutes } = parseQuery(query);
  const tokens = [...traits, ...words.split(" ").filter(Boolean)];
  return (d, r) =>
    d.price <= price &&
    d.eta_minutes <= minutes &&
    tokens.every((t) => {
      if (t === "veg" || t === "vegetarian") return d.veg_type === "veg";
      if (t === "nonveg") return d.veg_type === "nonveg";
      if (t === "jain") return d.veg_type === "veg" && d.jain_friendly;
      if (t === "eggetarian") return d.veg_type !== "nonveg";
      if (t === "spicy") return d.spice_level >= 4;
      const term = aliases[t] || t;
      if (term === "dessert" || term === "desserts")
        return r.cuisine === "Desserts";
      if (
        ["chinese", "indian", "healthy", "street", "south", "north"].includes(
          term,
        )
      )
        return r.cuisine.toLowerCase().includes(term);
      return term.split(" ").every((k) =>
        d.name
          .toLowerCase()
          .split(/\s+/)
          .some((w) => nearWord(k, w)),
      );
    });
}
