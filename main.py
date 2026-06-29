import requests
import time
import random
import string
import os
import sqlite3
from datetime import datetime, timedelta
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

TOKEN = "8930886146:AAHskVBFtIDy4No5LhWD2x4T3-XD4m-KVVY"
ADMIN_ID = 7240148750
URL = f"https://api.telegram.org/bot{TOKEN}"
offset = None

DB_FILE = "bot.db"
BOT_USERNAME = "cyberidleb_bot"  # غيره ليوزر بوتك الحقيقي
PREMIUM_PRICE = 500
PREMIUM_DURATION = 30
user_states = {}

# ==================== الأزرار ====================
def btn(text, callback_data="", url="", style="default", emoji_id=None):
    b = {"text": text}
    if callback_data: b["callback_data"] = callback_data
    if url: b["url"] = url
    if style and style != "default": b["style"] = style
    if emoji_id: b["icon_custom_emoji_id"] = emoji_id
    return b

def build_kb(rows):
    return {"inline_keyboard": rows}

# ==================== قاعدة البيانات ====================
def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0, total_earned INTEGER DEFAULT 0,
        total_spent INTEGER DEFAULT 0, last_daily INTEGER DEFAULT 0, referred_by INTEGER,
        ref_count INTEGER DEFAULT 0, warnings INTEGER DEFAULT 0, is_banned INTEGER DEFAULT 0,
        is_premium INTEGER DEFAULT 0, premium_until INTEGER DEFAULT 0, joined_at INTEGER DEFAULT 0,
        username TEXT, language TEXT DEFAULT 'ar')""")
    cur.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, description TEXT, price INTEGER,
        original_price INTEGER, stock INTEGER, sold INTEGER DEFAULT 0, delivery_type TEXT,
        content TEXT, category TEXT, image_id TEXT, is_active INTEGER DEFAULT 1,
        added_at INTEGER, discount_percent INTEGER DEFAULT 0)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS links (
        code TEXT PRIMARY KEY, points INTEGER, max_uses INTEGER, used_count INTEGER DEFAULT 0,
        expire_at INTEGER, created_by INTEGER, created_at INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, product_id INTEGER,
        product_name TEXT, price INTEGER, delivery_type TEXT, content TEXT,
        status TEXT DEFAULT 'completed', purchased_at INTEGER, admin_note TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, message TEXT,
        is_read INTEGER DEFAULT 0, created_at INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS coupons (
        code TEXT PRIMARY KEY, discount_percent INTEGER, max_uses INTEGER,
        used_count INTEGER DEFAULT 0, expire_at INTEGER, min_purchase INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, subject TEXT,
        status TEXT DEFAULT 'open', created_at INTEGER, closed_at INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, product_id INTEGER,
        rating INTEGER, comment TEXT, created_at INTEGER)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS withdrawals (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER,
        method TEXT, details TEXT, status TEXT DEFAULT 'pending',
        created_at INTEGER, processed_at INTEGER)""")
    defaults = [("daily_status","on"),("daily_points","25"),("ref_points","10"),("min_withdraw","200"),
                ("withdraw_status","on"),("maintenance_mode","off"),("bot_name","Cyber Idleb"),
                ("support_username","IDLEBX"),("channel_username","cyber_idleb"),("force_join","off"),
                ("payment_methods","shamcach"),("welcome_bonus","50"),("max_warnings","3"),
                ("currency","💎"),("transfer_fee","0")]
    cur.executemany("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", defaults)
    conn.commit()
    conn.close()

def cfg(key):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    r = cur.fetchone()
    conn.close()
    return r[0] if r else None

def set_cfg(key, value):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

# ==================== دوال API ====================
def send_message(chat_id, text, reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": parse_mode}
    if reply_markup: payload["reply_markup"] = reply_markup
    return requests.post(f"{URL}/sendMessage", json=payload).json()

def edit_message_text(text, chat_id, message_id, reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": parse_mode}
    if reply_markup: payload["reply_markup"] = reply_markup
    return requests.post(f"{URL}/editMessageText", json=payload).json()

def answer_callback(cq_id, text, show_alert=False):
    payload = {"callback_query_id": cq_id, "text": text}
    if show_alert: payload["show_alert"] = True
    return requests.post(f"{URL}/answerCallbackQuery", json=payload).json()

def send_photo(chat_id, photo, caption="", reply_markup=None, parse_mode="HTML"):
    payload = {"chat_id": chat_id, "photo": photo, "caption": caption, "parse_mode": parse_mode}
    if reply_markup: payload["reply_markup"] = reply_markup
    return requests.post(f"{URL}/sendPhoto", json=payload).json()

def get_chat_member(chat_id, user_id):
    return requests.get(f"{URL}/getChatMember", params={"chat_id": chat_id, "user_id": user_id}).json()

def download_file(file_id):
    r = requests.get(f"{URL}/getFile", params={"file_id": file_id}).json()
    if r.get('ok'):
        fp = r['result']['file_path']
        return requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{fp}").content
    return None

# ==================== دوال مساعدة ====================
def is_admin(uid):
    return uid == ADMIN_ID

def is_banned(uid):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT is_banned FROM users WHERE user_id = ?", (uid,))
    r = cur.fetchone()
    conn.close()
    return r and r[0] == 1

def is_premium(uid):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT is_premium, premium_until FROM users WHERE user_id = ?", (uid,))
    r = cur.fetchone()
    if r and r[0] == 1:
        if r[1] > int(time.time()):
            conn.close()
            return True
        else:
            cur.execute("UPDATE users SET is_premium = 0 WHERE user_id = ?", (uid,))
            conn.commit()
    conn.close()
    return False

def get_user_rank(uid):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT total_spent FROM users WHERE user_id = ?", (uid,))
    r = cur.fetchone()
    conn.close()
    if not r: return "🆕 جديد"
    spent = r[0]
    if spent >= 5000: return "👑 الأسطوري"
    elif spent >= 3000: return "💎 الماسي"
    elif spent >= 1500: return "🥇 الذهبي"
    elif spent >= 500: return "🥈 الفضي"
    elif spent >= 100: return "🥉 البرونزي"
    return "🆕 جديد"

def get_user_stats(uid):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT balance, total_earned, total_spent, ref_count FROM users WHERE user_id = ?", (uid,))
    r = cur.fetchone()
    conn.close()
    if r: return {"balance": r[0], "total_earned": r[1], "total_spent": r[2], "ref_count": r[3]}
    return {"balance": 0, "total_earned": 0, "total_spent": 0, "ref_count": 0}

def add_notification(uid, message):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO notifications (user_id, message, created_at) VALUES (?, ?, ?)", (uid, message, int(time.time())))
    conn.commit()
    conn.close()

def format_time(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")

def check_force_join(uid):
    if cfg("force_join") != "on": return True
    channel = cfg("channel_username")
    if not channel: return True
    try:
        r = get_chat_member(f"@{channel}", uid)
        return r.get('ok') and r['result']['status'] not in ['left', 'kicked']
    except:
        return True

def get_force_join_kb():
    channel = cfg("channel_username")
    rows = []
    if channel:
        rows.append([btn("📢 القناة الرسمية", url=f"https://t.me/{channel}", style="primary")])
    rows.append([btn("🔄 تحقق من الانضمام", callback_data="check_join", style="success")])
    return build_kb(rows)

def ensure_user(uid, uname=None, ref=None):
    now = int(time.time())
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE user_id = ?", (uid,))
    if not cur.fetchone():
        welcome_bonus = int(cfg("welcome_bonus"))
        cur.execute("""INSERT INTO users (user_id, balance, total_earned, referred_by, joined_at, username)
                     VALUES (?, ?, ?, ?, ?, ?)""", (uid, welcome_bonus, welcome_bonus, ref, now, uname))
        conn.commit()
        if ref and ref != uid and not is_banned(ref):
            rp = int(cfg("ref_points"))
            cur.execute("UPDATE users SET balance = balance + ?, total_earned = total_earned + ?, ref_count = ref_count + 1 WHERE user_id = ?", (rp, rp, ref))
            conn.commit()
            try:
                send_message(ref, f"🎉 مبروك! شخص جديد دخل من رابطك!\n💰 حصلت على {rp} {cfg('currency')}\n👤 العضو: [{uname or 'بدون اسم'}](tg://user?id={uid})", parse_mode="Markdown")
                add_notification(ref, f"🎉 عضو جديد انضم عبر رابطك! +{rp} {cfg('currency')}")
            except: pass
        try:
            send_message(ADMIN_ID, f"👤 عضو جديد: [{uname or 'بدون اسم'}](tg://user?id={uid})\n🆔: `{uid}`\n🎁 المكافأة: {welcome_bonus} {cfg('currency')}", parse_mode="Markdown")
        except: pass
    else:
        cur.execute("UPDATE users SET username = ? WHERE user_id = ?", (uname, uid))
        conn.commit()
    conn.close()

# ==================== القوائم ====================
def main_menu():
    channel = cfg("channel_username")
    ch_url = f"https://t.me/{channel}" if channel else "https://t.me/cyber_idleb"
    return build_kb([
        [btn("🛒 المتجر", callback_data="shop", style="success", emoji_id="5260336014106336896"),
         btn("💰 رصيدي", callback_data="balance", style="primary", emoji_id="5260570059759196857")],
        [btn("🎁 المكافآت", callback_data="rewards_menu", style="danger", emoji_id="5262745061262661197"),
         btn("👥 الإحالات", callback_data="refs", style="success", emoji_id="5800811894021295680")],
        [btn("⭐ المميزات", callback_data="premium_info", style="primary", emoji_id="5845875751747850737"),
         btn("🎫 كوبون خصم", callback_data="coupon_menu", style="success", emoji_id="5418010521309815154")],
        [btn("📊 الإحصائيات", callback_data="my_stats", style="primary", emoji_id="6001546944470587024"),
         btn("📢 قناتنا", url=ch_url, style="success", emoji_id="5868274397038516753")],
        [btn("💬 الدعم الفني", callback_data="support", style="primary", emoji_id="5809881314467256829")]
    ])

def admin_panel():
    return build_kb([
        [btn("➕ إضافة سلعة", callback_data="add_product", style="primary"),
         btn("📦 إدارة السلع", callback_data="manage_products", style="primary")],
        [btn("🎁 إدارة الجوائز", callback_data="rewards_admin", style="primary"),
         btn("👥 إدارة المستخدمين", callback_data="users_admin", style="primary")],
        [btn("🔗 إدارة الروابط", callback_data="links_admin", style="primary"),
         btn("🎫 إدارة الكوبونات", callback_data="coupons_admin", style="primary")],
        [btn("💰 طلبات السحب", callback_data="withdrawals_admin", style="primary"),
         btn("💬 التذاكر", callback_data="tickets_admin", style="primary")],
        [btn("📢 بث شامل", callback_data="broadcast", style="primary"),
         btn("📊 الإحصائيات", callback_data="stats", style="primary")],
        [btn("⚙️ الإعدادات المتقدمة", callback_data="advanced_settings", style="primary"),
         btn("🔍 بحث عن مستخدم", callback_data="search_user", style="primary")],
        [btn("🔄 إعادة تشغيل", callback_data="restart_bot", style="primary")]
    ])

def back_btn(data="back_main"):
    return build_kb([[btn("🔙 رجوع", callback_data=data, style="danger", emoji_id="5416117059207572332")]])

def rewards_menu_kb():
    return build_kb([
        [btn("🎁 الجائزة اليومية", callback_data="daily", style="primary", emoji_id="6323286853034186719")],
        [btn("🎫 تفعيل كوبون", callback_data="activate_coupon", style="success", emoji_id="5280573371724088751")],
        [btn("🔗 روابط النقاط", callback_data="points_links", style="primary", emoji_id="5857125052780125352")],
        [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
    ])

def balance_kb():
    return build_kb([
        [btn("💸 سحب", callback_data="withdraw", style="success", emoji_id="5262461193989168193"),
         btn("📊 تفاصيل", callback_data="my_stats", style="success", emoji_id="5262985652445678836")],
        [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
    ])

def refs_kb(uid):
    link = f"https://t.me/{BOT_USERNAME}?start={uid}"
    return build_kb([
        [btn("📤 مشاركة", url=f"https://t.me/share/url?url={link}&text=انضم%20لأفضل%20متجر", style="danger", emoji_id="5433614747381538714"),
         btn("📋 نسخ", callback_data=f"copy_ref_{uid}", style="primary", emoji_id="5197269100878907942")],
        [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
    ])

def premium_info_kb(is_prem):
    if is_prem:
        return build_kb([
            [btn("💎 تجديد", callback_data="buy_premium", style="success", emoji_id="5397916757333654639")],
            [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
        ])
    else:
        return build_kb([
            [btn("🛒 شراء العضوية", callback_data="buy_premium", style="success", emoji_id="5373261557700509032")],
            [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
        ])

def coupon_menu_kb():
    return build_kb([
        [btn("🎫 تفعيل كوبون", callback_data="activate_coupon", style="success", emoji_id="6321044343234763453")],
        [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
    ])

def support_kb():
    support_user = cfg("support_username")
    return build_kb([
        [btn("📩 فتح تذكرة", callback_data="open_ticket", style="primary", emoji_id="5938311423712039050")],
        [btn("👨‍💻 المطور", url=f"https://t.me/{support_user}", style="danger", emoji_id="6100453551601881338")],
        [btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")]
    ])

def shop_categories_kb():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT category FROM products WHERE is_active = 1 AND stock > 0")
    cats = cur.fetchall()
    conn.close()
    rows = []
    for cat in cats:
        if cat[0]:
            rows.append([btn(f"📂 {cat[0]}", callback_data=f"cat_{cat[0]}", style="primary")])
    rows.append([btn("📋 كل المنتجات", callback_data="all_products", style="primary")])
    rows.append([btn("🔍 بحث", callback_data="search_product", style="primary")])
    rows.append([btn("🔙 رجوع", callback_data="back_main", style="danger", emoji_id="5416117059207572332")])
    return build_kb(rows)

def product_view_kb(pid):
    return build_kb([
        [btn("🛒 شراء", callback_data=f"buy_{pid}", style="primary", emoji_id="5397916757333654639"),
         btn("⭐ تقييم", callback_data=f"review_{pid}", style="success", emoji_id="5262769134554352331")],
        [btn("🖼 عرض الصورة", callback_data=f"img_{pid}", style="primary", emoji_id="5262768022157824537")],
        [btn("🔙 رجوع", callback_data="shop", style="danger", emoji_id="5416117059207572332")]
    ])

def buy_confirm_kb(pid):
    return build_kb([
        [btn("✅ تأكيد الشراء", callback_data=f"confirm_buy_{pid}", style="success", emoji_id="5796205953913196373")],
        [btn("🎫 استخدام كوبون", callback_data=f"use_coupon_{pid}", style="success", emoji_id="6323286853034186719")],
        [btn("🔙 رجوع", callback_data=f"view_{pid}", style="danger", emoji_id="5416117059207572332")]
    ])

def confirm_cancel_kb(confirm_data, cancel_data):
    return build_kb([
        [btn("✅ تأكيد", callback_data=confirm_data, style="success", emoji_id="5796205953913196373"),
         btn("❌ إلغاء", callback_data=cancel_data, style="danger", emoji_id="5017122105011995219")]
    ])

print("🟢 البوت يعمل...")
init_db()
# ==================== الحلقة الرئيسية ====================
while True:
    try:
        updates = requests.get(f"{URL}/getUpdates", params={"timeout": 100, "offset": offset}).json().get("result", [])
        for u in updates:
            offset = u["update_id"] + 1

            if "message" in u:
                msg = u["message"]
                chat_id = msg["chat"]["id"]
                user_id = msg["from"]["id"]
                uname = msg["from"].get("username", "")
                text = msg.get("text", "")

                if is_banned(user_id):
                    send_message(chat_id, "🚫 لقد تم حظرك من استخدام البوت. للتواصل مع الدعم: @Naruto_Alyutuber")
                    continue

                # ==================== معالج الحالات (Steps) ====================
                if user_id in user_states:
                    state = user_states[user_id]

                    if state.get("action") == "activate_coupon":
                        code = text.strip()
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT * FROM coupons WHERE code = ?", (code,))
                        coupon = cur.fetchone()
                        if coupon:
                            disc, mx, used, exp, min_p, active = coupon[1], coupon[3], coupon[4], coupon[5], coupon[6], coupon[7]
                            if active and used < mx and int(time.time()) < exp:
                                send_message(chat_id, f"✅ كوبون صالح!\n🎫 الخصم: {disc}%\n⏰ صالح حتى: {format_time(exp)}\n💎 الحد الأدنى: {min_p} {cfg('currency')}\n📊 المتبقي: {mx - used}")
                            else:
                                send_message(chat_id, "❌ الكوبون منتهي.")
                        else:
                            send_message(chat_id, "❌ كوبون غير صالح.")
                        conn.close()
                        del user_states[user_id]
                        continue

                    elif state.get("action") == "open_ticket":
                        subject = text.strip()
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("INSERT INTO support_tickets (user_id, subject, created_at) VALUES (?, ?, ?)", (user_id, subject, int(time.time())))
                        conn.commit()
                        conn.close()
                        send_message(chat_id, "✅ تم فتح تذكرة الدعم. سنتواصل معك قريباً.")
                        try:
                            send_message(ADMIN_ID, f"💬 تذكرة جديدة:\n👤 {user_id}\n📝 {subject}")
                        except: pass
                        del user_states[user_id]
                        continue

                    elif state.get("action") == "withdraw":
                        details = text.strip()
                        method = state.get("method", "")
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
                        bal = cur.fetchone()[0]
                        min_w = int(cfg("min_withdraw"))
                        fee = int(cfg("transfer_fee"))
                        amount = bal - fee
                        if amount < min_w:
                            send_message(chat_id, "❌ المبلغ بعد الرسوم أقل من الحد الأدنى.")
                        else:
                            cur.execute("INSERT INTO withdrawals (user_id, amount, method, details, created_at) VALUES (?, ?, ?, ?, ?)",
                                        (user_id, amount, method, details, int(time.time())))
                            cur.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
                            conn.commit()
                            add_notification(user_id, f"💸 تم تقديم طلب سحب بقيمة {amount} {cfg('currency')}")
                            send_message(chat_id, f"✅ تم تقديم طلب السحب!\n💰 المبلغ: {amount} {cfg('currency')}\n💳 الطريقة: {method}")
                            try:
                                send_message(ADMIN_ID, f"💰 طلب سحب جديد:\n👤 {user_id}\n💰 {amount} {cfg('currency')}\n💳 {method}\n📝 {details}")
                            except: pass
                        conn.close()
                        del user_states[user_id]
                        continue

                    elif state.get("action") == "search_product":
                        query = text.strip()
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT id, name, price, stock FROM products WHERE is_active = 1 AND stock > 0 AND name LIKE ?", (f"%{query}%",))
                        prods = cur.fetchall()
                        conn.close()
                        if prods:
                            rows = []
                            for pid, name, price, stock in prods:
                                rows.append([btn(f"{name} | {price}💎 | {stock}قطعة", callback_data=f"view_{pid}", style="primary")])
                            rows.append([btn("🔙 رجوع", callback_data="shop", style="danger", emoji_id="5416117059207572332")])
                            send_message(chat_id, f"🔍 نتائج البحث عن '{query}':", reply_markup=build_kb(rows))
                        else:
                            send_message(chat_id, "❌ لا توجد نتائج.", reply_markup=back_btn("shop"))
                        del user_states[user_id]
                        continue

                    # حالات الأدمن
                    if user_id == ADMIN_ID:
                        if state.get("action") == "add_product":
                            if "name" not in state:
                                state["name"] = text.strip()
                                user_states[user_id] = state
                                send_message(chat_id, "📝 أرسل وصف المنتج:")
                                continue
                            elif "desc" not in state:
                                state["desc"] = text.strip()
                                user_states[user_id] = state
                                send_message(chat_id, "💰 أرسل سعر المنتج:")
                                continue
                            elif "price" not in state:
                                try:
                                    state["price"] = int(text)
                                    user_states[user_id] = state
                                    send_message(chat_id, "💰 أرسل السعر الأصلي (أو 0):")
                                except:
                                    send_message(chat_id, "❌ رقم غير صالح.")
                                continue
                            elif "oprice" not in state:
                                try:
                                    state["oprice"] = int(text)
                                    user_states[user_id] = state
                                    send_message(chat_id, "📦 أرسل الكمية:")
                                except:
                                    send_message(chat_id, "❌ رقم غير صالح.")
                                continue
                            elif "stock" not in state:
                                try:
                                    state["stock"] = int(text)
                                    user_states[user_id] = state
                                    send_message(chat_id, "📂 أرسل التصنيف:")
                                except:
                                    send_message(chat_id, "❌ رقم غير صالح.")
                                continue
                            elif "category" not in state:
                                state["category"] = text.strip()
                                user_states[user_id] = state
                                kb = build_kb([
                                    [btn("🚚 تلقائي", callback_data="delivery_auto", style="primary")],
                                    [btn("🛎 يدوي", callback_data="delivery_manual", style="primary")]
                                ])
                                send_message(chat_id, "🚚 اختر نوع التوصيل:", reply_markup=kb)
                                continue
                            elif "delivery" not in state:
                                send_message(chat_id, "⏳ انتظر، اختر نوع التوصيل من الأزرار أعلاه.")
                                continue
                            elif state["delivery"] == "auto" and "content" not in state:
                                state["content"] = text.strip()
                                user_states[user_id] = state
                                send_message(chat_id, "🖼 أرسل صورة المنتج (أو أرسل 'تخطي'):")
                                continue
                            elif "image_done" not in state:
                                image_id = None
                                if msg.get("photo"):
                                    image_id = msg["photo"][-1]["file_id"]
                                    state["image_id"] = image_id
                                state["image_done"] = True
                                user_states[user_id] = state
                                # حفظ المنتج
                                data = state
                                disc = 0
                                if data["oprice"] > data["price"]:
                                    disc = int((1 - data["price"] / data["oprice"]) * 100)
                                conn = get_conn()
                                cur = conn.cursor()
                                cur.execute("""INSERT INTO products (name, description, price, original_price, stock, delivery_type, content, category, image_id, added_at, discount_percent)
                                             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                            (data["name"], data.get("desc",""), data["price"], data["oprice"], data["stock"],
                                             data.get("delivery","manual"), data.get("content"), data.get("category",""),
                                             data.get("image_id"), int(time.time()), disc))
                                conn.commit()
                                conn.close()
                                send_message(chat_id, "✅ تم إضافة المنتج بنجاح!", reply_markup=admin_panel())
                                del user_states[user_id]
                                continue

                        elif state.get("action") == "set_daily_points":
                            try:
                                v = int(text)
                                set_cfg("daily_points", v)
                                send_message(chat_id, "✅ تم التحديث.", reply_markup=admin_panel())
                            except:
                                send_message(chat_id, "❌ رقم غير صالح.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "set_ref_points":
                            try:
                                v = int(text)
                                set_cfg("ref_points", v)
                                send_message(chat_id, "✅ تم التحديث.", reply_markup=admin_panel())
                            except:
                                send_message(chat_id, "❌ رقم غير صالح.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "set_welcome_bonus":
                            try:
                                v = int(text)
                                set_cfg("welcome_bonus", v)
                                send_message(chat_id, "✅ تم التحديث.", reply_markup=admin_panel())
                            except:
                                send_message(chat_id, "❌ رقم غير صالح.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "make_link":
                            try:
                                pts, uses, hours = map(int, text.split())
                                expire = int(time.time()) + hours * 3600
                                code = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
                                conn = get_conn()
                                cur = conn.cursor()
                                cur.execute("INSERT INTO links (code, points, max_uses, expire_at, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                                            (code, pts, uses, expire, ADMIN_ID, int(time.time())))
                                conn.commit()
                                conn.close()
                                link = f"https://t.me/{BOT_USERNAME}?start={code}"
                                send_message(chat_id, f"✅ تم إنشاء الرابط:\n{link}")
                            except:
                                send_message(chat_id, "❌ صيغة خاطئة.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "add_coupon":
                            try:
                                disc, uses, hours, min_p = map(int, text.split())
                                expire = int(time.time()) + hours * 3600
                                code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
                                conn = get_conn()
                                cur = conn.cursor()
                                cur.execute("INSERT INTO coupons (code, discount_percent, max_uses, expire_at, min_purchase) VALUES (?, ?, ?, ?, ?)",
                                            (code, disc, uses, expire, min_p))
                                conn.commit()
                                conn.close()
                                send_message(chat_id, f"✅ كوبون جديد:\n🎫 الكود: `{code}`\n💰 الخصم: {disc}%\n⏰ صالح: {hours} ساعة\n💎 حد أدنى: {min_p}")
                            except:
                                send_message(chat_id, "❌ صيغة خاطئة.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "broadcast":
                            target = state.get("target", "all")
                            sent, fail = 0, 0
                            conn = get_conn()
                            cur = conn.cursor()
                            if target == "all":
                                cur.execute("SELECT user_id FROM users")
                            elif target == "premium":
                                cur.execute("SELECT user_id FROM users WHERE is_premium = 1")
                            else:
                                cur.execute("SELECT user_id FROM users WHERE is_banned = 0")
                            users = cur.fetchall()
                            conn.close()
                            for u_row in users:
                                try:
                                    if msg.get("photo"):
                                        send_photo(u_row[0], msg["photo"][-1]["file_id"], caption=msg.get("caption", ""))
                                    elif msg.get("text"):
                                        send_message(u_row[0], msg["text"])
                                    sent += 1
                                except:
                                    fail += 1
                                time.sleep(0.05)
                            send_message(chat_id, f"✅ تم البث:\n👥 نجح: {sent}\n❌ فشل: {fail}", reply_markup=admin_panel())
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "set_channel":
                            channel = text.strip().replace("@", "")
                            set_cfg("channel_username", channel)
                            set_cfg("force_join", "on")
                            send_message(chat_id, f"✅ تم تعيين القناة @{channel} وتفعيل الاشتراك الإجباري.")
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "set_payment_methods":
                            set_cfg("payment_methods", text.strip())
                            send_message(chat_id, "✅ تم تحديث طرق الدفع.", reply_markup=admin_panel())
                            del user_states[user_id]
                            continue

                        elif state.get("action") == "search_user":
                            try:
                                target_id = int(text.strip())
                                conn = get_conn()
                                cur = conn.cursor()
                                cur.execute("SELECT * FROM users WHERE user_id = ?", (target_id,))
                                user = cur.fetchone()
                                if user:
                                    bal = user[1]; earned = user[2]; spent = user[3]
                                    ref_count = user[6]; banned = user[8]; premium = user[9]
                                    uname_u = user[12]
                                    cur.execute("SELECT COUNT(*) FROM purchases WHERE user_id = ?", (target_id,))
                                    purchases = cur.fetchone()[0]
                                    conn.close()
                                    txt = f"""
👤 *معلومات المستخدم*
🆔: `{target_id}`
👤: @{uname_u or 'بدون'}
💰 الرصيد: {bal}
📥 الإيرادات: {earned}
📤 المشتريات: {spent}
👥 الإحالات: {ref_count}
🛒 المشتريات: {purchases}
⭐ مميز: {'✅' if premium else '❌'}
🚫 محظور: {'✅' if banned else '❌'}
"""
                                    kb_rows = []
                                    if not banned:
                                        kb_rows.append([btn("🚫 حظر", callback_data=f"ban_user_{target_id}", style="danger")])
                                    else:
                                        kb_rows.append([btn("✅ فك حظر", callback_data=f"unban_user_{target_id}", style="success")])
                                    kb_rows.append([btn("💰 تعديل رصيد", callback_data=f"edit_balance_{target_id}", style="primary")])
                                    kb_rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                                    send_message(chat_id, txt, parse_mode="Markdown", reply_markup=build_kb(kb_rows))
                                else:
                                    send_message(chat_id, "❌ المستخدم غير موجود.")
                            except:
                                send_message(chat_id, "❌ ID غير صالح.")
                            del user_states[user_id]
                            continue

                # ==================== أوامر عادية ====================
                if text == "/start":
                    if not check_force_join(user_id):
                        send_message(chat_id, "⚠️ يجب عليك الانضمام إلى قناتنا الرسمية أولاً لاستخدام البوت:", reply_markup=get_force_join_kb())
                        continue

                    parts = text.split()
                    ref = None
                    if len(parts) > 1:
                        param = parts[1]
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT points, max_uses, used_count, expire_at FROM links WHERE code = ?", (param,))
                        link = cur.fetchone()
                        if link:
                            pts, mx, used, exp = link
                            now = int(time.time())
                            if used >= mx or now > exp:
                                send_message(chat_id, "❌ عذراً، هذا الرابط منتهي الصلاحية.")
                            else:
                                cur.execute("UPDATE users SET balance = balance + ?, total_earned = total_earned + ? WHERE user_id = ?", (pts, pts, user_id))
                                cur.execute("UPDATE links SET used_count = used_count + 1 WHERE code = ?", (param,))
                                conn.commit()
                                send_message(chat_id, f"🎁 تمت إضافة {pts} {cfg('currency')} إلى رصيدك!")
                            conn.close()
                            ensure_user(user_id, uname)
                            stats = get_user_stats(user_id)
                            send_message(chat_id, f"👋 أهلاً بك في {cfg('bot_name')}!\n\n💎 رصيدك: {stats['balance']} {cfg('currency')}\n🏅 رتبتك: {get_user_rank(user_id)}\n\nاستخدم الأزرار للتنقل:", reply_markup=main_menu())
                            continue
                        else:
                            ref = int(param) if param.isdigit() else None
                        conn.close()

                    ensure_user(user_id, uname, ref)
                    welcome_text = f"""
🌟 *أهلاً بك في {cfg('bot_name')}* 🌟

💎 *نظام متكامل لإدارة متجرك*
━━━━━━━━━━━━━━━━━━
🛒 تصفح المنتجات واشتري بسهولة
🎁 احصل على جوائز يومية ومكافآت
👥 اربح من نظام الإحالات
━━━━━━━━━━━━━━━━━━

👨‍💻 *المطور:* MOOHAMED || IDLEB X
📱 *المعرف:* @IDLEBX
"""
                    send_message(chat_id, welcome_text, parse_mode="Markdown", reply_markup=main_menu())
                    continue

                elif text == "/admin":
                    if is_admin(user_id):
                        send_message(chat_id, "⚙️ *لوحة التحكم:*", parse_mode="Markdown", reply_markup=admin_panel())
                    else:
                        send_message(chat_id, "❌ غير مصرح لك.")
                    continue

                elif text == "/id":
                    send_message(chat_id, f"🆔 معرفك: <code>{user_id}</code>")
                    continue

            # ==================== معالج الكولباكس ====================
            if "callback_query" in u:
                cq = u["callback_query"]
                cq_id = cq["id"]
                chat_id = cq["message"]["chat"]["id"]
                msg_id = cq["message"]["message_id"]
                user_id = cq["from"]["id"]
                data = cq["data"]
                uname = cq["from"].get("username", "")

                if is_banned(user_id):
                    answer_callback(cq_id, "🚫 محظور")
                    continue

                if not check_force_join(user_id) and data != "check_join":
                    answer_callback(cq_id, "⚠️ انضم للقناة أولاً", show_alert=True)
                    edit_message_text("⚠️ يجب عليك الانضمام إلى قناتنا الرسمية أولاً:", chat_id, msg_id, reply_markup=get_force_join_kb())
                    continue

                if data == "check_join":
                    if check_force_join(user_id):
                        answer_callback(cq_id, "✅ تم التحقق بنجاح!")
                        edit_message_text("✅ تم التحقق! أهلاً بك:", chat_id, msg_id, reply_markup=main_menu())
                    else:
                        answer_callback(cq_id, "❌ لم تنضم بعد!", show_alert=True)
                    continue

                # ==================== القائمة الرئيسية ====================
                if data == "back_main":
                    edit_message_text("🏠 *القائمة الرئيسية:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=main_menu())

                elif data == "shop":
                    edit_message_text("🛒 *المتجر*\n\nاختر التصنيف أو تصفح كل المنتجات:", chat_id, msg_id, parse_mode="Markdown", reply_markup=shop_categories_kb())

                elif data.startswith("cat_"):
                    cat = data[4:]
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT id, name, price, original_price, stock, discount_percent FROM products WHERE is_active = 1 AND stock > 0 AND category = ?", (cat,))
                    prods = cur.fetchall()
                    conn.close()
                    if prods:
                        rows = []
                        for pid, name, price, oprice, stock, disc in prods:
                            price_text = f"{price} {cfg('currency')}"
                            if disc > 0:
                                price_text = f"<s>{oprice}</s> {price} {cfg('currency')} (-{disc}%)"
                            rows.append([btn(f"{name} | {price_text} | 🟢 {stock}", callback_data=f"view_{pid}", style="primary")])
                        rows.append([btn("🔙 تصنيفات", callback_data="shop", style="danger", emoji_id="5416117059207572332")])
                        edit_message_text(f"📂 *{cat}*\n\nاختر منتجاً:", chat_id, msg_id, parse_mode="HTML", reply_markup=build_kb(rows))
                    else:
                        edit_message_text("❌ لا توجد منتجات في هذا التصنيف.", chat_id, msg_id, reply_markup=back_btn("shop"))

                elif data == "all_products":
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT id, name, price, original_price, stock, discount_percent, category FROM products WHERE is_active = 1 AND stock > 0 ORDER BY id DESC LIMIT 20")
                    prods = cur.fetchall()
                    conn.close()
                    if prods:
                        for pid, name, price, oprice, stock, disc, cat in prods:
                            price_text = f"{price}"
                            if disc > 0:
                                price_text = f"<s>{oprice}</s> {price} (-{disc}%)"
                            kb = build_kb([
                                [btn("🛒 شراء", callback_data=f"buy_{pid}", style="primary", emoji_id="5397916757333654639"),
                                 btn("👁 عرض", callback_data=f"view_{pid}", style="primary", emoji_id="5262785021638383835")]
                            ])
                            product_text = f"📦 *{name}*\n💰 {price_text} {cfg('currency')}\n📦 المخزون: {stock}\n📂 {cat or 'بدون تصنيف'}"
                            send_message(chat_id, product_text, parse_mode="HTML", reply_markup=kb)
                        send_message(chat_id, "••••••••••••••••••", reply_markup=back_btn("shop"))
                    else:
                        edit_message_text("❌ لا توجد منتجات متاحة.", chat_id, msg_id, reply_markup=back_btn("shop"))

                elif data.startswith("view_"):
                    pid = int(data[5:])
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT * FROM products WHERE id = ?", (pid,))
                    p = cur.fetchone()
                    conn.close()
                    if p:
                        name, desc, price, oprice, stock, sold, delivery, content, cat, img, active, added, disc = p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], p[12], p[13]
                        price_text = f"{price} {cfg('currency')}"
                        if disc > 0:
                            price_text = f"<s>{oprice}</s> <b>{price}</b> {cfg('currency')} 🔥 خصم {disc}%"
                        text = f"""
📦 *{name}*
━━━━━━━━━━━━━━━━━━
📝 *الوصف:* {desc or 'لا يوجد'}
💰 *السعر:* {price_text}
📦 *المخزون:* {stock}
📊 *تم البيع:* {sold}
📂 *التصنيف:* {cat or 'عام'}
🚚 *التوصيل:* {'تلقائي' if delivery == 'auto' else 'يدوي'}
🏷 *الحالة:* {'متاح' if active else 'غير متاح'}
━━━━━━━━━━━━━━━━━━
"""
                        kb = product_view_kb(pid)
                        if img:
                            try:
                                send_photo(chat_id, img, caption=text, reply_markup=kb)
                            except:
                                edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
                        else:
                            edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)

                elif data.startswith("img_"):
                    pid = int(data[4:])
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT image_id, name FROM products WHERE id = ?", (pid,))
                    r = cur.fetchone()
                    conn.close()
                    if r and r[0]:
                        try:
                            send_photo(chat_id, r[0], caption=f"📷 صورة المنتج: {r[1]}")
                            answer_callback(cq_id, "✅")
                        except:
                            answer_callback(cq_id, "❌ الصورة غير متاحة")
                    else:
                        answer_callback(cq_id, "❌ لا توجد صورة")

                elif data.startswith("buy_"):
                    pid = int(data.split("_")[1])
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT * FROM products WHERE id = ? AND is_active = 1 AND stock > 0", (pid,))
                    p = cur.fetchone()
                    conn.close()
                    if not p:
                        answer_callback(cq_id, "❌ المنتج غير متاح", show_alert=True)
                        continue
                    name, price = p[1], p[3]
                    final_price = price
                    if is_premium(user_id):
                        final_price = int(price * 0.9)
                    text = f"""
🛒 *تأكيد الشراء*
━━━━━━━━━━━━━━━━━━
📦 *المنتج:* {name}
💰 *السعر:* {final_price} {cfg('currency')}
{"🔥 *خصم العضوية المميزة 10%*" if is_premium(user_id) else ""}
━━━━━━━━━━━━━━━━━━
هل تريد تأكيد الشراء؟
"""
                    edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=buy_confirm_kb(pid))

                elif data.startswith("confirm_buy_"):
                    pid = int(data.split("_")[2])
                    coupon_code = user_states.get(user_id, {}).get("coupon")
                    process_purchase(user_id, pid, chat_id, msg_id, coupon_code)
                    if user_id in user_states and "coupon" in user_states.get(user_id, {}):
                        del user_states[user_id]

                elif data.startswith("use_coupon_"):
                    pid = int(data.split("_")[2])
                    user_states[user_id] = {"action": "buy_with_coupon", "product_id": pid}
                    edit_message_text("🎫 أرسل كود الكوبون:", chat_id, msg_id)

                elif data == "balance":
                    stats = get_user_stats(user_id)
                    rank = get_user_rank(user_id)
                    premium = is_premium(user_id)
                    text = f"""
💰 *رصيدي*
━━━━━━━━━━━━━━━━━━
💎 *الرصيد:* {stats['balance']} {cfg('currency')}
📥 *الإيرادات:* {stats['total_earned']} {cfg('currency')}
📤 *المشتريات:* {stats['total_spent']} {cfg('currency')}
👥 *الإحالات:* {stats['ref_count']}
🏅 *الرتبة:* {rank}
⭐ *عضوية مميزة:* {'✅ مفعلة' if premium else '❌ غير مفعلة'}
━━━━━━━━━━━━━━━━━━
"""
                    edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=balance_kb())

                elif data == "rewards_menu":
                    edit_message_text("🎁 *المكافآت والجوائز*\n\nاختر نوع المكافأة:", chat_id, msg_id, parse_mode="Markdown", reply_markup=rewards_menu_kb())

                elif data == "daily":
                    st = cfg("daily_status")
                    if st == "off":
                        edit_message_text("🚫 الجائزة اليومية مغلقة حالياً.", chat_id, msg_id, reply_markup=back_btn("rewards_menu"))
                        continue
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT last_daily FROM users WHERE user_id = ?", (user_id,))
                    last = cur.fetchone()[0]
                    now = int(time.time())
                    if now - last < 86400:
                        remaining = 86400 - (now - last)
                        hours = remaining // 3600
                        minutes = (remaining % 3600) // 60
                        conn.close()
                        edit_message_text(f"⏰ استلمت جائزتك اليوم!\n⏳ عودة بعد: {hours}h {minutes}m", chat_id, msg_id, reply_markup=back_btn("rewards_menu"))
                    else:
                        pts = int(cfg("daily_points"))
                        if is_premium(user_id):
                            pts = int(pts * 1.5)
                        cur.execute("UPDATE users SET balance = balance + ?, total_earned = total_earned + ?, last_daily = ? WHERE user_id = ?", (pts, pts, now, user_id))
                        conn.commit()
                        conn.close()
                        add_notification(user_id, f"🎁 حصلت على الجائزة اليومية: {pts} {cfg('currency')}")
                        edit_message_text(f"🎉 مبروك! حصلت على {pts} {cfg('currency')}\n{'🌟 +50% مكافأة العضوية المميزة' if is_premium(user_id) else ''}", chat_id, msg_id, reply_markup=back_btn("rewards_menu"))

                elif data == "activate_coupon":
                    user_states[user_id] = {"action": "activate_coupon"}
                    edit_message_text("🎫 أرسل كود الكوبون:", chat_id, msg_id)

                elif data == "points_links":
                    user_states[user_id] = {"action": "use_points_link"}
                    edit_message_text("🔗 أرسل كود رابط النقاط للاستفادة منه:", chat_id, msg_id, reply_markup=back_btn("rewards_menu"))

                elif data == "refs":
                    link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
                    stats = get_user_stats(user_id)
                    text = f"""
👥 *نظام الإحالات*
━━━━━━━━━━━━━━━━━━
🔗 *رابطك:*
`{link}`

📊 *إحصائياتك:*
👥 عدد المدعوين: {stats['ref_count']}
💰 أرباح الإحالات: {stats['ref_count'] * int(cfg('ref_points'))} {cfg('currency')}

🎁 *المكافأة:* {cfg('ref_points')} {cfg('currency')} لكل دعوة
━━━━━━━━━━━━━━━━━━
"""
                    edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=refs_kb(user_id))

                elif data.startswith("copy_ref_"):
                    answer_callback(cq_id, "✅ تم نسخ الرابط في الرسالة أعلاه")

                elif data == "premium_info":
                    premium = is_premium(user_id)
                    if premium:
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT premium_until FROM users WHERE user_id = ?", (user_id,))
                        until = cur.fetchone()[0]
                        conn.close()
                        text = f"""
⭐ *العضوية المميزة*
━━━━━━━━━━━━━━━━━━
✅ *حالتك: مفعلة*
⏰ *تنتهي:* {format_time(until)}

🎁 *مزاياك:*
• خصم 10% على المشتريات
• زيادة 50% في الجائزة اليومية
• أولوية في الدعم الفني
• شارة مميزة في حسابك
━━━━━━━━━━━━━━━━━━
"""
                    else:
                        text = f"""
⭐ *العضوية المميزة*
━━━━━━━━━━━━━━━━━━
💰 *السعر:* {PREMIUM_PRICE} {cfg('currency')}
⏰ *المدة:* {PREMIUM_DURATION} يوم

🎁 *المزايا:*
• خصم 10% على جميع المشتريات
• زيادة 50% في الجائزة اليومية
• أولوية في الدعم الفني
• شارة مميزة ⭐
━━━━━━━━━━━━━━━━━━
"""
                    edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=premium_info_kb(premium))

                elif data == "buy_premium":
                    stats = get_user_stats(user_id)
                    if stats['balance'] < PREMIUM_PRICE:
                        edit_message_text(f"❌ رصيدك غير كافٍ. تحتاج {PREMIUM_PRICE} {cfg('currency')}", chat_id, msg_id, reply_markup=back_btn("premium_info"))
                        continue
                    edit_message_text(f"🛒 تأكيد شراء العضوية المميزة بـ {PREMIUM_PRICE} {cfg('currency')}؟", chat_id, msg_id, reply_markup=confirm_cancel_kb("confirm_premium", "premium_info"))

                elif data == "confirm_premium":
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
                    bal = cur.fetchone()[0]
                    if bal < PREMIUM_PRICE:
                        conn.close()
                        edit_message_text("❌ رصيد غير كافٍ", chat_id, msg_id, reply_markup=back_btn("premium_info"))
                        continue
                    cur.execute("UPDATE users SET balance = balance - ?, total_spent = total_spent + ?, is_premium = 1, premium_until = ? WHERE user_id = ?", (PREMIUM_PRICE, PREMIUM_PRICE, int(time.time()) + PREMIUM_DURATION * 86400, user_id))
                    conn.commit()
                    conn.close()
                    add_notification(user_id, "⭐ تم تفعيل العضوية المميزة بنجاح!")
                    edit_message_text("🎉 مبروك! تم تفعيل العضوية المميزة بنجاح!\n⭐ استمتع بالمزايا الحصرية!", chat_id, msg_id, reply_markup=back_btn("back_main"))
                    try:
                        send_message(ADMIN_ID, f"💰 شراء عضوية مميزة:\n👤 {user_id}\n💰 {PREMIUM_PRICE} {cfg('currency')}")
                    except: pass

                elif data == "coupon_menu":
                    edit_message_text("🎫 *الكوبونات*\n\nيمكنك تفعيل كوبون الخصم للحصول على تخفيض:", chat_id, msg_id, parse_mode="Markdown", reply_markup=coupon_menu_kb())

                elif data == "my_stats":
                    stats = get_user_stats(user_id)
                    rank = get_user_rank(user_id)
                    premium = is_premium(user_id)
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT COUNT(*) FROM purchases WHERE user_id = ?", (user_id,))
                    purchases = cur.fetchone()[0]
                    cur.execute("SELECT COUNT(*) FROM reviews WHERE user_id = ?", (user_id,))
                    reviews = cur.fetchone()[0]
                    conn.close()
                    text = f"""
📊 *إحصائياتي*
━━━━━━━━━━━━━━━━━━
🆔: <code>{user_id}</code>
🏅 الرتبة: {rank}
⭐ مميز: {'✅' if premium else '❌'}
━━━━━━━━━━━━━━━━━━
💰 الرصيد: {stats['balance']} {cfg('currency')}
📥 الإيرادات: {stats['total_earned']} {cfg('currency')}
📤 المشتريات: {stats['total_spent']} {cfg('currency')}
━━━━━━━━━━━━━━━━━━
🛒 عدد المشتريات: {purchases}
⭐ التقييمات: {reviews}
👥 الإحالات: {stats['ref_count']}
━━━━━━━━━━━━━━━━━━
"""
                    edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=back_btn())

                elif data == "support":
                    edit_message_text("💬 *الدعم الفني*\n\nللدعم تواصل مع المطور أو افتح تذكرة:", chat_id, msg_id, parse_mode="Markdown", reply_markup=support_kb())

                elif data == "open_ticket":
                    user_states[user_id] = {"action": "open_ticket"}
                    edit_message_text("📩 أرسل موضوع التذكرة:", chat_id, msg_id)

                elif data == "withdraw":
                    if cfg("withdraw_status") == "off":
                        edit_message_text("🚫 السحب مغلق حالياً.", chat_id, msg_id, reply_markup=back_btn("balance"))
                        continue
                    min_withdraw = int(cfg("min_withdraw"))
                    stats = get_user_stats(user_id)
                    if stats['balance'] < min_withdraw:
                        edit_message_text(f"❌ الحد الأدنى للسحب: {min_withdraw} {cfg('currency')}", chat_id, msg_id, reply_markup=back_btn("balance"))
                        continue
                    payment_methods = cfg("payment_methods").split(",")
                    rows = []
                    for method in payment_methods:
                        rows.append([btn(f"💳 {method.strip()}", callback_data=f"withdraw_method_{method.strip()}", style="primary")])
                    rows.append([btn("🔙 رجوع", callback_data="balance", style="danger", emoji_id="5416117059207572332")])
                    edit_message_text(f"💸 *سحب الرصيد*\n\nرصيدك: {stats['balance']} {cfg('currency')}\nاختر طريقة الدفع:", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))

                elif data.startswith("withdraw_method_"):
                    method = data[16:]
                    user_states[user_id] = {"action": "withdraw", "method": method}
                    edit_message_text(f"💳 الطريقة: {method}\n📝 أرسل تفاصيل الحساب (رقم الهاتف مثلاً):", chat_id, msg_id)

                elif data.startswith("review_"):
                    pid = int(data[7:])
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("SELECT id FROM purchases WHERE user_id = ? AND product_id = ?", (user_id, pid))
                    if not cur.fetchone():
                        conn.close()
                        answer_callback(cq_id, "❌ يجب شراء المنتج أولاً", show_alert=True)
                        continue
                    conn.close()
                    user_states[user_id] = {"action": "review", "product_id": pid}
                    rows = []
                    row = []
                    for i in range(1, 6):
                        row.append(btn(str(i), callback_data=f"rate_{pid}_{i}", style="primary"))
                    rows.append(row)
                    edit_message_text("⭐ قيم المنتج من 1 إلى 5:", chat_id, msg_id, reply_markup=build_kb(rows))

                elif data.startswith("rate_"):
                    _, pid, rating = data.split("_")
                    pid, rating = int(pid), int(rating)
                    user_states[user_id] = {"action": "review_comment", "product_id": pid, "rating": rating}
                    edit_message_text(f"⭐ تقييم {rating}/5\n📝 أرسل تعليقك (أو أرسل 'تخطي'):", chat_id, msg_id)

                elif data == "search_product":
                    user_states[user_id] = {"action": "search_product"}
                    edit_message_text("🔍 أرسل اسم المنتج للبحث عنه:", chat_id, msg_id)

                # ==================== إجراءات الأدمن ====================
                elif user_id == ADMIN_ID:
                    if data == "add_product":
                        user_states[user_id] = {"action": "add_product"}
                        send_message(chat_id, "📝 أرسل اسم المنتج:")

                    elif data == "manage_products":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT id, name, price, stock, is_active, category FROM products ORDER BY id DESC LIMIT 20")
                        prods = cur.fetchall()
                        conn.close()
                        if prods:
                            rows = []
                            for pid, name, price, stock, active, cat in prods:
                                status = "🟢" if active and stock > 0 else "🔴"
                                rows.append([btn(f"{status} {name} | {price}💎 | {stock}قطعة", callback_data=f"admin_prod_{pid}", style="primary")])
                            rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                            edit_message_text("📦 *إدارة المنتجات:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))
                        else:
                            edit_message_text("❌ لا توجد منتجات.", chat_id, msg_id, reply_markup=back_btn("back_admin"))

                    elif data.startswith("admin_prod_"):
                        pid = int(data[11:])
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT * FROM products WHERE id = ?", (pid,))
                        p = cur.fetchone()
                        conn.close()
                        if p:
                            name, price, stock, sold, active, cat = p[1], p[3], p[5], p[6], p[11], p[9]
                            text = f"""
📦 *{name}*
💰 {price} {cfg('currency')} | 🟢 {stock} قطعة
📂 {cat or 'عام'} | {'متاح' if active else 'غير متاح'}
📊 بيع: {sold}
"""
                            kb = build_kb([
                                [btn("✏️ تعديل", callback_data=f"edit_prod_{pid}", style="primary"),
                                 btn("🗑 حذف", callback_data=f"del_prod_{pid}", style="danger")],
                                [btn("🔄 تبديل الحالة", callback_data=f"toggle_prod_{pid}", style="primary")],
                                [btn("🔙 رجوع", callback_data="manage_products", style="primary")]
                            ])
                            edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)

                    elif data.startswith("toggle_prod_"):
                        pid = int(data[12:])
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT is_active FROM products WHERE id = ?", (pid,))
                        r = cur.fetchone()
                        if r:
                            new = 0 if r[0] == 1 else 1
                            cur.execute("UPDATE products SET is_active = ? WHERE id = ?", (new, pid))
                            conn.commit()
                            answer_callback(cq_id, f"✅ تم {'تفعيل' if new else 'تعطيل'} المنتج")
                        conn.close()

                    elif data.startswith("del_prod_"):
                        pid = int(data[9:])
                        edit_message_text("⚠️ هل أنت متأكد من حذف المنتج؟", chat_id, msg_id, reply_markup=confirm_cancel_kb(f"confirm_del_{pid}", f"admin_prod_{pid}"))

                    elif data.startswith("confirm_del_"):
                        pid = int(data[12:])
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("DELETE FROM products WHERE id = ?", (pid,))
                        conn.commit()
                        conn.close()
                        edit_message_text("✅ تم حذف المنتج.", chat_id, msg_id, reply_markup=back_btn("manage_products"))

                    elif data == "rewards_admin":
                        kb = build_kb([
                            [btn("🎁 فتح/غلق اليومية", callback_data="toggle_daily", style="primary"),
                             btn("⚙️ نقاط اليومية", callback_data="set_daily_points", style="primary")],
                            [btn("⚙️ نقاط الإحالة", callback_data="set_ref_points", style="primary"),
                             btn("💰 مكافأة الترحيب", callback_data="set_welcome_bonus", style="primary")],
                            [btn("🔙 رجوع", callback_data="back_admin", style="primary")]
                        ])
                        edit_message_text("🎁 *إدارة الجوائز:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)

                    elif data == "toggle_daily":
                        st = cfg("daily_status")
                        set_cfg("daily_status", "off" if st == "on" else "on")
                        answer_callback(cq_id, f"✅ الجائزة {'مغلقة' if st == 'on' else 'مفتوحة'} الآن")

                    elif data == "set_daily_points":
                        user_states[user_id] = {"action": "set_daily_points"}
                        send_message(chat_id, "📝 أرسل عدد النقاط اليومية:")

                    elif data == "set_ref_points":
                        user_states[user_id] = {"action": "set_ref_points"}
                        send_message(chat_id, "📝 أرسل عدد نقاط الإحالة:")

                    elif data == "set_welcome_bonus":
                        user_states[user_id] = {"action": "set_welcome_bonus"}
                        send_message(chat_id, "📝 أرسل مكافأة الترحيب:")

                    elif data == "users_admin":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT COUNT(*) FROM users")
                        total = cur.fetchone()[0]
                        cur.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
                        banned = cur.fetchone()[0]
                        cur.execute("SELECT COUNT(*) FROM users WHERE is_premium = 1")
                        premium = cur.fetchone()[0]
                        conn.close()
                        text = f"""
👥 *إدارة المستخدمين*
━━━━━━━━━━━━━━━━━━
👥 الكل: {total}
🚫 المحظورين: {banned}
⭐ المميزين: {premium}
━━━━━━━━━━━━━━━━━━
"""
                        kb = build_kb([
                            [btn("🚫 محظورين", callback_data="banned_users", style="primary"),
                             btn("⭐ مميزين", callback_data="premium_users", style="primary")],
                            [btn("🔙 رجوع", callback_data="back_admin", style="primary")]
                        ])
                        edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)

                    elif data == "links_admin":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT code, points, max_uses, used_count, expire_at FROM links ORDER BY expire_at DESC LIMIT 10")
                        links = cur.fetchall()
                        conn.close()
                        if links:
                            rows = []
                            for code, pts, mx, used, exp in links:
                                status = "🟢" if used < mx and exp > int(time.time()) else "🔴"
                                link_url = f"https://t.me/{BOT_USERNAME}?start={code}"
                                rows.append([btn(f"{status} {pts}💎 | {used}/{mx}", url=link_url, style="primary")])
                            rows.append([btn("➕ رابط جديد", callback_data="make_link", style="primary")])
                            rows.append([btn("🗑 حذف كل المنتهية", callback_data="delete_expired_links", style="danger")])
                            rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                            edit_message_text("🔗 *الروابط النشطة:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))
                        else:
                            edit_message_text("❌ لا توجد روابط.", chat_id, msg_id, reply_markup=back_btn("back_admin"))

                    elif data == "make_link":
                        user_states[user_id] = {"action": "make_link"}
                        send_message(chat_id, "📝 أرسل: عدد_النقاط عدد_الاستخدامات عدد_الساعات\nمثال: 50 10 24")

                    elif data == "delete_expired_links":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("DELETE FROM links WHERE expire_at < ? OR used_count >= max_uses", (int(time.time()),))
                        conn.commit()
                        conn.close()
                        answer_callback(cq_id, "✅ تم حذف الروابط المنتهية")

                    elif data == "coupons_admin":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT code, discount_percent, max_uses, used_count, expire_at, is_active FROM coupons ORDER BY expire_at DESC LIMIT 10")
                        coupons = cur.fetchall()
                        conn.close()
                        if coupons:
                            rows = []
                            for code, disc, mx, used, exp, active in coupons:
                                status = "🟢" if active and used < mx and exp > int(time.time()) else "🔴"
                                rows.append([btn(f"{status} {code} | {disc}% | {used}/{mx}", callback_data=f"admin_coupon_{code}", style="primary")])
                            rows.append([btn("➕ كوبون جديد", callback_data="add_coupon", style="primary")])
                            rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                            edit_message_text("🎫 *الكوبونات:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))
                        else:
                            edit_message_text("❌ لا توجد كوبونات.", chat_id, msg_id, reply_markup=back_btn("back_admin"))

                    elif data == "add_coupon":
                        user_states[user_id] = {"action": "add_coupon"}
                        send_message(chat_id, "📝 أرسل: نسبة_الخصم الحد_الأقصى_للاستخدام المدة_بالساعات الحد_الأدنى_للشراء\nمثال: 20 50 72 100")

                    elif data == "withdrawals_admin":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT id, user_id, amount, method, status, created_at FROM withdrawals ORDER BY created_at DESC LIMIT 10")
                        withdrawals = cur.fetchall()
                        conn.close()
                        if withdrawals:
                            rows = []
                            for wid, uid_w, amount, method, status, created in withdrawals:
                                semoji = "🟢" if status == "completed" else "🟡" if status == "pending" else "🔴"
                                rows.append([btn(f"{semoji} {amount}💎 | {uid_w}", callback_data=f"admin_withdraw_{wid}", style="primary")])
                            rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                            edit_message_text("💰 *طلبات السحب:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))
                        else:
                            edit_message_text("❌ لا توجد طلبات.", chat_id, msg_id, reply_markup=back_btn("back_admin"))

                    elif data == "tickets_admin":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT id, user_id, subject, status FROM support_tickets WHERE status = 'open' ORDER BY created_at DESC LIMIT 10")
                        tickets = cur.fetchall()
                        conn.close()
                        if tickets:
                            rows = []
                            for tid, uid_t, subject, status in tickets:
                                rows.append([btn(f"🟡 {uid_t}: {subject[:20]}", callback_data=f"admin_ticket_{tid}", style="primary")])
                            rows.append([btn("🔙 رجوع", callback_data="back_admin", style="primary")])
                            edit_message_text("💬 *التذاكر المفتوحة:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=build_kb(rows))
                        else:
                            edit_message_text("✅ لا توجد تذاكر مفتوحة.", chat_id, msg_id, reply_markup=back_btn("back_admin"))

                    elif data == "broadcast":
                        user_states[user_id] = {"action": "broadcast"}
                        kb = build_kb([
                            [btn("للجميع", callback_data="bc_all", style="primary"),
                             btn("للمميزين", callback_data="bc_premium", style="primary")],
                            [btn("🔙 رجوع", callback_data="back_admin", style="primary")]
                        ])
                        edit_message_text("📢 اختر نوع البث:", chat_id, msg_id, reply_markup=kb)

                    elif data.startswith("bc_"):
                        target = data[3:]
                        user_states[user_id] = {"action": "broadcast", "target": target}
                        send_message(chat_id, "📝 أرسل الرسالة للبث (نص، صورة، فيديو):")

                    elif data == "stats":
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("SELECT COUNT(*) FROM users")
                        users = cur.fetchone()[0]
                        cur.execute("SELECT COUNT(*) FROM products")
                        prods = cur.fetchone()[0]
                        cur.execute("SELECT COUNT(*) FROM purchases")
                        purchases = cur.fetchone()[0]
                        cur.execute("SELECT SUM(price) FROM purchases")
                        total_sales = cur.fetchone()[0] or 0
                        cur.execute("SELECT SUM(balance) FROM users")
                        total_balance = cur.fetchone()[0] or 0
                        conn.close()
                        text = f"""
📊 *الإحصائيات العامة*
━━━━━━━━━━━━━━━━━━
👥 المستخدمين: {users}
📦 المنتجات: {prods}
🛒 المبيعات: {purchases}
💰 إجمالي المبيعات: {total_sales}💎
💎 إجمالي الأرصدة: {total_balance}💎
━━━━━━━━━━━━━━━━━━
"""
                        edit_message_text(text, chat_id, msg_id, parse_mode="Markdown", reply_markup=back_btn("back_admin"))

                    elif data == "advanced_settings":
                        kb = build_kb([
                            [btn("🚫 إدارة السحب", callback_data="toggle_withdraw", style="primary"),
                             btn("🛠 وضع الصيانة", callback_data="toggle_maintenance", style="primary")],
                            [btn("📢 إعداد القناة", callback_data="set_channel", style="primary"),
                             btn("💳 طرق الدفع", callback_data="set_payment_methods", style="primary")],
                            [btn("🔙 رجوع", callback_data="back_admin", style="primary")]
                        ])
                        edit_message_text("⚙️ *الإعدادات المتقدمة:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=kb)

                    elif data == "toggle_withdraw":
                        st = cfg("withdraw_status")
                        set_cfg("withdraw_status", "off" if st == "on" else "on")
                        answer_callback(cq_id, f"✅ السحب {'مغلق' if st == 'on' else 'مفتوح'} الآن")

                    elif data == "toggle_maintenance":
                        st = cfg("maintenance_mode")
                        set_cfg("maintenance_mode", "off" if st == "on" else "on")
                        answer_callback(cq_id, f"✅ وضع الصيانة {'مغلق' if st == 'on' else 'مفتوح'} الآن")

                    elif data == "set_channel":
                        user_states[user_id] = {"action": "set_channel"}
                        send_message(chat_id, "📝 أرسل معرف القناة (@username):")

                    elif data == "set_payment_methods":
                        user_states[user_id] = {"action": "set_payment_methods"}
                        send_message(chat_id, "📝 أرسل طرق الدفع مفصولة بفواصل:\nمثال: فودافون كاش,تحويل بنكي, PayPal")

                    elif data == "search_user":
                        user_states[user_id] = {"action": "search_user"}
                        send_message(chat_id, "🔍 أرسل ID المستخدم:")

                    elif data == "restart_bot":
                        edit_message_text("✅ جاري إعادة التشغيل...", chat_id, msg_id)
                        os._exit(0)

                    elif data == "back_admin":
                        edit_message_text("⚙️ *لوحة التحكم:*", chat_id, msg_id, parse_mode="Markdown", reply_markup=admin_panel())

                    elif data.startswith("ban_user_"):
                        target_id = int(data[9:])
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (target_id,))
                        conn.commit()
                        conn.close()
                        answer_callback(cq_id, f"✅ تم حظر {target_id}")

                    elif data.startswith("unban_user_"):
                        target_id = int(data[11:])
                        conn = get_conn()
                        cur = conn.cursor()
                        cur.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (target_id,))
                        conn.commit()
                        conn.close()
                        answer_callback(cq_id, f"✅ تم فك حظر {target_id}")

                elif data == "delivery_auto" or data == "delivery_manual":
                    if user_id in user_states and "action" in user_states[user_id]:
                        delivery = "auto" if data == "delivery_auto" else "manual"
                        user_states[user_id]["delivery"] = delivery
                        if delivery == "auto":
                            send_message(chat_id, "📝 أرسل المحتوى الذي سيتم تسليمه:")
                        else:
                            user_states[user_id]["image_done"] = True
                            send_message(chat_id, "🖼 أرسل صورة المنتج (أو أرسل 'تخطي'):")

                else:
                    answer_callback(cq_id, "👨‍💻 جاري التطوير...")

    except Exception as e:
        logger.error(f"خطأ: {e}")
        time.sleep(1)
     # ==================== دالة الشراء ====================
def process_purchase(uid, pid, chat_id, msg_id, coupon_code=None):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM products WHERE id = ? AND is_active = 1 AND stock > 0", (pid,))
        p = cur.fetchone()
        if not p:
            conn.close()
            edit_message_text("❌ المنتج غير متاح.", chat_id, msg_id, reply_markup=back_btn("shop"))
            return

        name, desc, price, oprice, stock, sold, delivery, content, cat, img, active, added, disc = p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], p[12], p[13]
        final_price = price

        if coupon_code:
            cur.execute("SELECT discount_percent, max_uses, used_count, expire_at, min_purchase, is_active FROM coupons WHERE code = ?", (coupon_code,))
            coupon = cur.fetchone()
            if coupon:
                disc_percent, max_uses, used_count, expire_at, min_purchase, is_active = coupon
                if is_active and used_count < max_uses and int(time.time()) < expire_at and price >= min_purchase:
                    final_price = int(price * (1 - disc_percent / 100))
                    cur.execute("UPDATE coupons SET used_count = used_count + 1 WHERE code = ?", (coupon_code,))
                    conn.commit()

        if is_premium(uid):
            final_price = int(final_price * 0.9)

        cur.execute("SELECT balance FROM users WHERE user_id = ?", (uid,))
        bal = cur.fetchone()[0]
        if bal < final_price:
            conn.close()
            edit_message_text(f"❌ رصيدك غير كافٍ. المطلوب: {final_price} {cfg('currency')}", chat_id, msg_id, reply_markup=back_btn("shop"))
            return

        cur.execute("UPDATE users SET balance = balance - ?, total_spent = total_spent + ? WHERE user_id = ?",
                    (final_price, final_price, uid))
        cur.execute("UPDATE products SET stock = stock - 1, sold = sold + 1 WHERE id = ?", (pid,))
        cur.execute("INSERT INTO purchases (user_id, product_id, product_name, price, delivery_type, content, purchased_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (uid, pid, name, final_price, delivery, content, int(time.time())))
        conn.commit()
        conn.close()

        add_notification(uid, f"🛒 تم شراء {name} بنجاح!")

        if delivery == "auto":
            edit_message_text(f"✅ *تم الشراء بنجاح!*\n━━━━━━━━━━━━━━━━━━\n📦 المنتج: {name}\n💰 السعر: {final_price} {cfg('currency')}\n📦 المحتوى:\n`{content}`", chat_id, msg_id, parse_mode="Markdown", reply_markup=back_btn("shop"))
        else:
            edit_message_text(f"✅ *تم تسجيل طلبك!*\n━━━━━━━━━━━━━━━━━━\n📦 المنتج: {name}\n💰 السعر: {final_price} {cfg('currency')}\n📞 سيتواصل معك فريق الدعم قريباً.", chat_id, msg_id, parse_mode="Markdown", reply_markup=back_btn("shop"))

        try:
            kb = build_kb([[btn("👤 المشتري", url=f"tg://user?id={uid}", style="primary")]])
            send_message(ADMIN_ID, f"🔔 *عملية شراء جديدة*\n━━━━━━━━━━━━━━━━━━\n👤 المشتري: [{uid}](tg://user?id={uid})\n📦 المنتج: {name}\n💰 السعر: {final_price} {cfg('currency')}\n🚚 التوصيل: {delivery}", parse_mode="Markdown", reply_markup=kb)
        except:
            pass
    except Exception as e:
        edit_message_text(f"❌ حدث خطأ: {e}", chat_id, msg_id, reply_markup=back_btn("shop"))


# ==================== معالج الكوبون للشراء ====================
def handle_coupon_for_purchase(msg):
    uid = msg["from"]["id"]
    chat_id = msg["chat"]["id"]
    text = msg.get("text", "").strip()

    if uid in user_states and user_states[uid].get("action") == "buy_with_coupon":
        pid = user_states[uid]["product_id"]
        user_states[uid]["coupon"] = text
        process_purchase(uid, pid, chat_id, msg["message_id"], text)


# ==================== معالج المراجعة ====================
def handle_review_comment(msg):
    uid = msg["from"]["id"]
    chat_id = msg["chat"]["id"]
    comment = msg.get("text", "").strip()

    if uid in user_states and user_states[uid].get("action") == "review_comment":
        pid = user_states[uid]["product_id"]
        rating = user_states[uid]["rating"]
        if comment == "تخطي":
            comment = ""
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("INSERT INTO reviews (user_id, product_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?)",
                    (uid, pid, rating, comment, int(time.time())))
        conn.commit()
        conn.close()
        send_message(chat_id, "✅ شكراً لتقييمك!")
        del user_states[uid]


# ==================== معالج حالات المستخدم للرسائل النصية (يكمل معالج الخطوات) ====================
# هذا الجزء مدمج داخل الحلقة الرئيسية في if user_id in user_states
# تمت معالجته في الجزء الثاني


print(f"""
╔══════════════════════════════════════╗
║     🤖 {cfg('bot_name')} قيد التشغيل...      ║
║     👨‍💻 المطور: Naruto Alyutuber        ║
║     👤 المعرف: @IDLEBX.                                    ║
║     📱 اليوزر: @{BOT_USERNAME}                           ║
╚══════════════════════════════════════╝
""")   
