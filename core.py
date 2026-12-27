import json, os, glob, math, time, uuid, sqlite3, hashlib, secrets

DB = sqlite3.connect(os.getenv("DB_PATH", "twiggy.db"), check_same_thread=False, isolation_level=None)
DB.executescript("""
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,pw TEXT,token TEXT,profile TEXT);
CREATE TABLE IF NOT EXISTS carts(uid TEXT PRIMARY KEY,data TEXT);
CREATE TABLE IF NOT EXISTS confirms(id TEXT PRIMARY KEY,uid TEXT,hash TEXT,expires REAL,used INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,uid TEXT,data TEXT,created REAL,cancelled INT DEFAULT 0);
""")

def pick(d, *names, default=None):
    for n in names:
        if d.get(n) is not None:
            return d[n]
    return default

def truthy(v):
    return str(v).strip().lower() in ("true", "1", "yes", "veg", "vegetarian", "open")

def load(kind):
    for f in glob.glob(f"data/**/*{kind}*.json", recursive=True):
        d = json.load(open(f, encoding="utf-8"))
        return d if isinstance(d, list) else next(v for v in d.values() if isinstance(v, list))
    return []

R = {str(pick(r, "id", "restaurant_id")): r for r in load("restaurant")}
D = {str(pick(d, "id", "dish_id")): d for d in load("dish")}

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def norm(items):
    if isinstance(items, str):
        items = items.replace("|", ",").replace(";", ",").split(",")
    alias = {"milk": ["dairy"], "lactose": ["dairy"], "wheat": ["gluten"], "nut": ["peanut", "tree_nut"], "tree nut": ["tree_nut"]}
    words = [a.strip().lower().rstrip("s") for a in items or []]
    return {x for a in words if a not in ("", "none") for x in alias.get(a, [a])}

def create_user(profile, email=None, password=None):
    uid, token, pw = uuid.uuid4().hex, secrets.token_urlsafe(32), None
    if password:
        salt = os.urandom(16)
        pw = salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()
    DB.execute("INSERT INTO users VALUES(?,?,?,?,?)", (uid, email, pw, sha(token), json.dumps(profile)))
    return token

def login(email, password):
    row = DB.execute("SELECT id,pw FROM users WHERE email=?", (email,)).fetchone()
    if row and row[1]:
        salt, h = row[1].split(":")
        test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
        if secrets.compare_digest(h, test):
            token = secrets.token_urlsafe(32)
            DB.execute("UPDATE users SET token=? WHERE id=?", (sha(token), row[0]))
            return token
    raise ValueError("Invalid email or password")

def auth(header):
    token = (header or "").removeprefix("Bearer ").strip()
    row = DB.execute("SELECT id FROM users WHERE token=?", (sha(token),)).fetchone()
    if not row:
        raise PermissionError("Invalid token")
    return row[0]

def profile(uid):
    return json.loads(DB.execute("SELECT profile FROM users WHERE id=?", (uid,)).fetchone()[0])

def violation(d, diet, allergens):
    have = d.get("allergens")
    if have is not None and d["veg_type"] == "egg":
        have = [*have, "egg"]
    if allergens and have is None:
        return "allergen data missing"
    if norm(have) & allergens:
        return "contains " + ", ".join(norm(have) & allergens)
    label = d["veg_type"]
    veg = label == "veg"
    if diet == "veg" and not veg:
        return "not vegetarian"
    if diet == "jain" and not (veg and truthy(pick(d, "jain_friendly", "is_jain", "jain"))):
        return "not Jain-friendly"
    if diet == "eggetarian" and label == "nonveg":
        return "not eggetarian"

def is_open(r):
    return truthy(pick(r, "is_open", "open", "status", default=True))

def city(r): return str(pick(r, "city", default="")).lower()

def eta(uid, r, d=None):
    p = profile(uid)
    lat, lng = pick(r, "lat", "latitude"), pick(r, "lng", "lon", "longitude")
    peers = [x for x in R.values() if city(x) == city(r)]
    km = 3.0
    if lat is not None:
        ulat = p.get("lat") or sum(float(pick(x, "lat", "latitude")) for x in peers) / len(peers)
        ulng = p.get("lng") or sum(float(pick(x, "lng", "lon", "longitude")) for x in peers) / len(peers)
        km = math.hypot(float(lat) - ulat, (float(lng) - ulng) * math.cos(math.radians(ulat))) * 111
    prep = pick(d or {}, "prep_minutes", default=20)
    return round(float(prep) + km * 4)

def dish_view(uid, i):
    d = D[i]
    rid = str(pick(d, "restaurant_id"))
    r = R[rid]
    return dict(dish_id=i, name=str(pick(d, "name")), restaurant_id=rid, restaurant=str(pick(r, "name")),
                price=float(pick(d, "price")), rating=float(pick(d, "rating", default=pick(r, "rating", default=0))),
                spice=str(pick(d, "spice_level", "spice", default="")), allergens=sorted(norm(pick(d, "allergens"))),
                eta_min=eta(uid, r, d), open=is_open(r))

def search(uid, query="", cuisine="", max_price=None, min_rating=None, max_eta=None, diet="", exclude_allergens=None, restaurant_id="", limit=10, min_spice=0):
    p = profile(uid)
    bad = norm(p.get("allergens")) | norm(exclude_allergens)
    out = []
    for i, d in D.items():
        r = R.get(str(pick(d, "restaurant_id")))
        if not r or (not restaurant_id and not is_open(r)) or (restaurant_id and str(pick(d, "restaurant_id")) != restaurant_id):
            continue
        if p.get("city") and city(r) != p["city"].lower():
            continue
        if violation(d, p.get("diet"), bad) or (diet and violation(d, diet, set())):
            continue
        text = f"{pick(d,'name')} {pick(r,'name')} {pick(d,'cuisine')} {pick(r,'cuisine','cuisines')}".lower()
        if query.lower() not in text or cuisine.lower() not in text:
            continue
        if d["spice_level"] < min_spice:
            continue
        v = dish_view(uid, i)
        if (max_price and v["price"] > max_price) or (min_rating and v["rating"] < min_rating) or (max_eta and v["eta_min"] > max_eta):
            continue
        out.append(v)
    return sorted(out, key=lambda v: (-v["rating"], v["price"]))[:limit]

def get_cart(uid):
    row = DB.execute("SELECT data FROM carts WHERE uid=?", (uid,)).fetchone()
    c = json.loads(row[0]) if row else {"items": {}, "allergens": [], "diets": []}
    items = [{**dish_view(uid, i), "qty": q} for i, q in c["items"].items()]
    return c, {"items": items, "total": sum(x["price"] * x["qty"] for x in items)}

def check(uid, c):
    p = profile(uid)
    bad = norm(p.get("allergens")) | set(c["allergens"])
    for i in c["items"]:
        for diet in [p.get("diet"), *c["diets"]]:
            why = violation(D[i], diet, bad)
            if why:
                raise ValueError(f"Blocked {pick(D[i], 'name')}: {why}")
        r = R[str(pick(D[i], "restaurant_id"))]
        if not is_open(r):
            raise ValueError("Restaurant is closed")
        if p.get("city") and city(r) != p["city"].lower():
            raise ValueError("Restaurant is outside your city")

def add(uid, dish_id, qty=1, diet="", exclude_allergens=None):
    c, _ = get_cart(uid)
    c["allergens"] = sorted(set(c["allergens"]) | norm(exclude_allergens))
    c["diets"] = sorted(set(c["diets"]) | ({diet} if diet else set()))
    if qty <= 0:
        c["items"].pop(dish_id, None)
    else:
        if dish_id not in D:
            raise ValueError("Unknown dish_id")
        if any(pick(D[i], "restaurant_id") != pick(D[dish_id], "restaurant_id") for i in c["items"]):
            raise ValueError("Cart has another restaurant; remove those items first (qty=0)")
        c["items"][dish_id] = min(qty, 20)
    check(uid, c)
    DB.execute("INSERT OR REPLACE INTO carts VALUES(?,?)", (uid, json.dumps(c)))
    return get_cart(uid)[1]

def preview(uid):
    c, view = get_cart(uid)
    if not c["items"]:
        raise ValueError("Cart is empty")
    check(uid, c)
    cid = secrets.token_urlsafe(12)
    DB.execute("INSERT INTO confirms(id,uid,hash,expires) VALUES(?,?,?,?)", (cid, uid, sha(json.dumps(view["items"], sort_keys=True)), time.time() + 300))
    budget = profile(uid).get("budget")
    return {**view, "confirmation_id": cid, "over_budget": bool(budget and view["total"] > budget), "needs_high_value_confirm": view["total"] > 2000}

def place(uid, confirmation_id, confirm_high_value=False):
    c, view = get_cart(uid)
    check(uid, c)
    if view["total"] > 2000 and not confirm_high_value:
        raise ValueError("Above ₹2000: ask the user again, then set confirm_high_value")
    used = DB.execute("UPDATE confirms SET used=1 WHERE id=? AND uid=? AND used=0 AND expires>? AND hash=?",
                      (confirmation_id, uid, time.time(), sha(json.dumps(view["items"], sort_keys=True))))
    if used.rowcount != 1:
        raise ValueError("Invalid or expired confirmation id, or cart changed. Call preview_order again")
    oid = uuid.uuid4().hex[:10]
    DB.execute("INSERT INTO orders(id,uid,data,created) VALUES(?,?,?,?)", (oid, uid, json.dumps(view), time.time()))
    DB.execute("DELETE FROM carts WHERE uid=?", (uid,))
    return track(uid, oid)

STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def track(uid, order_id):
    row = DB.execute("SELECT data,created,cancelled FROM orders WHERE id=? AND uid=?", (order_id, uid)).fetchone()
    if not row:
        raise ValueError("Order not found")
    status = "CANCELLED" if row[2] else STEPS[min(int((time.time() - row[1]) // 60), 4)]
    return {"order_id": order_id, "status": status, "total": json.loads(row[0])["total"]}

def cancel(uid, order_id):
    if track(uid, order_id)["status"] not in STEPS[:2]:
        raise ValueError("Too late to cancel")
    DB.execute("UPDATE orders SET cancelled=1 WHERE id=?", (order_id,))
    return track(uid, order_id)

for email, diet in (("veg@demo.com", "veg"), ("nonveg@demo.com", "nonveg")):
    if not DB.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        create_user({"diet": diet, "allergens": [], "city": "Bengaluru", "budget": 500}, email, "demo12345")
