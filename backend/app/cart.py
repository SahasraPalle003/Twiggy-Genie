
from sqlalchemy import text
from app.db import engine


def get_or_create_cart(user_id):
    with engine.begin() as connection:
        result = connection.execute(
            text("""
                SELECT cart_id
                FROM carts
                WHERE user_id = :user_id
                  AND status = 'active'
            """),
            {"user_id": user_id}
        )

        cart = result.first()

        if cart:
            return str(cart.cart_id)

        result = connection.execute(
            text("""
                INSERT INTO carts (user_id)
                VALUES (:user_id)
                RETURNING cart_id
            """),
            {"user_id": user_id}
        )

        return str(result.scalar_one())


def add_to_cart(user_id, dish_id, quantity=1):
    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    cart_id = get_or_create_cart(user_id)

    with engine.begin() as connection:

        # Fetch dish and user dietary information
        dish = connection.execute(
            text("""
                SELECT
                    d.id,
                    d.veg_type,
                    d.jain_friendly,
                    d.allergens,
                    u.diet,
                    u.allergens AS user_allergens
                FROM dishes AS d
                JOIN restaurants AS r
                    ON r.id = d.restaurant_id
                JOIN users AS u
                    ON u.user_id = :user_id
                WHERE d.id = :dish_id
                  AND r.is_open = TRUE
            """),
            {
                "dish_id": dish_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not dish:
            raise ValueError("Dish not found or restaurant is closed")

        # Check dietary restrictions
        diet = dish["diet"]
        veg_type = dish["veg_type"]

        if diet == "veg" and veg_type != "veg":
            raise ValueError("This dish is not vegetarian")

        if diet == "jain":
            if veg_type != "veg" or not dish["jain_friendly"]:
                raise ValueError("This dish is not Jain-friendly")

        if diet == "eggetarian" and veg_type == "nonveg":
            raise ValueError("Non-vegetarian dishes are not allowed")

        # Check allergens
        dish_allergens = set(dish["allergens"] or [])
        user_allergens = set(dish["user_allergens"] or [])

        if dish_allergens.intersection(user_allergens):
            raise ValueError("Dish contains an allergen in your profile")

        # Add dish or increase existing quantity
        connection.execute(
            text("""
                INSERT INTO cart_items (cart_id, dish_id, quantity)
                VALUES (:cart_id, :dish_id, :quantity)
                ON CONFLICT (cart_id, dish_id)
                DO UPDATE SET
                    quantity = cart_items.quantity + EXCLUDED.quantity
            """),
            {
                "cart_id": cart_id,
                "dish_id": dish_id,
                "quantity": quantity
            }
        )

    return {
        "message": "Dish added to cart",
        "cart_id": cart_id
    }


def view_cart(user_id):
    cart_id = get_or_create_cart(user_id)

    with engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT
                    d.id AS dish_id,
                    d.name AS dish_name,
                    d.price,
                    ci.quantity,
                    (d.price * ci.quantity) AS line_total
                FROM cart_items AS ci
                JOIN dishes AS d
                    ON d.id = ci.dish_id
                WHERE ci.cart_id = :cart_id
                ORDER BY ci.added_at
            """),
            {"cart_id": cart_id}
        )

        rows = result.mappings().all()

    items = []
    total = 0

    for row in rows:
        item = dict(row)
        item["price"] = float(item["price"])
        item["line_total"] = float(item["line_total"])
        total += item["line_total"]
        items.append(item)

    return {
        "cart_id": cart_id,
        "items": items,
        "total": total
    }
def update_cart_item(user_id, dish_id, quantity):
    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero")

    with engine.begin() as connection:
        result = connection.execute(
            text("""
                UPDATE cart_items
                SET quantity = :quantity
                WHERE dish_id = :dish_id
                  AND cart_id IN (
                      SELECT cart_id
                      FROM carts
                      WHERE user_id = :user_id
                        AND status = 'active'
                  )
                RETURNING dish_id
            """),
            {
                "user_id": user_id,
                "dish_id": dish_id,
                "quantity": quantity
            }
        )

        if not result.first():
            raise ValueError("Dish not found in your cart")

        # Invalidate previous order confirmations
        connection.execute(
            text("""
                UPDATE order_confirmations
                SET expires_at = NOW()
                WHERE user_id = :user_id
                  AND used_at IS NULL
                  AND expires_at > NOW()
            """),
            {"user_id": user_id}
        )

    return {"message": "Cart quantity updated successfully"}
def remove_from_cart(user_id, dish_id):
    with engine.begin() as connection:
        result = connection.execute(
            text("""
                DELETE FROM cart_items
                WHERE dish_id = :dish_id
                  AND cart_id IN (
                      SELECT cart_id
                      FROM carts
                      WHERE user_id = :user_id
                        AND status = 'active'
                  )
                RETURNING dish_id
            """),
            {
                "user_id": user_id,
                "dish_id": dish_id
            }
        )

        if not result.first():
            raise ValueError("Dish not found in your cart")

        # Invalidate previous order confirmations
        connection.execute(
            text("""
                UPDATE order_confirmations
                SET expires_at = NOW()
                WHERE user_id = :user_id
                  AND used_at IS NULL
                  AND expires_at > NOW()
            """),
            {"user_id": user_id}
        )

    return {"message": "Dish removed from cart successfully"}
def clear_cart(user_id):
    with engine.begin() as connection:
        connection.execute(
            text("""
                DELETE FROM cart_items
                WHERE cart_id IN (
                    SELECT cart_id
                    FROM carts
                    WHERE user_id = :user_id
                      AND status = 'active'
                )
            """),
            {"user_id": user_id}
        )

        connection.execute(
            text("""
                UPDATE order_confirmations
                SET expires_at = NOW()
                WHERE user_id = :user_id
                  AND used_at IS NULL
                  AND expires_at > NOW()
            """),
            {"user_id": user_id}
        )

    return {"message": "Cart cleared successfully"}