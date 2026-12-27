
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.db import engine


def preview_order(user_id):
    with engine.begin() as connection:

        # 1. Get the user's active cart
        cart = connection.execute(
            text("""
                SELECT cart_id
                FROM carts
                WHERE user_id = :user_id
                  AND status = 'active'
            """),
            {"user_id": user_id}
        ).mappings().first()

        if not cart:
            raise ValueError("Your cart is empty")

        cart_id = cart["cart_id"]

        # 2. Fetch cart items and user preferences
        result = connection.execute(
            text("""
                SELECT
                    d.id AS dish_id,
                    d.name AS dish_name,
                    d.price,
                    d.veg_type,
                    d.jain_friendly,
                    d.allergens AS dish_allergens,
                    ci.quantity,
                    r.id AS restaurant_id,
                    r.name AS restaurant_name,
                    r.is_open,
                    u.diet,
                    u.allergens AS user_allergens,
                    u.budget
                FROM cart_items AS ci
                JOIN dishes AS d
                    ON d.id = ci.dish_id
                JOIN restaurants AS r
                    ON r.id = d.restaurant_id
                JOIN users AS u
                    ON u.user_id = :user_id
                WHERE ci.cart_id = :cart_id
            """),
            {
                "cart_id": cart_id,
                "user_id": user_id
            }
        )

        rows = result.mappings().all()

        if not rows:
            raise ValueError("Your cart is empty")

        # 3. Validate restaurant
        restaurant_ids = {row["restaurant_id"] for row in rows}

        if len(restaurant_ids) > 1:
            raise ValueError(
                "Please order from only one restaurant at a time"
            )

        if not all(row["is_open"] for row in rows):
            raise ValueError("Restaurant is currently closed")

        # 4. Validate dietary restrictions and allergens again
        for row in rows:
            diet = row["diet"]
            veg_type = row["veg_type"]

            if diet == "veg" and veg_type != "veg":
                raise ValueError("Cart contains a non-vegetarian dish")

            if diet == "jain":
                if veg_type != "veg" or not row["jain_friendly"]:
                    raise ValueError("Cart contains a non-Jain-friendly dish")

            if diet == "eggetarian" and veg_type == "nonveg":
                raise ValueError("Cart contains a non-vegetarian dish")

            dish_allergens = set(row["dish_allergens"] or [])
            user_allergens = set(row["user_allergens"] or [])

            if dish_allergens.intersection(user_allergens):
                raise ValueError("Cart contains a dish with a restricted allergen")

        # 5. Calculate total
        total = sum(
            row["price"] * row["quantity"]
            for row in rows
        )

        budget = rows[0]["budget"]

        if total > budget:
            raise ValueError(
                f"Cart total exceeds your budget of {budget}"
            )

        # 6. Generate a temporary confirmation ID
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

        confirmation = connection.execute(
            text("""
                INSERT INTO order_confirmations (
                    user_id,
                    cart_id,
                    total_amount,
                    expires_at
                )
                VALUES (
                    :user_id,
                    :cart_id,
                    :total_amount,
                    :expires_at
                )
                RETURNING confirmation_id
            """),
            {
                "user_id": user_id,
                "cart_id": cart_id,
                "total_amount": total,
                "expires_at": expires_at
            }
        )

        confirmation_id = confirmation.scalar_one()

        return {
            "confirmation_id": str(confirmation_id),
            "expires_at": expires_at.isoformat(),
            "restaurant": rows[0]["restaurant_name"],
            "items": [
                {
                    "dish_id": row["dish_id"],
                    "dish_name": row["dish_name"],
                    "quantity": row["quantity"],
                    "price": float(row["price"]),
                    "line_total": float(row["price"] * row["quantity"])
                }
                for row in rows
            ],
            "total": float(total),
            "budget": float(budget),
            "message": "Please review your order and confirm before placing it."
        }
def place_order(user_id, confirmation_id):
    with engine.begin() as connection:

        # 1. Verify and lock the confirmation
        confirmation = connection.execute(
            text("""
                SELECT *
                FROM order_confirmations
                WHERE confirmation_id = :confirmation_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "confirmation_id": confirmation_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not confirmation:
            raise ValueError("Invalid confirmation ID")

        if confirmation["used_at"] is not None:
            raise ValueError("This confirmation has already been used")

        if confirmation["expires_at"] <= datetime.now(timezone.utc):
            raise ValueError("Confirmation has expired. Please preview again")

        # 2. Verify the cart is still active
        cart = connection.execute(
            text("""
                SELECT cart_id
                FROM carts
                WHERE cart_id = :cart_id
                  AND user_id = :user_id
                  AND status = 'active'
                FOR UPDATE
            """),
            {
                "cart_id": confirmation["cart_id"],
                "user_id": user_id
            }
        ).mappings().first()

        if not cart:
            raise ValueError("Cart is no longer active")

        # 3. Fetch current cart items and user preferences
        rows = connection.execute(
            text("""
                SELECT
                    d.id AS dish_id,
                    d.name AS dish_name,
                    d.price,
                    d.veg_type,
                    d.jain_friendly,
                    d.allergens AS dish_allergens,
                    ci.quantity,
                    r.id AS restaurant_id,
                    r.name AS restaurant_name,
                    r.is_open,
                    u.diet,
                    u.allergens AS user_allergens,
                    u.budget
                FROM cart_items ci
                JOIN dishes d ON d.id = ci.dish_id
                JOIN restaurants r ON r.id = d.restaurant_id
                JOIN users u ON u.user_id = :user_id
                WHERE ci.cart_id = :cart_id
            """),
            {
                "user_id": user_id,
                "cart_id": confirmation["cart_id"]
            }
        ).mappings().all()

        if not rows:
            raise ValueError("Your cart is empty")

        # 4. Validate restaurant
        restaurant_ids = {row["restaurant_id"] for row in rows}

        if len(restaurant_ids) != 1:
            raise ValueError("Order must contain dishes from one restaurant")

        if not all(row["is_open"] for row in rows):
            raise ValueError("Restaurant is currently closed")

        # 5. Recheck dietary restrictions and allergens
        for row in rows:
            if row["diet"] == "veg" and row["veg_type"] != "veg":
                raise ValueError("Non-vegetarian dish found")

            if row["diet"] == "jain":
                if row["veg_type"] != "veg" or not row["jain_friendly"]:
                    raise ValueError("Non-Jain-friendly dish found")

            if row["diet"] == "eggetarian" and row["veg_type"] == "nonveg":
                raise ValueError("Non-vegetarian dish found")

            if set(row["dish_allergens"] or []).intersection(
                set(row["user_allergens"] or [])
            ):
                raise ValueError("Restricted allergen found")

        # 6. Recalculate and validate total
        total = sum(row["price"] * row["quantity"] for row in rows)

        if total != confirmation["total_amount"]:
            raise ValueError("Cart has changed. Please preview your order again")

        if total > rows[0]["budget"]:
            raise ValueError("Order exceeds your budget")

        # 7. Create the order
        order = connection.execute(
            text("""
                INSERT INTO orders (
                    user_id,
                    restaurant_id,
                    confirmation_id,
                    total_amount,
                    status
                )
                VALUES (
                    :user_id,
                    :restaurant_id,
                    :confirmation_id,
                    :total,
                    'PLACED'
                )
                RETURNING order_id
            """),
            {
                "user_id": user_id,
                "restaurant_id": rows[0]["restaurant_id"],
                "confirmation_id": confirmation_id,
                "total": total
            }
        )

        order_id = order.scalar_one()

        # 8. Insert order items
        for row in rows:
            connection.execute(
                text("""
                    INSERT INTO order_items (
                        order_id,
                        dish_id,
                        quantity,
                        price
                    )
                    VALUES (
                        :order_id,
                        :dish_id,
                        :quantity,
                        :price
                    )
                """),
                {
                    "order_id": order_id,
                    "dish_id": row["dish_id"],
                    "quantity": row["quantity"],
                    "price": row["price"]
                }
            )

        # 9. Mark confirmation as used
        connection.execute(
            text("""
                UPDATE order_confirmations
                SET used_at = NOW()
                WHERE confirmation_id = :confirmation_id
            """),
            {"confirmation_id": confirmation_id}
        )

        # 10. Close the cart
        connection.execute(
            text("""
                UPDATE carts
                SET status = 'checked_out',
                    updated_at = NOW()
                WHERE cart_id = :cart_id
            """),
            {"cart_id": confirmation["cart_id"]}
        )

        return {
            "message": "Order placed successfully",
            "order_id": str(order_id),
            "restaurant": rows[0]["restaurant_name"],
            "total": float(total),
            "status": "PLACED"
        }
def track_order(user_id, order_id):
    with engine.connect() as connection:

        # 1. Fetch the order belonging to this user
        order = connection.execute(
            text("""
                SELECT
                    o.order_id,
                    o.status,
                    o.total_amount,
                    o.created_at,
                    o.updated_at,
                    r.name AS restaurant_name
                FROM orders AS o
                JOIN restaurants AS r
                    ON r.id = o.restaurant_id
                WHERE o.order_id = :order_id
                  AND o.user_id = :user_id
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not order:
            raise ValueError("Order not found")

        # 2. Fetch ordered dishes
        items = connection.execute(
            text("""
                SELECT
                    d.name AS dish_name,
                    oi.quantity,
                    oi.price
                FROM order_items AS oi
                JOIN dishes AS d
                    ON d.id = oi.dish_id
                WHERE oi.order_id = :order_id
            """),
            {"order_id": order_id}
        ).mappings().all()

        return {
            "order_id": str(order["order_id"]),
            "restaurant": order["restaurant_name"],
            "status": order["status"],
            "total": float(order["total_amount"]),
            "items": [
                {
                    "dish_name": item["dish_name"],
                    "quantity": item["quantity"],
                    "price": float(item["price"])
                }
                for item in items
            ],
            "created_at": order["created_at"].isoformat(),
            "updated_at": order["updated_at"].isoformat()
        }
def cancel_order(user_id, order_id):
    with engine.begin() as connection:

        # 1. Find and lock the order belonging to this user
        order = connection.execute(
            text("""
                SELECT order_id, status
                FROM orders
                WHERE order_id = :order_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not order:
            raise ValueError("Order not found")

        # 2. Check whether cancellation is allowed
        if order["status"] not in ("PLACED", "ACCEPTED"):
            raise ValueError(
                f"Order cannot be cancelled because its status is {order['status']}"
            )

        # 3. Update order status
        connection.execute(
            text("""
                UPDATE orders
                SET status = 'CANCELLED',
                    updated_at = NOW()
                WHERE order_id = :order_id
            """),
            {"order_id": order_id}
        )

        return {
            "message": "Order cancelled successfully",
            "order_id": str(order_id),
            "status": "CANCELLED"
        }
def update_order_status(user_id, order_id, new_status):

    allowed_transitions = {
        "PLACED": "ACCEPTED",
        "ACCEPTED": "PREPARING",
        "PREPARING": "OUT_FOR_DELIVERY",
        "OUT_FOR_DELIVERY": "DELIVERED"
    }

    with engine.begin() as connection:

        order = connection.execute(
            text("""
                SELECT order_id, status
                FROM orders
                WHERE order_id = :order_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not order:
            raise ValueError("Order not found")

        current_status = order["status"]

        expected_status = allowed_transitions.get(current_status)

        if expected_status != new_status:
            raise ValueError(
                f"Invalid status transition: {current_status} to {new_status}"
            )

        connection.execute(
            text("""
                UPDATE orders
                SET status = :new_status,
                    updated_at = NOW()
                WHERE order_id = :order_id
            """),
            {
                "new_status": new_status,
                "order_id": order_id
            }
        )

        return {
            "message": "Order status updated successfully",
            "order_id": str(order_id),
            "previous_status": current_status,
            "current_status": new_status
        }
def update_order_status(user_id, order_id, new_status):

    allowed_transitions = {
        "PLACED": "ACCEPTED",
        "ACCEPTED": "PREPARING",
        "PREPARING": "OUT_FOR_DELIVERY",
        "OUT_FOR_DELIVERY": "DELIVERED"
    }

    with engine.begin() as connection:

        order = connection.execute(
            text("""
                SELECT order_id, status
                FROM orders
                WHERE order_id = :order_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not order:
            raise ValueError("Order not found")

        current_status = order["status"]
        expected_status = allowed_transitions.get(current_status)

        if expected_status != new_status:
            raise ValueError(
                f"Invalid status transition: {current_status} to {new_status}"
            )

        connection.execute(
            text("""
                UPDATE orders
                SET status = :new_status,
                    updated_at = NOW()
                WHERE order_id = :order_id
            """),
            {
                "new_status": new_status,
                "order_id": order_id
            }
        )

        return {
            "message": "Order status updated successfully",
            "order_id": str(order_id),
            "previous_status": current_status,
            "current_status": new_status
        }