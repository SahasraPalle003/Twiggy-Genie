
import { useState } from "react";
import {
  Sparkles, MessageCircle, ShoppingBag, Utensils,
  ArrowRight, MapPin, ShieldCheck, Send,
  Plus, Minus, Trash2, Bot
} from "lucide-react";
import "./App.css";

const API = "";

type Page = "home" | "login" | "chat";

type Dish = {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  price: number;
  veg_type: string;
  spice_level: string;
  rating: number;
  allergens: string[];
};

type CartItem = {
  id: string;
  name: string;
  price: number;
  qty: number;
};

function App() {
  const [page, setPage] = useState<Page>("home");
  const [city, setCity] = useState("Hyderabad");
  const [diet, setDiet] = useState("veg");
  const [budget, setBudget] = useState("500");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<string[]>([]);

  const [menu, setMenu] = useState<Dish[]>([]);
  const [cart, setCart] = useState<CartItem[]>([]);

  const [orderPreview, setOrderPreview] = useState<any>(null);
  const [confirmationId, setConfirmationId] = useState("");
  const [orderMessage, setOrderMessage] = useState("");
  const [orderLoading, setOrderLoading] = useState(false);

  const toggleAllergen = (item: string) => {
    setAllergens(old =>
      old.includes(item)
        ? old.filter(a => a !== item)
        : [...old, item]
    );
  };

  async function handleLogin() {
    setError("");

    if (!city.trim() || Number(budget) < 0) {
      setError("Please enter valid preferences.");
      return;
    }

    setLoading(true);

    try {
      const response = await fetch(`${API}/api/eval/token`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          diet,
          allergens,
          city,
          budget: Number(budget)
        })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Login failed");
      }

      sessionStorage.setItem("twiggy_token", data.token);
      setPage("chat");

    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not connect to the backend."
      );
    } finally {
      setLoading(false);
    }
  }

  async function sendMessage() {
    const text = message.trim();
    if (!text) return;

    setMessages(old => [...old, text]);
    setMessage("");

    try {
      const token = sessionStorage.getItem("twiggy_token");

      const response = await fetch("/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({ message: text }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Chat request failed");
      }

      setMessages(old => [...old, data.reply]);

      if (data.menu && Array.isArray(data.menu.dishes)) {
        setMenu(data.menu.dishes);
      }

      console.log("Genie response:", data);
      console.log("Filtered menu:", data.menu?.dishes);

    } catch (error) {
      console.error("Chat error:", error);

      setMessages(old => [
        ...old,
        "Sorry, I couldn't connect to Genie. Please try again.",
      ]);
    }
  }

  async function addToCart(dish: Dish) {
    try {
      const token = sessionStorage.getItem("twiggy_token");

      const response = await fetch("/cart/add", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          dish_id: dish.id,
          quantity: 1
        }),
      });

      const data = await response.json();

      // Debugging information for Add to Cart
      console.log("ADD TO CART STATUS:", response.status);
      console.log("ADD TO CART RESPONSE:", data);
      console.log("DISH SENT:", dish);

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : JSON.stringify(data.detail || "Could not add item")
        );
      }

      setCart(old => {
        const existing = old.find(item => item.id === dish.id);

        if (existing) {
          return old.map(item =>
            item.id === dish.id
              ? { ...item, qty: item.qty + 1 }
              : item
          );
        }

        return [
          ...old,
          {
            id: dish.id,
            name: dish.name,
            price: dish.price,
            qty: 1
          }
        ];
      });

      setOrderPreview(null);
      setConfirmationId("");
      setOrderMessage("Item added to your cart!");

    } catch (error) {
      console.error("Add to cart error:", error);

      setOrderMessage(
        error instanceof Error
          ? error.message
          : "Add to cart failed"
      );
    }
  }

  async function previewOrder() {
    setOrderLoading(true);
    setOrderMessage("");

    try {
      const token = sessionStorage.getItem("twiggy_token");

      const response = await fetch("/order/preview", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${token}`
        }
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Preview failed");
      }

      setOrderPreview(data.preview);
      setConfirmationId(data.confirmation_id);
      setOrderMessage("Review your order and confirm when ready.");

    } catch (error) {
      setOrderMessage(
        error instanceof Error
          ? error.message
          : "Preview failed"
      );
    } finally {
      setOrderLoading(false);
    }
  }

  async function confirmOrder() {
    if (!confirmationId) return;

    setOrderLoading(true);
    setOrderMessage("");

    try {
      const token = sessionStorage.getItem("twiggy_token");

      const response = await fetch("/order/place", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          confirmation_id: confirmationId
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Order placement failed");
      }

      setOrderMessage("Order placed successfully! " + data.result);
      setCart([]);
      setOrderPreview(null);
      setConfirmationId("");

    } catch (error) {
      setOrderMessage(
        error instanceof Error
          ? error.message
          : "Order placement failed"
      );
    } finally {
      setOrderLoading(false);
    }
  }

  function logout() {
    sessionStorage.removeItem("twiggy_token");
    setMessages([]);
    setCart([]);
    setPage("home");
  }

  const total = cart.reduce(
    (sum, item) => sum + item.price * item.qty,
    0
  );

  return (
    <div className="app">

      {page === "home" && (
        <div className="landing">
          <nav className="navbar">
            <div className="brand">
              <div className="brand-icon"><Sparkles /></div>
              <span>Twiggy Genie</span>
            </div>

            <button
              className="outline-btn"
              onClick={() => setPage("login")}
            >
              Login
            </button>
          </nav>

          <section className="hero">
            <div className="hero-content">
              <span className="eyebrow">
                <Sparkles size={15} /> YOUR PERSONAL AI FOOD ASSISTANT
              </span>

              <h1>
                Your cravings.<br />
                <span>Your AI Genie.</span>
              </h1>

              <p>
                Discover restaurants, explore menus and order your
                favourite food through a simple conversation with AI.
              </p>

              <button
                className="primary-btn"
                onClick={() => setPage("login")}
              >
                Get Started <ArrowRight size={18} />
              </button>

              <div className="features">
                <span><Bot size={17}/> AI-powered ordering</span>
                <span><ShieldCheck size={17}/> Smart food preferences</span>
              </div>
            </div>

            <div className="hero-art">
              <div className="food-circle">
                <img
                  src="https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?w=800"
                  alt="Delicious food"
                />
              </div>

              <div className="floating-card">
                <Sparkles size={19}/>
                <div>
                  <strong>Meet your Genie</strong>
                  <small>Tell us what you're craving!</small>
                </div>
              </div>
            </div>
          </section>

          <section className="home-bottom">
            <h2>Food ordering, made smarter.</h2>

            <div className="feature-grid">
              <div className="feature-card">
                <MessageCircle />
                <h3>Just tell Genie</h3>
                <p>Describe what you want in natural language.</p>
              </div>

              <div className="feature-card">
                <Utensils />
                <h3>Discover food</h3>
                <p>Explore restaurants and their actual menus.</p>
              </div>

              <div className="feature-card">
                <ShoppingBag />
                <h3>Order with confidence</h3>
                <p>Review your cart before confirming your order.</p>
              </div>
            </div>
          </section>
        </div>
      )}

      {page === "login" && (
        <div className="login-page">
          <div className="login-card">
            <button
              className="back-btn"
              onClick={() => setPage("home")}
            >
              ← Back to home
            </button>

            <div className="login-heading">
              <div className="brand-icon"><Sparkles /></div>
              <h1>Welcome to Twiggy Genie</h1>
              <p>Let's personalise your food experience.</p>
            </div>

            <label>Delivery city</label>

            <div className="input-wrap">
              <MapPin size={18}/>
              <select
                value={city}
                onChange={e => setCity(e.target.value)}
              >
                {["Hyderabad", "Bengaluru", "Mumbai", "Delhi", "Chennai", "Pune"].map(c =>
                  <option key={c} value={c}>{c}</option>
                )}
              </select>
            </div>

            <label>Food preference</label>

            <select
              className="normal-input"
              value={diet}
              onChange={e => setDiet(e.target.value)}
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>

            <label>Allergies to avoid</label>

            <div className="allergen-grid">
              {["peanut", "dairy", "egg", "gluten", "shellfish", "soy", "tree_nut"].map(a =>
                <button
                  key={a}
                  className={allergens.includes(a) ? "allergen selected" : "allergen"}
                  onClick={() => toggleAllergen(a)}
                  type="button"
                >
                  {allergens.includes(a) ? "✓ " : ""}{a.replace("_", " ")}
                </button>
              )}
            </div>

            <label>My food budget (₹)</label>

            <input
              className="normal-input"
              type="number"
              min="0"
              value={budget}
              onChange={e => setBudget(e.target.value)}
            />

            {error && <p className="error">{error}</p>}

            <button
              className="primary-btn full-btn"
              onClick={handleLogin}
              disabled={loading}
            >
              {loading ? "Connecting..." : "Login and meet Genie"}
              {!loading && <ArrowRight size={18}/>}
            </button>

            <p className="privacy-note">
              Your preferences help Genie find suitable food for you.
            </p>
          </div>
        </div>
      )}

      {page === "chat" && (
        <div className="chat-layout">

          {/* MENU PANEL */}
          <aside className="menu-panel">
            <div className="menu-heading">
              <h2><Utensils size={20} /> Explore Menu</h2>
              <span>{menu.length} dishes</span>
            </div>

            <div className="menu-list">
              {menu.length === 0 ? (
                <div className="menu-empty">
                  <Utensils size={35} />
                  <h3>No menu displayed yet</h3>
                  <p>Ask Genie to find food. Matching dishes will appear here.</p>
                </div>
              ) : (
                menu.map((dish) => (
                  <div className="dish-card" key={dish.id}>
                    <div className="dish-top">
                      <h3>{dish.name}</h3>
                      <strong>₹{dish.price}</strong>
                    </div>

                    <p className="restaurant-name">
                      {dish.restaurant_name}
                    </p>

                    <div className="dish-details">
                      <span>{dish.veg_type}</span>
                      <span>{dish.spice_level} spice</span>
                      <span>⭐ {dish.rating}</span>
                    </div>

                    <button
                      className="add-cart-btn"
                      onClick={() => addToCart(dish)}
                    >
                      <Plus size={15} /> Add to Cart
                    </button>
                  </div>
                ))
              )}
            </div>
          </aside>

          {/* CHAT PANEL */}
          <main className="chat-main">
            <header className="chat-header">
              <div>
                <h2>Genie AI Assistant</h2>
                <small>
                  <span className="online-dot" /> Ready to help you order
                </small>
              </div>

              <button
                className="browse-btn"
                onClick={() => setMessage("Show me all available food")}
              >
                <Utensils size={17} /> Browse food
              </button>
            </header>

            <div className="conversation">
              {messages.length === 0 ? (
                <div className="welcome">
                  <div className="welcome-icon">
                    <Sparkles size={30} />
                  </div>

                  <h1>Hey there! What are you craving?</h1>
                  <p>
                    I'm Genie, your AI food assistant.
                    Tell me what you feel like eating.
                  </p>

                  <div className="suggestions">
                    {[
                      "Find spicy vegetarian food under ₹300",
                      "Show me restaurants in Hyderabad",
                      "Find food without peanuts",
                      "I want something delicious for dinner"
                    ].map(s => (
                      <button
                        key={s}
                        onClick={() => setMessage(s)}
                      >
                        {s} <ArrowRight size={15} />
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="message-list">
                  {messages.map((m, i) => (
                    <div className="user-message" key={i}>{m}</div>
                  ))}
                </div>
              )}
            </div>

            <div className="chat-input-area">
              <div className="chat-input">
                <input
                  value={message}
                  onChange={e => setMessage(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && sendMessage()}
                  placeholder="Ask Genie anything about food..."
                />

                <button onClick={sendMessage}>
                  <Send size={19} />
                </button>
              </div>

              <small>
                Genie uses your food preferences to help find suitable dishes.
              </small>
            </div>
          </main>

          {/* CART PANEL */}
          <aside className="cart-panel">
            <div className="cart-heading">
              <h2><ShoppingBag size={20} /> Your Cart</h2>
              <span>{cart.reduce((s, x) => s + x.qty, 0)} items</span>
            </div>

            {cart.length === 0 ? (
              <div className="empty-cart">
                <ShoppingBag size={36} />
                <h3>Your cart is empty</h3>
                <p>Explore food with Genie and add your favourites here.</p>
              </div>
            ) : (
              <>
                {cart.map((item, i) => (
                  <div className="cart-item" key={i}>
                    <div className="cart-item-info">
                      <strong>{item.name}</strong>
                      <small>₹{item.price} each</small>

                      <div className="quantity">
                        <button onClick={() =>
                          setCart(old => old.map((x, j) =>
                            j === i
                              ? { ...x, qty: Math.max(1, x.qty - 1) }
                              : x
                          ))
                        }>
                          <Minus size={13} />
                        </button>

                        {item.qty}

                        <button onClick={() =>
                          setCart(old => old.map((x, j) =>
                            j === i ? { ...x, qty: x.qty + 1 } : x
                          ))
                        }>
                          <Plus size={13} />
                        </button>

                        <button onClick={() =>
                          setCart(old => old.filter((_, j) => j !== i))
                        }>
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>

                    <strong>₹{item.price * item.qty}</strong>
                  </div>
                ))}

                <div className="cart-total">
                  <strong>Total</strong>
                  <strong>₹{total}</strong>
                </div>

                <button
                  className="primary-btn full-btn"
                  onClick={previewOrder}
                  disabled={orderLoading || cart.length === 0}
                >
                  {orderLoading ? "Processing..." : "Preview Order"}
                </button>

                {orderPreview && (
                  <div className="order-preview">
                    <h3>Order Preview</h3>

                    <pre>
                      {JSON.stringify(orderPreview, null, 2)}
                    </pre>

                    <button
                      className="primary-btn full-btn"
                      onClick={confirmOrder}
                      disabled={orderLoading}
                    >
                      {orderLoading ? "Placing Order..." : "Confirm & Place Order"}
                    </button>
                  </div>
                )}

                {orderMessage && (
                  <p className="order-message">{orderMessage}</p>
                )}
              </>
            )}

            {cart.length === 0 && orderMessage && (
              <p className="order-message">{orderMessage}</p>
            )}
          </aside>
        </div>
      )}

    </div>
  );
}

export default App;
