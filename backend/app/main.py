
from fastapi import FastAPI
from sqlalchemy import text
import math
from app.db import engine
from typing import Literal
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.auth import create_user_token, get_user_from_token
from app.cart import (
    add_to_cart,
    view_cart,
    update_cart_item,
    remove_from_cart,
    clear_cart
)
from app.orders import (
    preview_order,
    place_order,
    track_order,
    cancel_order,
    update_order_status
)
from app.auth import create_user_token
from pydantic import BaseModel, Field

app = FastAPI(title="Twiggy Genie API")
security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    user = get_user_from_token(token)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    return user
@app.get("/api/me")
def get_my_profile(user: dict = Depends(get_current_user)):
    return user
class TokenProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    city: str
    budget: float
class PreferencesUpdate(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str]
    budget: float = Field(ge=0)
class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, gt=0)
class PlaceOrderRequest(BaseModel):
    confirmation_id: str
class UpdateCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(gt=0)
class TrackOrderRequest(BaseModel):
    order_id: str  
class UpdateOrderStatusRequest(BaseModel):
    order_id: str
    status: Literal[
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED"
    ] 
@app.put("/api/me/preferences")
def update_preferences(
    request: PreferencesUpdate,
    user=Depends(get_current_user)
):
    import json

    with engine.begin() as connection:
        connection.execute(
            text("""
                UPDATE users
                SET diet = :diet,
                    allergens = CAST(:allergens AS JSONB),
                    budget = :budget
                WHERE user_id = :user_id
            """),
            {
                "diet": request.diet,
                "allergens": json.dumps(request.allergens),
                "budget": request.budget,
                "user_id": user["user_id"]
            }
        )

    return {
        "message": "Preferences updated successfully",
        "diet": request.diet,
        "allergens": request.allergens,
        "budget": request.budget
    }
@app.post("/api/eval/token")
def generate_token(profile: TokenProfile):
    token = create_user_token(profile.model_dump())

    return {
        "token": token
    }

def calculate_distance(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius * c

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "Backend is running"
    }



@app.get("/api/restaurants")
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    veg_type: str | None = None,
    max_price: float | None = None
):
    query = text("""
       
SELECT *
FROM restaurants r
WHERE
    (
        CAST(:city AS VARCHAR) IS NULL
        OR LOWER(r.city) = LOWER(CAST(:city AS VARCHAR))
    )

    AND
    (
        CAST(:cuisine AS VARCHAR) IS NULL
        OR LOWER(r.cuisine) = LOWER(CAST(:cuisine AS VARCHAR))
    )

    AND
    (
        CAST(:min_rating AS DOUBLE PRECISION) IS NULL
        OR r.rating >= CAST(:min_rating AS DOUBLE PRECISION)
    )

    AND
    (
        CAST(:veg_type AS VARCHAR) IS NULL
        OR EXISTS (
            SELECT 1
            FROM dishes d
            WHERE d.restaurant_id = r.id
            AND d.veg_type = CAST(:veg_type AS VARCHAR)
        )
    )

    AND
    (
        CAST(:max_price AS NUMERIC) IS NULL
        OR EXISTS (
            SELECT 1
            FROM dishes d
            WHERE d.restaurant_id = r.id
            AND d.price <= CAST(:max_price AS NUMERIC)
        )
    )

ORDER BY r.id

    """)

    params = {
        "city": city,
        "cuisine": cuisine,
        "min_rating": min_rating,
        "veg_type": veg_type,
        "max_price": max_price
    }

    with engine.connect() as connection:
        result = connection.execute(query, params)
        restaurants = [dict(row) for row in result.mappings()]

    return {
        "count": len(restaurants),
        "restaurants": restaurants
    }


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    delivery_lat: float | None = None,
    delivery_lng: float | None = None
):
    query = text("""
        SELECT
            d.*,
            r.lat AS restaurant_lat,
            r.lng AS restaurant_lng
        FROM dishes d
        JOIN restaurants r ON d.restaurant_id = r.id
        WHERE d.restaurant_id = :restaurant_id
        ORDER BY d.id
    """)

    with engine.connect() as connection:
        result = connection.execute(
            query,
            {"restaurant_id": restaurant_id}
        )
        dishes = [dict(row) for row in result.mappings()]

    for dish in dishes:
        if delivery_lat is not None and delivery_lng is not None:

            distance = calculate_distance(
                dish["restaurant_lat"],
                dish["restaurant_lng"],
                delivery_lat,
                delivery_lng
            )

            travel_minutes = math.ceil((distance / 25) * 60)

            dish["distance_km"] = round(distance, 2)
            dish["travel_minutes"] = travel_minutes

            dish["delivery_eta_minutes"] = (
                dish["prep_minutes"] + travel_minutes
            )

            total_minutes = dish["delivery_eta_minutes"]
            hours = total_minutes // 60
            minutes = total_minutes % 60

            dish["delivery_eta"] = (
                f"{hours} hours {minutes} minutes"
            )

        dish.pop("restaurant_lat")
        dish.pop("restaurant_lng")

    return {
        "restaurant_id": restaurant_id,
        "count": len(dishes),
        "dishes": dishes
    }
@app.post("/api/cart/add")
def add_dish(
    request: AddToCartRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return add_to_cart(
            user["user_id"],
            request.dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.get("/api/cart")
def get_cart(user=Depends(get_current_user)):
    return view_cart(user["user_id"])


class UpdateCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(gt=0)


@app.put("/api/cart/item")
def update_dish(
    request: UpdateCartItemRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return update_cart_item(
            user["user_id"],
            request.dish_id,
            request.quantity
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete("/api/cart/item/{dish_id}")
def remove_dish(
    dish_id: str,
    user: dict = Depends(get_current_user)
):
    try:
        return remove_from_cart(user["user_id"], dish_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.delete("/api/cart")
def empty_cart(user: dict = Depends(get_current_user)):
    return clear_cart(user["user_id"])
@app.post("/api/orders/preview")
def preview_my_order(user: dict = Depends(get_current_user)):
    try:
        return preview_order(user["user_id"])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
@app.post("/api/orders/place")
def place_my_order(
    request: PlaceOrderRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return place_order(
            user["user_id"],
            request.confirmation_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
@app.post("/api/orders/track")
def track_my_order(
    request: TrackOrderRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return track_order(
            user["user_id"],
            request.order_id
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))
@app.post("/api/orders/cancel")
def cancel_my_order(
    request: TrackOrderRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return cancel_order(
            user["user_id"],
            request.order_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
@app.patch("/api/orders/status")
def update_my_order_status(
    request: UpdateOrderStatusRequest,
    user: dict = Depends(get_current_user)
):
    try:
        return update_order_status(
            user["user_id"],
            request.order_id,
            request.status
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))