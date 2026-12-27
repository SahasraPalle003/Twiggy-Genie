
import json
from pathlib import Path

from sqlalchemy import text

from app.db import engine


# Dataset folder
DATA_DIR = Path(r"E:\data\twiggy_genie_v1")


def load_json(filename):
    file_path = DATA_DIR / filename

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def seed_restaurants():
    restaurants = load_json("restaurants.json")

    query = text("""
        INSERT INTO restaurants (
            id, name, city, cuisine, description,
            lat, lng, rating, open_hours, is_open, price_band
        )
        VALUES (
            :id, :name, :city, :cuisine, :description,
            :lat, :lng, :rating, :open_hours, :is_open, :price_band
        )
        ON CONFLICT (id) DO NOTHING
    """)

    with engine.begin() as connection:
        connection.execute(query, restaurants)

    print(f"Restaurants processed: {len(restaurants)}")


def seed_dishes():
    dishes = load_json("dishes.json")

    query = text("""
        INSERT INTO dishes (
            id, restaurant_id, name, veg_type,
            jain_friendly, spice_level, allergens,
            price, prep_minutes, rating
        )
        VALUES (
            :id, :restaurant_id, :name, :veg_type,
            :jain_friendly, :spice_level, CAST(:allergens AS JSONB),
            :price, :prep_minutes, :rating
        )
        ON CONFLICT (id) DO NOTHING
    """)

    for dish in dishes:
        dish["allergens"] = json.dumps(dish["allergens"])

    with engine.begin() as connection:
        connection.execute(query, dishes)

    print(f"Dishes processed: {len(dishes)}")


if __name__ == "__main__":
    seed_restaurants()
    seed_dishes()
    print("Dataset import completed!")
