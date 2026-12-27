import os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
import core

uid = core.auth(core.create_user({"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"}))
peanut = next(i for i, d in core.D.items() if "peanut" in d["allergens"])

def blocked(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False

assert blocked(core.add, uid, peanut)
safe = core.search(uid)[0]["dish_id"]
core.add(uid, safe)
assert blocked(core.place, uid, "fake-id")
cid = core.preview(uid)["confirmation_id"]
assert core.place(uid, cid)["status"] == "PLACED"
assert blocked(core.place, uid, cid)
print("All tests passed")
