
import sqlite3
from datetime import datetime, date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

# ==========================================================
# MEALPAY - EMBEDDED FINANCE FOOD ORDERING PLATFORM
# Academic prototype: all payments are simulated
# ==========================================================

DB_PATH = Path(__file__).with_name("mealpay.db")

st.set_page_config(
    page_title="MealPay | FinTech Platform",
    page_icon="🍽️",
    layout="wide"
)

# ---------------- DATABASE CONNECTION ----------------

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def execute(sql, params=(), fetch=False):
    with get_connection() as conn:
        cursor = conn.execute(sql, params)
        if fetch:
            return cursor.fetchall()
        conn.commit()
        return cursor.lastrowid


def initialize_database():
    schema = """
    CREATE TABLE IF NOT EXISTS customers (
        customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS merchants (
        merchant_id INTEGER PRIMARY KEY AUTOINCREMENT,
        merchant_name TEXT NOT NULL,
        category TEXT NOT NULL,
        commission_rate REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS menu_items (
        item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        merchant_id INTEGER NOT NULL,
        item_name TEXT NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        is_available INTEGER DEFAULT 1,
        FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id)
    );

    CREATE TABLE IF NOT EXISTS wallets (
        wallet_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER UNIQUE NOT NULL,
        balance REAL NOT NULL DEFAULT 0,
        FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
    );

    CREATE TABLE IF NOT EXISTS wallet_transactions (
        transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        wallet_id INTEGER NOT NULL,
        transaction_type TEXT NOT NULL,
        amount REAL NOT NULL,
        reference TEXT,
        description TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (wallet_id) REFERENCES wallets(wallet_id)
    );

    CREATE TABLE IF NOT EXISTS orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        merchant_id INTEGER NOT NULL,
        subtotal REAL NOT NULL,
        platform_fee REAL NOT NULL,
        total_amount REAL NOT NULL,
        payment_method TEXT NOT NULL,
        payment_status TEXT NOT NULL,
        order_status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
        FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id)
    );

    CREATE TABLE IF NOT EXISTS order_items (
        order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        item_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        line_total REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(order_id),
        FOREIGN KEY (item_id) REFERENCES menu_items(item_id)
    );

    CREATE TABLE IF NOT EXISTS split_bills (
        split_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        participant_name TEXT NOT NULL,
        amount REAL NOT NULL,
        status TEXT DEFAULT 'Pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );

    CREATE TABLE IF NOT EXISTS meal_passes (
        pass_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        plan_name TEXT NOT NULL,
        monthly_price REAL NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        status TEXT NOT NULL,
        FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
    );

    CREATE TABLE IF NOT EXISTS merchant_settlements (
        settlement_id INTEGER PRIMARY KEY AUTOINCREMENT,
        merchant_id INTEGER NOT NULL,
        order_id INTEGER NOT NULL,
        gross_amount REAL NOT NULL,
        commission_amount REAL NOT NULL,
        net_amount REAL NOT NULL,
        settlement_status TEXT DEFAULT 'Pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY (merchant_id) REFERENCES merchants(merchant_id),
        FOREIGN KEY (order_id) REFERENCES orders(order_id)
    );
    """

    with get_connection() as conn:
        conn.executescript(schema)

    # Demo customer
    if not execute("SELECT * FROM customers LIMIT 1", fetch=True):
        now = datetime.now().isoformat(timespec="seconds")

        execute(
            """INSERT INTO customers
            (full_name,email,phone,created_at)
            VALUES(?,?,?,?)""",
            ("Ayesha Khan", "ayesha@example.com",
             "03001234567", now)
        )

        customer = execute(
            "SELECT * FROM customers WHERE email=?",
            ("ayesha@example.com",), True
        )[0]

        execute(
            "INSERT INTO wallets(customer_id,balance) VALUES(?,?)",
            (customer["customer_id"], 2500)
        )

        wallet = execute(
            "SELECT * FROM wallets WHERE customer_id=?",
            (customer["customer_id"],), True
        )[0]

        execute(
            """INSERT INTO wallet_transactions
            (wallet_id,transaction_type,amount,reference,
             description,created_at)
            VALUES(?,?,?,?,?,?)""",
            (
                wallet["wallet_id"], "Credit", 2500,
                "WELCOME-001", "Opening demo balance", now
            )
        )

    # Demo restaurants and food menu
    if not execute("SELECT * FROM merchants LIMIT 1", fetch=True):

        restaurants = [
            ("Campus Bites", "Fast Food", 0.05),
            ("Green Bowl", "Healthy Food", 0.04),
            ("Desi Kitchen", "Pakistani Food", 0.06)
        ]

        for restaurant in restaurants:
            execute(
                """INSERT INTO merchants
                (merchant_name,category,commission_rate)
                VALUES(?,?,?)""",
                restaurant
            )

        menu = {
            "Campus Bites": [
                ("Chicken Burger", "Grilled burger with fries", 650),
                ("Zinger Roll", "Crispy chicken roll", 420),
                ("Loaded Fries", "Cheese and sauce fries", 380)
            ],
            "Green Bowl": [
                ("Chicken Salad Bowl", "Fresh chicken salad", 720),
                ("Avocado Sandwich", "Healthy sandwich", 580),
                ("Fresh Juice", "Seasonal fresh juice", 250)
            ],
            "Desi Kitchen": [
                ("Chicken Biryani", "Traditional biryani", 480),
                ("Chicken Karahi", "Half portion karahi", 950),
                ("Daal Chawal", "Lentils with rice", 320)
            ]
        }

        merchants = execute("SELECT * FROM merchants", fetch=True)

        for merchant in merchants:
            for item in menu[merchant["merchant_name"]]:
                execute(
                    """INSERT INTO menu_items
                    (merchant_id,item_name,description,price)
                    VALUES(?,?,?,?)""",
                    (merchant["merchant_id"], *item)
                )


# ---------------- GENERAL FUNCTIONS ----------------

def money(amount):
    return f"PKR {float(amount):,.2f}"


def get_customer(email):
    rows = execute(
        """SELECT c.*,w.wallet_id,w.balance
        FROM customers c
        JOIN wallets w ON c.customer_id=w.customer_id
        WHERE c.email=?""",
        (email,), True
    )
    return rows[0]


def wallet_change(customer_id, amount, txn_type,
                  reference, description):
    """Update demo wallet and create transaction record."""

    with get_connection() as conn:
        conn.execute("BEGIN")

        wallet = conn.execute(
            "SELECT * FROM wallets WHERE customer_id=?",
            (customer_id,)
        ).fetchone()

        if wallet is None:
            raise ValueError("Wallet not found")

        new_balance = float(wallet["balance"]) + amount

        if new_balance < 0:
            raise ValueError("Insufficient wallet balance")

        conn.execute(
            "UPDATE wallets SET balance=? WHERE wallet_id=?",
            (new_balance, wallet["wallet_id"])
        )

        conn.execute(
            """INSERT INTO wallet_transactions
            (wallet_id,transaction_type,amount,reference,
             description,created_at)
            VALUES(?,?,?,?,?,?)""",
            (
                wallet["wallet_id"], txn_type, abs(amount),
                reference, description,
                datetime.now().isoformat(timespec="seconds")
            )
        )

        conn.commit()

    return new_balance


# ---------------- START APPLICATION ----------------

initialize_database()

# ---------------- CUSTOM DESIGN ----------------

st.markdown("""
<style>
.stApp {
    background: linear-gradient(180deg,#f3f8fc,#ffffff);
}
.hero {
    background: linear-gradient(110deg,#102f4a,#117e79);
    padding: 28px;
    border-radius: 18px;
    color: white;
    margin-bottom: 20px;
}
.hero h1 {
    color: white;
    font-size: 38px;
}
.hero p {
    color: #e5ffff;
    font-size: 16px;
}
div[data-testid="stMetric"] {
    background: white;
    padding: 15px;
    border-radius: 12px;
    border: 1px solid #e1eaf0;
}
.stButton button {
    border-radius: 10px;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
    <h1>🍽️ MealPay</h1>
    <p>Order your meal. Pay your way. Manage it all in one place.</p>
    <p>Embedded Finance | Smart Food Ordering | Digital Payments</p>
</div>
""", unsafe_allow_html=True)

# ---------------- SIDEBAR ----------------

customers = execute(
    "SELECT * FROM customers ORDER BY full_name",
    fetch=True
)

customer_options = {
    f'{c["full_name"]} ({c["email"]})': c["email"]
    for c in customers
}

selected_customer = st.sidebar.selectbox(
    "Select Demo Customer",
    list(customer_options.keys())
)

email = customer_options[selected_customer]
customer = get_customer(email)

st.sidebar.metric(
    "Wallet Balance",
    money(customer["balance"])
)

st.sidebar.caption(
    "Academic prototype: payments are simulated."
)

page = st.sidebar.radio(
    "Navigation",
    [
        "🏠 Dashboard",
        "🍔 Order Food",
        "👛 Digital Wallet",
        "👥 Split Bill",
        "🎟️ MealPass",
        "📊 Transactions",
        "🏪 Merchant Dashboard"
    ]
)

# ==========================================================
# 1. CUSTOMER DASHBOARD
# ==========================================================

if page == "🏠 Dashboard":

    st.subheader(f"Welcome, {customer['full_name']}! 👋")

    col1, col2, col3 = st.columns(3)

    orders_count = execute(
        "SELECT COUNT(*) AS n FROM orders WHERE customer_id=?",
        (customer["customer_id"],), True
    )[0]["n"]

    active_passes = execute(
        """SELECT COUNT(*) AS n FROM meal_passes
        WHERE customer_id=? AND status='Active' AND end_date>=?""",
        (customer["customer_id"], date.today().isoformat()), True
    )[0]["n"]

    col1.metric("Wallet Balance", money(customer["balance"]))
    col2.metric("Total Orders", orders_count)
    col3.metric("Active MealPass", active_passes)

    st.markdown("### 💳 Welcome to MealPay")

    st.write(
        "MealPay combines food ordering with financial services. "
        "Customers can order meals, pay through a demo wallet, "
        "split bills and manage meal subscriptions."
    )

    st.info(
        "Embedded Finance: financial services are integrated "
        "directly into a non-financial food ordering platform."
    )

    st.markdown("### Main Services")

    c1, c2, c3 = st.columns(3)

    c1.markdown("#### 🍔 Food Ordering")
    c1.write("Explore restaurants and order meals.")

    c2.markdown("#### 👛 Digital Wallet")
    c2.write("Manage demo balance and transactions.")

    c3.markdown("#### 👥 Bill Splitting")
    c3.write("Share meal expenses with friends.")

    st.markdown("### MealPay Benefits")

    for benefit in [
        "Seamless payment experience",
        "Group meal ordering",
        "Monthly meal subscriptions",
        "Digital transaction records",
        "Merchant settlement reports",
        "Food spending management"
    ]:
        st.write("✅ " + benefit)


# ==========================================================
# 2. FOOD ORDERING
# ==========================================================

elif page == "🍔 Order Food":

    st.subheader("🍔 Order Your Favourite Food")

    merchants = execute(
        "SELECT * FROM merchants ORDER BY merchant_name",
        fetch=True
    )

    merchant_map = {
        m["merchant_name"]: m for m in merchants
    }

    merchant_name = st.selectbox(
        "Choose Restaurant",
        list(merchant_map.keys())
    )

    merchant = merchant_map[merchant_name]

    st.caption(
        f"{merchant['category']} | "
        f"Commission: {merchant['commission_rate']*100:.0f}%"
    )

    items = execute(
        """SELECT * FROM menu_items
        WHERE merchant_id=? AND is_available=1""",
        (merchant["merchant_id"],), True
    )

    cart = []
    subtotal = 0

    st.markdown("### Available Menu")

    for item in items:

        c1, c2, c3 = st.columns([3, 1, 1])

        c1.write(f"**{item['item_name']}**")
        c1.caption(item["description"])

        c2.write(money(item["price"]))

        quantity = c3.number_input(
            "Quantity",
            min_value=0,
            max_value=20,
            value=0,
            step=1,
            key=f"quantity_{item['item_id']}"
        )

        if quantity > 0:

            line_total = item["price"] * quantity

            cart.append(
                (item, quantity, line_total)
            )

            subtotal += line_total

    fee = round(subtotal * 0.02, 2)
    total = subtotal + fee

    st.divider()

    c1, c2, c3 = st.columns(3)

    c1.metric("Subtotal", money(subtotal))
    c2.metric("Service Fee (2%)", money(fee))
    c3.metric("Total Amount", money(total))

    payment_method = st.radio(
        "Choose Payment Method",
        ["MealPay Wallet", "Cash on Delivery (Demo)"],
        horizontal=True
    )

    if st.button(
        "Place Order",
        type="primary",
        disabled=not cart,
        use_container_width=True
    ):

        if (
            payment_method == "MealPay Wallet"
            and customer["balance"] < total
        ):
            st.error(
                "Insufficient wallet balance. "
                "Please add demo funds."
            )

        else:

            now = datetime.now().isoformat(timespec="seconds")

            payment_status = (
                "Paid"
                if payment_method == "MealPay Wallet"
                else "Pay on delivery"
            )

            with get_connection() as conn:

                cursor = conn.execute(
                    """INSERT INTO orders
                    (customer_id,merchant_id,subtotal,platform_fee,
                     total_amount,payment_method,payment_status,
                     order_status,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        customer["customer_id"],
                        merchant["merchant_id"],
                        subtotal,
                        fee,
                        total,
                        payment_method,
                        payment_status,
                        "Placed",
                        now
                    )
                )

                order_id = cursor.lastrowid

                for item, qty, line_total in cart:

                    conn.execute(
                        """INSERT INTO order_items
                        (order_id,item_id,quantity,unit_price,line_total)
                        VALUES(?,?,?,?,?)""",
                        (
                            order_id,
                            item["item_id"],
                            qty,
                            item["price"],
                            line_total
                        )
                    )

                commission = round(
                    subtotal * merchant["commission_rate"], 2
                )

                net_amount = subtotal - commission

                conn.execute(
                    """INSERT INTO merchant_settlements
                    (merchant_id,order_id,gross_amount,
                     commission_amount,net_amount,
                     settlement_status,created_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    (
                        merchant["merchant_id"],
                        order_id,
                        subtotal,
                        commission,
                        net_amount,
                        "Pending",
                        now
                    )
                )

                conn.commit()

            if payment_method == "MealPay Wallet":

                wallet_change(
                    customer["customer_id"],
                    -total,
                    "Debit",
                    f"ORDER-{order_id}",
                    f"Payment for order #{order_id}"
                )

            st.success(
                f"Order #{order_id} placed successfully!"
            )

            st.write("Payment Status:", payment_status)
            st.write("Total Paid:", money(total))
            st.balloons()


# ==========================================================
# 3. DIGITAL WALLET
# ==========================================================

elif page == "👛 Digital Wallet":

    st.subheader("👛 MealPay Digital Wallet")

    customer = get_customer(email)

    st.metric(
        "Available Wallet Balance",
        money(customer["balance"])
    )

    st.markdown("### Add Funds to Wallet")

    with st.form("wallet_topup"):

        amount = st.number_input(
            "Enter Amount (PKR)",
            min_value=100,
            max_value=100000,
            value=1000,
            step=100
        )

        reference = st.text_input(
            "Transaction Reference",
            value=f"TOPUP-{datetime.now().strftime('%H%M%S')}"
        )

        submitted = st.form_submit_button(
            "Add Demo Funds",
            type="primary"
        )

    if submitted:

        wallet_change(
            customer["customer_id"],
            float(amount),
            "Credit",
            reference,
            "Demo wallet top-up"
        )

        st.success(
            f"{money(amount)} added successfully!"
        )

        st.rerun()

    st.markdown("### Wallet Features")

    st.write("✅ Digital balance management")
    st.write("✅ Transaction records")
    st.write("✅ Wallet payment at checkout")
    st.write("✅ Demo wallet top-up")
    st.write("✅ Insufficient balance validation")

    st.warning(
        "This is a simulated wallet for academic use. "
        "It does not hold or transfer real money."
    )


# ==========================================================
# 4. SPLIT BILL
# ==========================================================

elif page == "👥 Split Bill":

    st.subheader("👥 Split Your Meal Bill")

    orders = execute(
        """SELECT o.order_id,o.total_amount,o.created_at,
        m.merchant_name
        FROM orders o
        JOIN merchants m ON o.merchant_id=m.merchant_id
        WHERE o.customer_id=?
        ORDER BY o.order_id DESC""",
        (customer["customer_id"],), True
    )

    if not orders:

        st.info("Place an order first to split a bill.")

    else:

        options = {
            f"Order #{o['order_id']} - {o['merchant_name']} - "
            f"{money(o['total_amount'])}": o
            for o in orders
        }

        selected = st.selectbox(
            "Select Order",
            list(options.keys())
        )

        order = options[selected]

        with st.form("split_bill_form"):

            people = st.number_input(
                "Number of People (including you)",
                min_value=2,
                max_value=12,
                value=2
            )

            names = st.text_area(
                "Enter names, one per line",
                value="You\nFriend 1"
            )

            submitted = st.form_submit_button(
                "Create Bill Split",
                type="primary"
            )

        if submitted:

            participants = [
                n.strip()
                for n in names.splitlines()
                if n.strip()
            ]

            if len(participants) != int(people):

                st.error(
                    f"Enter exactly {int(people)} names."
                )

            else:

                share = round(
                    order["total_amount"] / int(people), 2
                )

                with get_connection() as conn:

                    for participant in participants:

                        conn.execute(
                            """INSERT INTO split_bills
                            (order_id,participant_name,amount,
                             status,created_at)
                            VALUES(?,?,?,?,?)""",
                            (
                                order["order_id"],
                                participant,
                                share,
                                "Pending",
                                datetime.now().isoformat(timespec="seconds")
                            )
                        )

                    conn.commit()

                st.success(
                    f"Bill split created! Each share: {money(share)}"
                )

                st.rerun()

        splits = execute(
            """SELECT sb.* FROM split_bills sb
            JOIN orders o ON sb.order_id=o.order_id
            WHERE o.customer_id=?
            ORDER BY sb.split_id DESC""",
            (customer["customer_id"],), True
        )

        if splits:

            st.markdown("### Bill Split Records")

            for split in splits:

                c1, c2, c3 = st.columns([3, 1, 1])

                c1.write(
                    f"{split['participant_name']} "
                    f"| Order #{split['order_id']}"
                )

                c2.write(money(split["amount"]))
                c3.write(split["status"])

                if split["status"] == "Pending":

                    if c3.button(
                        "Mark Paid",
                        key=f"paid_{split['split_id']}"
                    ):

                        execute(
                            """UPDATE split_bills
                            SET status='Paid' WHERE split_id=?""",
                            (split["split_id"],)
                        )

                        st.rerun()


# ==========================================================
# 5. MEALPASS SUBSCRIPTIONS
# ==========================================================

elif page == "🎟️ MealPass":

    st.subheader("🎟️ MealPay Subscription Plans")

    plans = {
        "Student Lunch Pass": 4500,
        "Office Meal Pass": 6500,
        "Flexible Meal Pass": 3000
    }

    selected_plan = st.selectbox(
        "Choose Your Subscription",
        list(plans.keys())
    )

    price = plans[selected_plan]

    st.metric("Monthly Price", money(price))

    st.markdown("### Subscription Benefits")

    st.write("✅ Convenient meal planning")
    st.write("✅ Monthly meal budget")
    st.write("✅ Subscription management")
    st.write("✅ Renewal reminders")
    st.write("✅ Student and office packages")

    if st.button("Activate 30-Day MealPass", type="primary"):

        start = date.today()
        end = start + timedelta(days=30)

        execute(
            """INSERT INTO meal_passes
            (customer_id,plan_name,monthly_price,
             start_date,end_date,status)
            VALUES(?,?,?,?,?,?)""",
            (
                customer["customer_id"],
                selected_plan,
                price,
                start.isoformat(),
                end.isoformat(),
                "Active"
            )
        )

        st.success(
            f"{selected_plan} activated until {end}!"
        )

        st.rerun()

    passes = execute(
        """SELECT * FROM meal_passes
        WHERE customer_id=?
        ORDER BY pass_id DESC""",
        (customer["customer_id"],), True
    )

    st.markdown("### Your Subscriptions")

    if passes:

        st.dataframe(
            pd.DataFrame([dict(p) for p in passes]),
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No active subscription yet.")


# ==========================================================
# 6. TRANSACTION HISTORY
# ==========================================================

elif page == "📊 Transactions":

    st.subheader("📊 Financial Transaction History")

    transactions = execute(
        """SELECT wt.transaction_id,wt.transaction_type,
        wt.amount,wt.reference,wt.description,wt.created_at
        FROM wallet_transactions wt
        JOIN wallets w ON wt.wallet_id=w.wallet_id
        WHERE w.customer_id=?
        ORDER BY wt.transaction_id DESC""",
        (customer["customer_id"],), True
    )

    if transactions:

        df = pd.DataFrame(
            [dict(t) for t in transactions]
        )

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        csv = df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "Download Transaction Report",
            csv,
            "mealpay_transactions.csv",
            "text/csv"
        )

    else:

        st.info("No wallet transactions available.")

    st.markdown("### Order History")

    orders = execute(
        """SELECT o.order_id,m.merchant_name,
        o.total_amount,o.payment_method,
        o.payment_status,o.order_status,o.created_at
        FROM orders o
        JOIN merchants m ON o.merchant_id=m.merchant_id
        WHERE o.customer_id=?
        ORDER BY o.order_id DESC""",
        (customer["customer_id"],), True
    )

    if orders:

        st.dataframe(
            pd.DataFrame([dict(o) for o in orders]),
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No orders available.")


# ==========================================================
# 7. MERCHANT DASHBOARD
# ==========================================================

elif page == "🏪 Merchant Dashboard":

    st.subheader("🏪 Restaurant Merchant Dashboard")

    merchants = execute(
        "SELECT * FROM merchants ORDER BY merchant_name",
        fetch=True
    )

    merchant_map = {
        m["merchant_name"]: m for m in merchants
    }

    selected_merchant = st.selectbox(
        "Select Restaurant",
        list(merchant_map.keys())
    )

    merchant = merchant_map[selected_merchant]

    metrics = execute(
        """SELECT
        COUNT(*) AS order_count,
        COALESCE(SUM(gross_amount),0) AS gross_sales,
        COALESCE(SUM(commission_amount),0) AS commission,
        COALESCE(SUM(net_amount),0) AS net_amount
        FROM merchant_settlements
        WHERE merchant_id=?""",
        (merchant["merchant_id"],), True
    )[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Orders", metrics["order_count"])
    c2.metric("Gross Sales", money(metrics["gross_sales"]))
    c3.metric("Platform Commission", money(metrics["commission"]))
    c4.metric("Merchant Settlement", money(metrics["net_amount"]))

    st.markdown("### Merchant Financial Summary")

    settlement = execute(
        """SELECT settlement_id,order_id,gross_amount,
        commission_amount,net_amount,settlement_status,created_at
        FROM merchant_settlements
        WHERE merchant_id=?
        ORDER BY settlement_id DESC""",
        (merchant["merchant_id"],), True
    )

    if settlement:

        df = pd.DataFrame(
            [dict(s) for s in settlement]
        )

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Download Settlement Report",
            df.to_csv(index=False).encode("utf-8"),
            "merchant_settlements.csv",
            "text/csv"
        )

    else:

        st.info("No merchant orders yet.")

    st.markdown("### Commission Calculation")

    st.write(
        f"Commission rate: "
        f"{merchant['commission_rate'] * 100:.0f}%"
    )

    st.write(
        "Merchant Net Settlement = Gross Sales - Commission"
    )


# ---------------- FOOTER ----------------

st.divider()

st.markdown(
    """
    <center>
    <b>🍽️ MealPay</b><br>
    Embedded Finance Academic Project<br>
    Food Ordering | Digital Payments | Financial Management
    </center>
    """,
    unsafe_allow_html=True
)

st.sidebar.divider()
st.sidebar.caption(
    "MealPay Academic Prototype | SQLite Database"
)
