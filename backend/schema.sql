
-- ==========================================
-- TWIGGY GENIE DATABASE SCHEMA
-- ==========================================

-- 1. RESTAURANTS
CREATE TABLE restaurants (
    id VARCHAR(10) PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    city VARCHAR(50) NOT NULL,
    cuisine VARCHAR(100) NOT NULL,
    description TEXT,
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    rating NUMERIC(2,1),
    open_hours VARCHAR(20),
    is_open BOOLEAN NOT NULL DEFAULT TRUE,
    price_band SMALLINT
);

-- 2. DISHES
CREATE TABLE dishes (
    id VARCHAR(10) PRIMARY KEY,
    restaurant_id VARCHAR(10) NOT NULL
        REFERENCES restaurants(id),
    name VARCHAR(150) NOT NULL,
    veg_type VARCHAR(20) NOT NULL,
    jain_friendly BOOLEAN NOT NULL DEFAULT FALSE,
    spice_level SMALLINT,
    allergens JSONB NOT NULL DEFAULT '[]'::jsonb,
    price NUMERIC(10,2) NOT NULL,
    prep_minutes SMALLINT NOT NULL,
    rating NUMERIC(2,1)
);

-- 3. USERS
CREATE TABLE users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100),
    email VARCHAR(255) UNIQUE,
    password_hash TEXT,
    city VARCHAR(50) NOT NULL,
    diet VARCHAR(20) NOT NULL,
    allergens JSONB NOT NULL DEFAULT '[]'::jsonb,
    budget NUMERIC(10,2) NOT NULL,
    address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    CHECK (jsonb_typeof(allergens) = 'array'),
    CHECK (budget >= 0),
    CHECK (
        (email IS NULL AND password_hash IS NULL)
        OR
        (email IS NOT NULL AND password_hash IS NOT NULL)
    )
);

-- 4. AUTHENTICATION TOKENS
CREATE TABLE auth_tokens (
    token_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ
);

-- 5. CARTS
CREATE TABLE carts (
    cart_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (status IN ('active', 'checked_out'))
);

-- A user can have only one active cart.
CREATE UNIQUE INDEX one_active_cart_per_user
ON carts(user_id)
WHERE status = 'active';

-- 6. CART ITEMS
CREATE TABLE cart_items (
    cart_item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cart_id UUID NOT NULL REFERENCES carts(cart_id) ON DELETE CASCADE,
    dish_id VARCHAR(10) NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (cart_id, dish_id)
);

-- 7. ORDER CONFIRMATIONS
-- A preview creates a confirmation record before an order exists.
CREATE TABLE order_confirmations (
    confirmation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id),
    cart_id UUID NOT NULL REFERENCES carts(cart_id),
    total_amount NUMERIC(10,2) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (total_amount >= 0)
);

-- 8. ORDERS
CREATE TABLE orders (
    order_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id),
    restaurant_id VARCHAR(10) NOT NULL REFERENCES restaurants(id),
    confirmation_id UUID NOT NULL UNIQUE
        REFERENCES order_confirmations(confirmation_id),
    total_amount NUMERIC(10,2) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'PLACED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (total_amount >= 0),
    CHECK (
        status IN (
            'PLACED',
            'ACCEPTED',
            'PREPARING',
            'OUT_FOR_DELIVERY',
            'DELIVERED',
            'CANCELLED'
        )
    )
);

-- 9. ORDER ITEMS
CREATE TABLE order_items (
    order_item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    dish_id VARCHAR(10) NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    price NUMERIC(10,2) NOT NULL CHECK (price >= 0)
);

-- Useful indexes for common lookups.
CREATE INDEX idx_dishes_restaurant ON dishes(restaurant_id);
CREATE INDEX idx_carts_user ON carts(user_id);
CREATE INDEX idx_cart_items_cart ON cart_items(cart_id);
CREATE INDEX idx_orders_user ON orders(user_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_auth_tokens_user ON auth_tokens(user_id);
