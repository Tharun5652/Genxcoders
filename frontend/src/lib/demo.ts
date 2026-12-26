/**
 * Guest mode data.
 *
 * Visitors who haven't signed in see this fictional sample data instead of the
 * real catalogue. Nothing in this file talks to the backend, so a guest can
 * never read or change real stock, sales, orders or accounts.
 */
import {
  ApiError, ForecastResult, InventoryRow, Order, Product, StockStatus, Store, Transfer,
} from "@/lib/api";

const DAY = 86_400_000;
const now = Date.now();
const isoAt = (daysAgo: number) => new Date(now - daysAgo * DAY).toISOString();
const dayAt = (daysAgo: number) => isoAt(daysAgo).slice(0, 10);
const round = (n: number, places = 1) => Number(n.toFixed(places));

const STORES: Store[] = [
  { id: "demo-s1", code: "DEMO-01", name: "Sample Store North", location: "Demo City", status: "active" },
  { id: "demo-s2", code: "DEMO-02", name: "Sample Store South", location: "Demo City", status: "active" },
  { id: "demo-s3", code: "DEMO-03", name: "Sample Store Central", location: "Demo City", status: "active" },
];

const CATEGORIES = ["Home & Living", "Stationery", "Bags & Travel", "Toys & Gifts", "Personal Care"]
  .map((name, i) => ({ id: `demo-c${i + 1}`, name }));

const SUPPLIER = { id: "demo-sup1", name: "Sample Supplier", avg_lead_time_days: 7 };

// name, category index, MRP, units sold per day across a typical store
const CATALOG: [string, number, number, number][] = [
  ["Ceramic Mug 350 ml", 0, 299, 4.2], ["Scented Candle, Cedar", 0, 449, 2.6],
  ["Cotton Cushion Cover", 0, 399, 1.8], ["Glass Storage Jar", 0, 249, 3.1],
  ["LED Desk Lamp", 0, 899, 1.2], ["Dotted Notebook A5", 1, 199, 6.4],
  ["Gel Pen Set of 6", 1, 149, 7.8], ["Sticky Notes Pack", 1, 99, 5.5],
  ["Desk Organiser", 1, 499, 1.4], ["Canvas Tote Bag", 2, 349, 3.7],
  ["Travel Pouch Set", 2, 599, 1.9], ["Laptop Sleeve 14 inch", 2, 799, 1.1],
  ["Folding Umbrella", 2, 449, 2.3], ["Plush Bear, Small", 3, 399, 4.9],
  ["Wooden Puzzle", 3, 349, 1.6], ["Building Block Set", 3, 999, 1.3],
  ["Keychain, Assorted", 3, 129, 8.2], ["Hand Cream 50 ml", 4, 249, 3.9],
  ["Bamboo Hair Brush", 4, 299, 1.7], ["Cotton Face Towel", 4, 179, 2.8],
];

const LEAD = 7;
const REVIEW = 7;
// Days of cover, cycled across store/product pairs so every status appears.
const COVERS = [18, 5, 24, 0, 31, 12, 2.5, 21, 75, 16, 9, 27];

function assess(available: number, demand: number, lead: number, safetyDays: number) {
  const cover = demand > 0 ? available / demand : null;
  const safety = round(demand * safetyDays);
  const reorder = round(demand * lead + safety);
  let status: StockStatus = "healthy";
  let level: InventoryRow["risk_level"] = "low";
  let score = 10;
  if (available <= 0) { status = "out_of_stock"; level = "critical"; score = 100; }
  else if (cover !== null && cover <= 3) { status = "critical"; level = "critical"; score = 88; }
  else if (cover !== null && cover <= lead) { status = "low"; level = "high"; score = 70; }
  else if (available <= reorder) { status = "low"; level = "medium"; score = 45; }
  else if (cover !== null && cover > 60) { status = "overstock"; score = 2; }
  const reason = available <= 0 ? "No stock is available."
    : `${round(cover ?? 0)} days of cover against a ${lead}-day lead time.`;
  return {
    cover: cover === null ? null : round(cover), safety, reorder, status, level, score, reason,
    stockout: cover === null ? null : new Date(now + cover * DAY).toISOString().slice(0, 10),
    recommended: Math.max(0, Math.ceil(demand * (lead + REVIEW) + safety - available)),
  };
}

const ROWS: InventoryRow[] = CATALOG.flatMap(([name, cat, mrp, base], p) =>
  STORES.map((store, s) => {
    const demand = round(base * (1 + (s - 1) * 0.2));
    const available = Math.round(demand * COVERS[(p * 5 + s * 4) % COVERS.length]);
    const a = assess(available, demand, LEAD, 3);
    return {
      inventory_id: `demo-i${p + 1}-${s + 1}`,
      product_id: `demo-p${p + 1}`, store_id: store.id,
      store_name: store.name, store_code: store.code,
      sku: `DEMO-${String(p + 1).padStart(3, "0")}`, name, image_url: null, mrp,
      current_stock: available, available_stock: available,
      warehouse_stock: Math.round(base * 20), stock_on_route: 0, stock_on_order: 0,
      inventory_value: available * mrp,
      category_id: CATEGORIES[cat].id, category_name: CATEGORIES[cat].name,
      avg_daily_demand: demand, demand_basis: "sku_history", demand_note: "Sample data",
      days_of_stock: a.cover, lead_time_days: LEAD, safety_stock: a.safety,
      safety_method: "days", reorder_point: a.reorder,
      low_stock_threshold: null, target_stock: null,
      stock_status: a.status, risk_score: a.score, risk_level: a.level,
      risk_reason: a.reason, expected_stockout_date: a.stockout,
      recommended_qty: a.recommended,
      forecast_demand: round(demand * (LEAD + REVIEW)),
      priority: a.level, reason: a.reason,
    };
  }));

const PRODUCTS: Product[] = CATALOG.map(([name, cat, mrp], p) => {
  const stock = ROWS.filter((r) => r.product_id === `demo-p${p + 1}`);
  return {
    id: `demo-p${p + 1}`, sku: stock[0].sku, name, barcode: null,
    category_id: CATEGORIES[cat].id, subcategory_id: null, mrp,
    cost_price: Math.round(mrp * 0.55), image_url: null,
    description: "Fictional product shown in guest mode.", status: "active",
    created_at: isoAt(90), updated_at: isoAt(2), categories: CATEGORIES[cat],
    available_stock: stock.reduce((sum, r) => sum + r.available_stock, 0),
    inventory_records: stock.length,
  };
});

const brief = (index: number) => {
  const { id, sku, name, image_url, mrp } = PRODUCTS[index];
  return { id, sku, name, image_url, mrp };
};

const ORDERS: Order[] = ([
  ["pending_approval", "pending"], ["approved", "accepted"], ["approved", "picking"],
  ["ordered", "packing"], ["ordered", "packed"], ["in_transit", "shipped"],
  ["received", "delivered"], ["received", "delivered"],
] as const).map(([status, fulfillment_status], i) => {
  const store = STORES[i % STORES.length];
  const items = [i, i + 6, i + 11].map((p, line) => {
    const quantity = 12 + ((i + line) % 4) * 6;
    return {
      id: `demo-o${i + 1}-${line}`, quantity,
      received_quantity: status === "received" ? quantity : 0,
      unit_price: PRODUCTS[p].mrp, products: brief(p),
    };
  });
  return {
    id: `demo-o${i + 1}`, po_number: `DEMO-PO-${1001 + i}`, status, fulfillment_status,
    store_id: store.id, supplier_id: SUPPLIER.id,
    priority: i % 3 === 0 ? "high" : "medium", requested_by: null,
    requested_date: dayAt(i + 1), expected_date: dayAt(i - 6),
    received_date: status === "received" ? dayAt(i - 5) : null,
    notes: "Sample order", created_at: isoAt(i + 1),
    total_value: items.reduce((sum, l) => sum + l.quantity * (l.unit_price ?? 0), 0),
    stores: { code: store.code, name: store.name }, suppliers: { name: SUPPLIER.name },
    purchase_order_items: items,
  };
});

const TRANSFERS: Transfer[] = ["pending", "in_transit", "received"].map((status, i) => {
  const source = STORES[i];
  const dest = STORES[(i + 1) % STORES.length];
  return {
    id: `demo-t${i + 1}`, transfer_number: `DEMO-TR-${501 + i}`, status,
    source_store_id: source.id, dest_store_id: dest.id, priority: "medium",
    reason: "Balance stock between sample stores", created_at: isoAt(i + 1),
    source: { code: source.code, name: source.name }, dest: { code: dest.code, name: dest.name },
    stock_transfer_items: [{
      id: `demo-ti${i + 1}`, quantity: 10 + i * 4,
      received_quantity: status === "received" ? 10 + i * 4 : 0, products: brief(i * 3),
    }],
  };
});

const byRisk = (a: InventoryRow, b: InventoryRow) => b.risk_score - a.risk_score;

const ALERTS = [...ROWS].filter((r) => r.risk_score >= 70).sort(byRisk).slice(0, 14)
  .map((r, i) => ({
    id: `demo-a${i + 1}`, type: r.stock_status, priority: r.risk_level,
    title: r.stock_status === "out_of_stock" ? `${r.name} is out of stock` : `${r.name} is running low`,
    message: `${r.store_name}: ${r.risk_reason}`,
    recommended_action: `Reorder ${r.recommended_qty} units.`,
    state: i > 10 ? "resolved" : "open", created_at: isoAt(i / 3), store_id: r.store_id,
    products: { id: r.product_id, sku: r.sku, name: r.name, image_url: null },
    stores: { code: r.store_code ?? "", name: r.store_name ?? "" },
  }));

/** Repeatable day-to-day variation, busier at weekends. */
function daily(base: number, daysAgo: number, seed = 0) {
  const weekday = new Date(now - daysAgo * DAY).getDay();
  const weekend = weekday === 0 || weekday === 6 ? 1.3 : 0.92;
  return Math.max(0, base * weekend * (1 + 0.12 * Math.sin(daysAgo * 1.7 + seed)));
}

function dashboard(rows: InventoryRow[], orders: Order[], stores: number) {
  const count = (s: StockStatus) => rows.filter((r) => r.stock_status === s).length;
  const stage = (s: string) => orders.filter((o) => o.fulfillment_status === s).length;
  const risky = rows.filter((r) => ["critical", "high"].includes(r.risk_level)).sort(byRisk);
  const over = rows.filter((r) => r.stock_status === "overstock");
  const out = count("out_of_stock");
  const low = count("low") + count("critical");
  return {
    empty: false, inventory_empty: false, message: null,
    kpis: {
      total_products: PRODUCTS.length, active_products: PRODUCTS.length, inactive_products: 0,
      total_categories: CATEGORIES.length, products_without_stock: 0,
      stock_records: rows.length, active_skus: new Set(rows.map((r) => r.product_id)).size,
      total_units: rows.reduce((s, r) => s + r.current_stock, 0),
      total_value: rows.reduce((s, r) => s + (r.inventory_value ?? 0), 0),
      stock_on_route: 0, stock_on_order: 0,
      available_products: rows.length - out - low, low_stock: low, out_of_stock: out,
      critical: count("critical"), overstock: count("overstock"), healthy: count("healthy"),
      total_stores: stores, total_orders: orders.length,
      pending_orders: stage("pending"), accepted_orders: stage("accepted"),
      picking_orders: stage("picking"), packing_orders: stage("packing"),
      packed_orders: stage("packed"), shipped_orders: stage("shipped"),
      delivered_orders: stage("delivered"),
      pending_requests: orders.filter((o) => o.status === "pending_approval").length,
    },
    status_breakdown: (["healthy", "low", "critical", "out_of_stock", "overstock"] as const)
      .map((status) => ({ status, count: count(status) })),
    computed_sample: rows.length,
    critical_items: risky.slice(0, 8), overstock_items: over.slice(0, 8),
    top_movers: [...rows].sort((a, b) => b.avg_daily_demand - a.avg_daily_demand).slice(0, 8),
    briefing: [
      ...risky.slice(0, 3).map((r) => ({
        type: "critical", title: r.name, product_id: r.product_id, store_id: r.store_id,
        message: `${r.name} at ${r.store_name}: ${r.risk_reason}`,
      })),
      ...over.slice(0, 2).map((r) => ({
        type: "overstock", title: r.name, product_id: r.product_id, store_id: r.store_id,
        message: `${r.name} holds ${r.days_of_stock} days of cover at ${r.store_name}.`,
      })),
    ],
    recent_orders: orders.map((o) => ({
      ...o, line_count: o.purchase_order_items!.length,
      unit_count: o.purchase_order_items!.reduce((s, l) => s + l.quantity, 0),
    })),
  };
}

function forecast(row: InventoryRow, horizon: number): ForecastResult {
  const base = row.avg_daily_demand;
  const points = Array.from({ length: horizon }, (_, i) => {
    const q = daily(base, -(i + 1), base);
    return {
      date: dayAt(-(i + 1)), predicted_qty: round(q),
      lower_bound: round(q * 0.75), upper_bound: round(q * 1.25),
    };
  });
  return {
    available: true, method: "weighted_ma", basis: "sku_history", basis_label: "Sample data",
    horizon_days: horizon, avg_daily_demand: base,
    total_forecast: round(points.reduce((s, p) => s + p.predicted_qty, 0)),
    confidence: 78, trend_direction: "flat", trend_pct: 0, history_days: 60,
    history: Array.from({ length: 60 }, (_, i) => ({
      date: dayAt(59 - i), actual: Math.round(daily(base, 59 - i, base)),
    })),
    points,
    factors: [{ factor: "Weekend demand", impact: "medium", direction: "positive",
      detail: "Sample sales are higher on Saturdays and Sundays." }],
    demand_note: "Fictional sales history for guest mode.",
  };
}

function whatIf(row: InventoryRow, body: any) {
  const demand = row.avg_daily_demand * (1 + Number(body.demand_change_pct ?? 0) / 100);
  const lead = body.lead_time_days ?? row.lead_time_days;
  const available = body.current_stock ?? row.available_stock;
  const shape = (d: number, l: number, stock: number, safetyDays: number) => {
    const a = assess(stock, d, l, safetyDays);
    return {
      avg_daily_demand: round(d, 3), lead_time_days: l, safety_stock: a.safety,
      safety_method: "days", reorder_point: a.reorder, days_of_stock: a.cover,
      risk_score: a.score, risk_level: a.level, available_stock: stock,
      recommended_qty: a.recommended, expected_stockout_date: a.stockout, reason: a.reason,
    };
  };
  return {
    before: shape(row.avg_daily_demand, row.lead_time_days, row.available_stock, 3),
    after: shape(demand, lead, available, body.safety_days ?? 3),
    product: { sku: row.sku, name: row.name, image_url: null },
  };
}

/** Answers an API call from sample data. Anything that would write is refused. */
export function demoRequest(path: string, method: string, body?: unknown): unknown {
  const [route, ...rest] = path.split("?");
  const query = new URLSearchParams(rest.join("&"));
  const storeId = query.get("store_id");
  const inStore = <T extends { store_id: string }>(items: T[]) =>
    items.filter((i) => !storeId || i.store_id === storeId);
  const limit = parseInt(query.get("limit") ?? "", 10) || 50;
  const offset = parseInt(query.get("offset") ?? "", 10) || 0;
  const term = (query.get("search") ?? query.get("q") ?? "").trim().toLowerCase();
  const matches = (i: { name: string; sku: string }) =>
    !term || `${i.name} ${i.sku}`.toLowerCase().includes(term);
  const findRow = (productId: unknown, store: unknown) => {
    const row = ROWS.find((r) => r.product_id === productId && r.store_id === store);
    if (!row) throw new ApiError(404, "That sample product or store doesn't exist.");
    return row;
  };

  if (method === "POST" && route === "/what-if") {
    const input = JSON.parse(String(body));
    return whatIf(findRow(input.product_id, input.store_id), input);
  }
  if (method !== "GET") {
    throw new ApiError(403, "You're viewing as a guest. Sign in to make changes.");
  }

  switch (route) {
    case "/stores": return { items: STORES };
    case "/categories": return { items: CATEGORIES };
    case "/suppliers": return { items: [SUPPLIER] };
    case "/site/announcements": return { items: [] };
    case "/transfers": return { items: TRANSFERS };
    case "/dashboard":
      return dashboard(inStore(ROWS), inStore(ORDERS), storeId ? 1 : STORES.length);
    case "/dashboard/sales-trend": {
      const rows = inStore(ROWS);
      const units = rows.reduce((s, r) => s + r.avg_daily_demand, 0);
      const amount = rows.reduce((s, r) => s + r.avg_daily_demand * (r.mrp ?? 0), 0);
      const days = parseInt(query.get("days") ?? "", 10) || 30;
      return { points: Array.from({ length: days }, (_, i) => {
        const factor = daily(1, days - 1 - i);
        return { date: dayAt(days - 1 - i), units: Math.round(units * factor),
          amount: Math.round(amount * factor) };
      }) };
    }
    case "/inventory": {
      const status = query.get("status");
      const items = inStore(ROWS).filter(matches)
        .filter((r) => !status || r.stock_status === status)
        .sort((a, b) => a.available_stock - b.available_stock);
      return { items: items.slice(offset, offset + limit), total: items.length, limit, offset };
    }
    case "/replenishment":
      return { items: inStore(ROWS)
        .filter((r) => r.stock_status !== "overstock" && r.recommended_qty! > 0)
        .sort(byRisk).slice(0, limit) };
    case "/products": {
      const category = query.get("category_id");
      const items = PRODUCTS.filter(matches)
        .filter((p) => !category || p.category_id === category)
        .sort((a, b) => a.name.localeCompare(b.name));
      return { items: items.slice(offset, offset + limit), total: items.length, limit, offset };
    }
    case "/orders": {
      const status = query.get("status");
      return { items: inStore(ORDERS).filter((o) => !status || o.status === status) };
    }
    case "/alerts": {
      const state = query.get("state") ?? "open";
      return { items: inStore(ALERTS).filter((a) => state === "all" || a.state === state) };
    }
    case "/forecast":
      return forecast(findRow(query.get("product_id"), storeId),
        parseInt(query.get("horizon") ?? "", 10) || 14);
    case "/search":
      return {
        products: PRODUCTS.filter(matches).slice(0, 8)
          .map((p) => ({ ...p, href: `/app/products/${p.id}` })),
        orders: ORDERS.filter((o) => o.po_number.toLowerCase().includes(term)).slice(0, 5)
          .map((o) => ({ ...o, href: `/app/orders/${o.id}` })),
        transfers: [],
      };
    case "/transfers/suggestions":
      return { items: ROWS.filter((r) => r.stock_status === "overstock").flatMap((from) => {
        const to = ROWS.find((r) => r.product_id === from.product_id && r.risk_score >= 45);
        return to ? [{
          product_id: from.product_id, sku: from.sku, name: from.name, image_url: null,
          source_store_id: from.store_id, source_store_name: from.store_name,
          source_available: from.available_stock, dest_store_id: to.store_id,
          dest_store_name: to.store_name, dest_available: to.available_stock,
          dest_risk: to.risk_level, quantity: to.recommended_qty,
          reason: `${from.store_name} has surplus while ${to.store_name} is short.`,
        }] : [];
      }) };
  }

  const product = PRODUCTS.find((p) => route === `/products/${p.id}`);
  if (product) {
    return {
      product: { ...product, product_suppliers: [{ lead_time_days: LEAD, suppliers: SUPPLIER }] },
      inventory: ROWS.filter((r) => r.product_id === product.id).map((r) => ({
        ...r, id: r.inventory_id, stores: STORES.find((s) => s.id === r.store_id),
      })),
      recent_activity: [
        { id: "demo-m1", delta: -6, reason: "sale", note: null, created_at: isoAt(0.5), stores: STORES[0] },
        { id: "demo-m2", delta: 24, reason: "stock_received", note: "Sample delivery", created_at: isoAt(3), stores: STORES[1] },
      ],
    };
  }
  throw new ApiError(403, "Sign in to see this.");
}
