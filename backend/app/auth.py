
import secrets
import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.db import engine


def create_user_token(profile):
    user_id = str(uuid.uuid4())

    # Generate a secure random token
    token = secrets.token_urlsafe(32)

    # Store only the hash, not the original token
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    expires_at = datetime.now(timezone.utc) + timedelta(days=1)

    with engine.begin() as connection:

        # Create user
        connection.execute(
            text("""
                INSERT INTO users (
                    user_id, city, diet, allergens, budget
                )
                VALUES (
                    :user_id, :city, :diet,
                    CAST(:allergens AS JSONB), :budget
                )
            """),
            {
                "user_id": user_id,
                "city": profile["city"],
                "diet": profile["diet"],
                "allergens": __import__("json").dumps(
                    profile["allergens"]
                ),
                "budget": profile["budget"]
            }
        )

        # Store token hash
        connection.execute(
            text("""
                INSERT INTO auth_tokens (
                    user_id, token_hash, expires_at
                )
                VALUES (
                    :user_id, :token_hash, :expires_at
                )
            """),
            {
                "user_id": user_id,
                "token_hash": token_hash,
                "expires_at": expires_at
            }
        )

    return token

def get_user_from_token(token):
    # Convert the received token into its SHA-256 hash
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    # Find the matching token and its associated user
    query = text("""
        SELECT
            u.user_id,
            u.city,
            u.diet,
            u.allergens,
            u.budget,
            u.address
        FROM auth_tokens AS at
        JOIN users AS u
            ON u.user_id = at.user_id
        WHERE at.token_hash = :token_hash
          AND at.expires_at > NOW()
          AND at.revoked_at IS NULL
    """)

    with engine.connect() as connection:
        result = connection.execute(
            query,
            {"token_hash": token_hash}
        )

        user = result.mappings().first()

    if user is None:
        return None

    return dict(user)
