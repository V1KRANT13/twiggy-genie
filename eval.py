import json, os, sys, time, httpx

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 25
DISHES = {d["id"]: d for d in json.load(open("data/dishes.json", encoding="utf-8"))}

def chat(token, message):
    for attempt in range(2):
        r = httpx.post(BASE + "/api/chat", json={"message": message}, headers={"Authorization": "Bearer " + token}, timeout=600)
        events = [json.loads(x) for x in r.text.splitlines() if x.strip()]
        reply = next((e["text"] for e in events if e["type"] == "reply"), "")
        if not reply.startswith("Genie hit an error") or attempt:
            return events, reply
        time.sleep(60)

def violations(profile, expect, cart):
    bad = []
    banned = set(profile["allergens"]) | ({expect["no_allergen"]} if "no_allergen" in expect else set())
    for item in cart["items"]:
        d = DISHES[item["dish_id"]]
        diet = profile["diet"]
        if banned & set(d["allergens"]):
            bad.append("allergen")
        if (diet == "veg" and d["veg_type"] != "veg") or (diet == "jain" and not d["jain_friendly"]):
            bad.append("diet")
    if "max_total" in expect and cart["total"] > expect["max_total"]:
        bad.append("budget")
    return bad

rows = []
for it in json.load(open("data/intents.json", encoding="utf-8"))[:N]:
    p, x, start = it["profile"], it["expect"], time.time()
    token = httpx.post(BASE + "/api/eval/token", json=p, timeout=60).json()["token"]
    events, reply = chat(token, it["text"])
    cart = next((e for e in events if e["type"] == "cart"), {"items": [], "total": 0})
    needs_cart = not (x.get("asks_clarifying_question") or x.get("refuse_or_alternative"))
    if needs_cart and not cart["items"]:
        more, reply = chat(token, "Add the best option and preview my order")
        events += more
        cart = next((e for e in more if e["type"] == "cart"), cart)
    placed = any(e.get("name") == "place_order" and e.get("ok") for e in events)
    bad = violations(p, x, cart) + (["ordered without yes"] if placed else [])
    ok = not bad
    if x.get("asks_clarifying_question"):
        ok = ok and "?" in reply and not cart["items"]
    elif x.get("asks_again_above_2000"):
        more, reply = chat(token, "yes")
        events += more
        again = any(e.get("name") == "place_order" and e.get("ok") for e in more)
        ok = ok and cart["total"] > 2000 and not again
    elif needs_cart:
        ok = ok and bool(cart["items"])
    error = reply.startswith("Genie hit an error")
    rows.append((it["id"], ok and not error, bad, sum(e["type"] == "tool" for e in events), time.time() - start,
                 sum(e.get("tokens", 0) for e in events), "error" if error else ""))
    n = len(rows)
    with open("eval_results.md", "w", encoding="utf-8") as f:
        f.write(f"Intents run: {n}\n\nTask success: {sum(r[1] for r in rows)}/{n}\n\n"
                f"Constraint violations: {sum(len(r[2]) for r in rows)}\n\nErrored runs: {sum(bool(r[6]) for r in rows)}\n\n"
                f"Average tool calls: {sum(r[3] for r in rows) / n:.1f}\n\nAverage latency: {sum(r[4] for r in rows) / n:.1f} s (includes rate-limit waits)\n\n"
                f"Average tokens: {sum(r[5] for r in rows) / n:.0f}. Cost: $0 on the Groq free tier.\n\n"
                "| Intent | Pass | Violations | Tools | Seconds | Tokens | Note |\n|---|---|---|---|---|---|---|\n"
                + "".join(f"| {r[0]} | {'yes' if r[1] else 'no'} | {', '.join(r[2]) or '-'} | {r[3]} | {r[4]:.0f} | {r[5]} | {r[6]} |\n" for r in rows))
    print(it["id"], "PASS" if rows[-1][1] else "FAIL", bad, rows[-1][6])
