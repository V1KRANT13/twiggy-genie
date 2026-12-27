import contextlib, sqlite3
from typing import Literal
from fastapi import FastAPI, Request, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
import core

class Dish(BaseModel):
    dish_id: str; name: str; restaurant_id: str; restaurant: str; price: float
    rating: float; spice: str; allergens: list[str]; eta_min: int; open: bool
class Item(Dish):
    qty: int
class Cart(BaseModel):
    items: list[Item]; total: float
class Preview(Cart):
    confirmation_id: str; over_budget: bool; needs_high_value_confirm: bool
class Order(BaseModel):
    order_id: str; status: str; total: float
class Profile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str
    budget: float = 500
    address: str = ""
class Account(BaseModel):
    email: str; password: str; profile: Profile | None = None

mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

def me(ctx: Context):
    return core.auth(ctx.request_context.request.headers.get("authorization"))

@mcp.tool()
def search_restaurants(ctx: Context, query: str = "", cuisine: str = "", max_price: float | None = None, min_rating: float | None = None,
                       max_eta: int | None = None, diet: str = "", exclude_allergens: list[str] | None = None, min_spice: int = 0) -> list[Dish]:
    """Search orderable dishes across open restaurants. Already filtered by the user's diet and allergens."""
    return core.search(me(ctx), query, cuisine, max_price, min_rating, max_eta, diet, exclude_allergens, min_spice=min_spice)

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> list[Dish]:
    """Safe dishes on one restaurant's menu."""
    return core.search(me(ctx), restaurant_id=restaurant_id, limit=100)

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, qty: int = 1, diet: str = "", exclude_allergens: list[str] | None = None) -> Cart:
    """Set a dish quantity (0 removes). Pass any extra diet or allergy the user mentioned."""
    return core.add(me(ctx), dish_id, qty, diet, exclude_allergens)

@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Show the cart."""
    return core.get_cart(me(ctx))[1]

@mcp.tool()
def preview_order(ctx: Context) -> Preview:
    """Preview the order and get a confirmation id. Show it and wait for the user's yes."""
    return core.preview(me(ctx))

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str, confirm_high_value: bool = False) -> Order:
    """Place the order only after the user approved the preview."""
    return core.place(me(ctx), confirmation_id, confirm_high_value)

@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Order status."""
    return core.track(me(ctx), order_id)

@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel before preparation starts."""
    return core.cancel(me(ctx), order_id)

mcp_app = mcp.streamable_http_app()

@contextlib.asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

@app.middleware("http")
async def guard(req: Request, call_next):
    if req.url.path.startswith("/mcp"):
        try:
            core.auth(req.headers.get("authorization"))
        except PermissionError:
            return JSONResponse({"error": "unauthorized"}, 401, {"WWW-Authenticate": "Bearer"})
    return await call_next(req)

@app.exception_handler(ValueError)
def bad(req, e): return JSONResponse({"error": str(e)}, 400)
@app.exception_handler(PermissionError)
def denied(req, e): return JSONResponse({"error": str(e)}, 401)

@app.post("/api/eval/token")
def eval_token(p: Profile): return {"token": core.create_user(p.model_dump())}

@app.post("/api/signup")
def signup(a: Account):
    if not a.profile or len(a.password) < 8:
        raise ValueError("Profile and 8+ character password required")
    try:
        return {"token": core.create_user(a.profile.model_dump(), a.email, a.password)}
    except sqlite3.IntegrityError:
        raise ValueError("Email already registered")

@app.post("/api/login")
def log_in(a: Account): return {"token": core.login(a.email, a.password)}

@app.get("/api/search")
def api_search(query: str = "", cuisine: str = "", max_price: float | None = None, min_rating: float | None = None, max_eta: int | None = None, diet: str = "", authorization: str = Header("")):
    return core.search(core.auth(authorization), query, cuisine, max_price, min_rating, max_eta, diet)
@app.get("/api/restaurants/{rid}/menu")
def menu(rid: str, authorization: str = Header("")): return core.search(core.auth(authorization), restaurant_id=rid, limit=100)
@app.get("/api/cart")
def cart(authorization: str = Header("")): return core.get_cart(core.auth(authorization))[1]
@app.post("/api/cart")
def cart_add(dish_id: str, qty: int = 1, authorization: str = Header("")): return core.add(core.auth(authorization), dish_id, qty)
@app.post("/api/orders/preview")
def api_preview(authorization: str = Header("")): return core.preview(core.auth(authorization))
@app.post("/api/orders")
def api_place(confirmation_id: str, confirm_high_value: bool = False, authorization: str = Header("")): return core.place(core.auth(authorization), confirmation_id, confirm_high_value)
@app.get("/api/orders/{oid}")
def api_track(oid: str, authorization: str = Header("")): return core.track(core.auth(authorization), oid)
@app.delete("/api/orders/{oid}")
def api_cancel(oid: str, authorization: str = Header("")): return core.cancel(core.auth(authorization), oid)

import agent
app.include_router(agent.router)
app.mount("/", mcp_app)
