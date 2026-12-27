
import httpx

from pydantic import AnyHttpUrl
from mcp.server.mcpserver import MCPServer
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token
from starlette.responses import JSONResponse
from contextvars import ContextVar
from typing import Literal
COMMERCE_API = "http://127.0.0.1:8000"

user_auth_token = ContextVar("user_auth_token", default=None)
class TwiggyTokenVerifier(TokenVerifier):

    async def verify_token(self, token: str) -> AccessToken | None:

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{COMMERCE_API}/api/me",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=10
                )

            if response.status_code != 200:
                return None

            user = response.json()

            return AccessToken(
                token=token,
                client_id=str(user["user_id"]),
                subject=str(user["user_id"]),
                scopes=["user"]
            )

        except (httpx.HTTPError, KeyError, ValueError):
            return None


mcp = MCPServer("Twiggy Genie")



# 2. Register the tool
@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    veg_type: str | None = None,
    max_price: float | None = None
) -> dict:

    """Search restaurants using filters.
    Use city for location.
    Use cuisine only for food cuisines such as Indian, Chinese or Italian.
    Use veg_type for dietary preference: veg, nonveg or egg.
    Use min_rating for minimum restaurant rating.
    Use max_price for maximum dish price.
    For vegetarian requests, always use veg_type='veg', NOT cuisine='vegetarian'.
    """

    params = {
        "city": city,
        "cuisine": cuisine,
        "min_rating": min_rating,
        "veg_type": veg_type,
        "max_price": max_price
    }

    params = {
        key: value
        for key, value in params.items()
        if value is not None
    }

    response = httpx.get(
        "http://127.0.0.1:8000/api/restaurants",
        params=params,
        timeout=10
    )

    response.raise_for_status()

    return response.json()

@mcp.tool()
def find_restaurant(restaurant_name: str) -> dict:
    """Find a restaurant by its name and return its ID.

    Use this tool when the customer mentions a restaurant by name
    and you need its restaurant_id before calling get_menu.
    """

    response = httpx.get(
        "http://127.0.0.1:8000/api/restaurants",
        timeout=10
    )

    response.raise_for_status()

    data = response.json()
    restaurants = data["restaurants"]

    search_name = restaurant_name.strip().lower()

    matches = [
        restaurant
        for restaurant in restaurants
        if search_name == restaurant["name"].strip().lower()
    ]

    if not matches:
        matches = [
            restaurant
            for restaurant in restaurants
            if search_name in restaurant["name"].strip().lower()
        ]

    return {
        "count": len(matches),
        "restaurants": [
            {
                "id": restaurant["id"],
                "name": restaurant["name"],
                "city": restaurant["city"],
                "is_open": restaurant["is_open"]
            }
            for restaurant in matches
        ]
    }


@mcp.tool()
def get_menu(
    restaurant_id: str,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None,
    spice_level: Literal["low", "medium", "high"] | None = None,
    max_price: float | None = None
) -> dict:
    """Get restaurant menu with optional spice-level and price filtering."""

    params = {}

    if delivery_lat is not None:
        params["delivery_lat"] = delivery_lat

    if delivery_lng is not None:
        params["delivery_lng"] = delivery_lng

    response = httpx.get(
        f"http://127.0.0.1:8000/api/restaurants/{restaurant_id}/menu",
        params=params,
        timeout=10
    )

    response.raise_for_status()
    menu = response.json()

    spice_ranges = {
        "low": (0, 1),
        "medium": (2, 3),
        "high": (4, 5)
    }

    # Apply spice-level filter
    if spice_level is not None:
        spice_level = spice_level.lower()

        if spice_level not in spice_ranges:
            raise ValueError(
                "Invalid spice level. Choose low, medium, or high."
            )

        minimum, maximum = spice_ranges[spice_level]

        menu["dishes"] = [
            dish for dish in menu["dishes"]
            if minimum <= dish["spice_level"] <= maximum
        ]

    # Apply maximum individual dish price filter
    if max_price is not None:
        menu["dishes"] = [
            dish for dish in menu["dishes"]
            if dish["price"] <= max_price
        ]

    menu["count"] = len(menu["dishes"])

    return menu

@mcp.tool()
async def add_to_cart(
    dish_id: str,
    quantity: int = 1
) -> dict:
    """Add a dish to the authenticated user's cart."""

    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{COMMERCE_API}/api/cart/add",
            json={
                "dish_id": dish_id,
                "quantity": quantity
            },
            headers=headers,
            timeout=10
        )

    response.raise_for_status()
    return response.json()
class AuthHeaderMiddleware:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = list(scope.get("headers", []))

        token = None

        for key, value in headers:
            if key.lower() == b"x-mcp-remote-auth":
                token = value.decode()
                break

        if token is None:
            for key, value in headers:
                if key.lower() == b"authorization":
                    token = value.decode()
                    break

        if token and not token.startswith("Bearer "):
            token = f"Bearer {token}"

        if not token:
            response = JSONResponse(
                {"error": "Missing bearer token"},
                status_code=401
            )
            await response(scope, receive, send)
            return

        try:
            async with httpx.AsyncClient() as client:
                result = await client.get(
                    f"{COMMERCE_API}/api/me",
                    headers={"Authorization": token},
                    timeout=10
                )

            if result.status_code != 200:
                response = JSONResponse(
                    {"error": "Invalid or expired token"},
                    status_code=401
                )
                await response(scope, receive, send)
                return

        except httpx.HTTPError:
            response = JSONResponse(
                {"error": "Commerce API unavailable"},
                status_code=503
            )
            await response(scope, receive, send)
            return

        token_context = user_auth_token.set(token)

        try:
            await self.app(scope, receive, send)
        finally:
            user_auth_token.reset(token_context)
def get_user_auth_headers():
    token = user_auth_token.get()

    if not token:
        raise ValueError("User authentication token is missing")

    return {
        "Authorization": token
    }

@mcp.tool()
async def view_cart() -> dict:
    """View the authenticated user's current cart."""

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{COMMERCE_API}/api/cart",
            headers=headers,
            timeout=10
        )

    response.raise_for_status()
    return response.json()


@mcp.tool()
async def preview_order() -> dict:
    """Preview the current cart and generate an order confirmation ID."""

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{COMMERCE_API}/api/orders/preview",
            headers=headers,
            timeout=10
        )

    print("\n===== PREVIEW ORDER DEBUG =====")
    print("STATUS CODE:", response.status_code)
    print("RESPONSE:", response.text)
    print("===============================\n")

    response.raise_for_status()
    return response.json()
@mcp.tool()
async def place_order(confirmation_id: str) -> dict:
    """Place an order using a valid, unexpired preview confirmation ID."""

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{COMMERCE_API}/api/orders/place",
            json={"confirmation_id": confirmation_id},
            headers=headers,
            timeout=10
        )

    response.raise_for_status()
    return response.json()


@mcp.tool()
async def track_order(order_id: str) -> dict:
    """Track an order belonging to the authenticated user."""

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{COMMERCE_API}/api/orders/track",
            json={"order_id": order_id},
            headers=headers,
            timeout=10
        )

    response.raise_for_status()
    return response.json()


@mcp.tool()
async def cancel_order(order_id: str) -> dict:
    """Cancel an eligible order belonging to the authenticated user."""

    headers = get_user_auth_headers()

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{COMMERCE_API}/api/orders/cancel",
            json={"order_id": order_id},
            headers=headers,
            timeout=10
        )

    response.raise_for_status()
    return response.json()
if __name__ == "__main__":
    import uvicorn

    app = mcp.streamable_http_app()
    app = AuthHeaderMiddleware(app)

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8001
    )   