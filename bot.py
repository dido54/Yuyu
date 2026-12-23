import asyncio
import html
import logging
import io
import sqlite3
import os
import random
import re
import time
import zlib
from datetime import datetime
from zoneinfo import ZoneInfo

import aiosqlite
from aiohttp import web
from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import BaseFilter, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           Message, BufferedInputFile, ChatJoinRequest)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN", "")
OWNERS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
DB_PATH = os.getenv("DB_PATH", "bot.db")
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Tashkent"))
# MongoDB: bo'sh qoldirilsa, bot avvalgidek faqat mahalliy SQLite bilan ishlaydi.
MONGO_URI = os.getenv("MONGO_URI", "").strip()
MONGO_DB = os.getenv("MONGO_DB", "kiko")
MONGO_SYNC_SEC = max(10, int(os.getenv("MONGO_SYNC_SEC", "30")))

bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())
db: aiosqlite.Connection = None  # type: ignore
_me = None



# ───────────────────────── Tugmalar ─────────────────────────
B_CODE, B_ALL, B_SEARCH, B_FAV, B_ADMIN = ("🔢 Kod orqali topish", "📚 Barcha animelar",
                                           "🔎 Qidiruv", "⭐ Sevimlilar", "🛠 Admin panel")
B_RANDOM_USER, B_PROFILE, B_SPONSOR = "🎲 Tasodifiy anime", "👤 Profil", "🤝 Homiylik"
B_VIP, B_PROFILE_SPONSOR = "💎 VIP", "👤 Profil / 🤝 Homiylik"
A_SETTINGS = "⚙️ Bot sozlamalari"
A_SPONSOR_SET, A_VIP_PRICE, A_CREDIT = "🤝 Homiy username", "💎 VIP narxi", "💰 Balans to'ldirish"
A_CARD, A_PAYMENTS, A_VIPCH = "💳 To'lov kartasi", "🧾 To'lovlar", "💎 VIP kanallari"
A_CHANNELS, A_TOOLS = "📡 Kanallar", "🧰 Boshqa sozlamalar"
A_ADD, A_EP, A_DEL = "➕ Anime qo'shish", "🎞 Qism qo'shish", "🗑 Anime o'chirish"
A_FORCE, A_POSTCH = "📢 Majburiy kanallar", "📣 Post kanallar"
A_POST, A_SCH = "📤 Post yuborish", "📅 Rejalashtirilgan postlar"
A_STICK, A_CAST, A_ADMINS = "🎭 Stikerlar", "📨 Xabar yuborish", "👮 Adminlar"
A_STATS, A_BACK = "📊 Statistika", "⬅️ Asosiy menyu"
A_EDIT, A_BACKUP, A_RESTORE, A_RANDOM = "✏️ Anime tahrirlash", "📦 Backup yaratish", "♻️ Backup tiklash", "🎲 Kunlik tasodifiy post"
A_MEDIA = "🔁 Media ko'chirish"
A_PREM, A_PROMO, B_PROMO = "🌟 Premyera post", "🎁 Promo kodlar", "🎁 Promo kod"
# Guruh tugmalari: bosilganda ichki menyu ochiladi
A_ANIME, A_POSTS, A_PANEL = "🎬 Anime", "📮 Postlar", "⬅️ Admin panel"
YEAR_UNKNOWN, LANG_UZ = "????", "O'zbek tili"
# Anime qo'shishda tanlash uchun tayyor tavsiflar (hamma animega mos)
DESC_PRESETS = [
    "🔥 Qiziqarli syujet, kuchli qahramonlar va unutilmas lahzalarga boy anime. Yoqimli tomosha!",
    "⚔️ Jang, sarguzasht va do'stlik mavzusidagi ajoyib anime. Bir boshlasangiz, to'xtay olmaysiz!",
    "💫 Chiroyli animatsiya, ta'sirli musiqa va hayajonli voqealar sizni kutmoqda. Hoziroq tomosha qiling!",
    "❤️ Hissiyotga boy, o'ylantiradigan va yuragingizga yetib boradigan hikoya. Qismlarni o'tkazib yubormang!",
]
CANCEL, DONE = "❌ Bekor qilish", "✅ Tugatish"
USER_BTNS = [B_CODE, B_ALL, B_SEARCH, B_FAV, B_RANDOM_USER, B_VIP, B_PROMO, B_PROFILE_SPONSOR]
ADMIN_BTNS = [A_ANIME, A_POSTS, A_CHANNELS, A_PAYMENTS, A_PROMO, A_STATS, A_TOOLS, A_SETTINGS, A_BACK]
SETTINGS_BTNS = [A_SPONSOR_SET, A_VIP_PRICE, A_CARD, A_CREDIT, A_PANEL]
ANIME_BTNS = [A_ADD, A_EP, A_EDIT, A_DEL, A_PANEL]
POSTS_BTNS = [A_PREM, A_SCH, A_RANDOM, A_POST, A_PANEL]
CHANNEL_BTNS = [A_FORCE, A_POSTCH, A_VIPCH, A_PANEL]
TOOLS_BTNS = [A_STICK, A_CAST, A_ADMINS, A_BACKUP, A_RESTORE, A_MEDIA, A_PANEL]


def e(t):
    return html.escape(str(t or ""))


def main_kb(admin=False):
    b = ReplyKeyboardBuilder()
    for t in USER_BTNS:
        b.button(text=t)
    if admin:
        b.button(text=B_ADMIN)
    b.adjust(2, 2, 2, 2, 1)
    return b.as_markup(resize_keyboard=True)


def admin_kb():
    b = ReplyKeyboardBuilder()
    for t in ADMIN_BTNS:
        b.button(text=t)
    b.adjust(2)
    return b.as_markup(resize_keyboard=True)


def admin_anime_kb():
    b = ReplyKeyboardBuilder()
    for t in ANIME_BTNS:
        b.button(text=t)
    b.adjust(2, 2, 1)
    return b.as_markup(resize_keyboard=True)


def section_kb(state_name):
    """FSM holati qaysi bo'limga tegishli bo'lsa, o'sha bo'lim klaviaturasini qaytaradi."""
    grp = (state_name or "").split(":")[0]
    if grp in ("AddAnime", "AddEp", "DelAnime", "EditAnime"):
        return admin_anime_kb()
    if grp in ("PostNow", "Sch", "Premiere"):
        return admin_posts_kb()
    if grp in ("SponsorSet", "VipPriceSet", "WalletCredit", "CardSet"):
        return admin_settings_kb()
    if grp == "ChanAdd":
        return admin_channels_kb()
    return admin_kb()


def admin_posts_kb():
    b = ReplyKeyboardBuilder()
    for t in POSTS_BTNS:
        b.button(text=t)
    b.adjust(1, 2, 1, 1)
    return b.as_markup(resize_keyboard=True)


def admin_channels_kb():
    b = ReplyKeyboardBuilder()
    for t in CHANNEL_BTNS:
        b.button(text=t)
    b.adjust(2, 1, 1)
    return b.as_markup(resize_keyboard=True)


def admin_tools_kb():
    b = ReplyKeyboardBuilder()
    for t in TOOLS_BTNS:
        b.button(text=t)
    b.adjust(2, 2, 2, 1)
    return b.as_markup(resize_keyboard=True)


def admin_settings_kb():
    b = ReplyKeyboardBuilder()
    for t in SETTINGS_BTNS:
        b.button(text=t)
    b.adjust(2, 2)
    return b.as_markup(resize_keyboard=True)


def cancel_kb(done=False):
    b = ReplyKeyboardBuilder()
    b.button(text=DONE if done else CANCEL)
    return b.as_markup(resize_keyboard=True)


# ───────────────────────── Baza ─────────────────────────
DB_GEN = 0  # init_db() har chaqirilganda oshadi (backup tiklanganda ham)


async def init_db():
    global db, DB_GEN
    DB_GEN += 1
    if DB_PATH != ":memory:":
        folder = os.path.dirname(os.path.abspath(DB_PATH))
        os.makedirs(folder, exist_ok=True)
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, username TEXT,
        joined REAL, last_seen REAL);
    CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS anime(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT,
        description TEXT, genre TEXT, poster TEXT, views INTEGER DEFAULT 0, created REAL, year TEXT DEFAULT '', language TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS seasons(anime_id INTEGER, season_number INTEGER, title TEXT DEFAULT '',
        created REAL, PRIMARY KEY(anime_id, season_number));
    CREATE TABLE IF NOT EXISTS episodes(id INTEGER PRIMARY KEY AUTOINCREMENT, anime_id INTEGER,
        season_number INTEGER DEFAULT 1, number INTEGER, file_id TEXT, ftype TEXT,
        UNIQUE(anime_id, season_number, number));
    CREATE TABLE IF NOT EXISTS favorites(user_id INTEGER, anime_id INTEGER,
        PRIMARY KEY(user_id, anime_id));
    CREATE TABLE IF NOT EXISTS channels(chat_id INTEGER, kind TEXT, title TEXT, link TEXT,
        PRIMARY KEY(chat_id, kind));
    CREATE TABLE IF NOT EXISTS stickers(id INTEGER PRIMARY KEY AUTOINCREMENT, file_id TEXT UNIQUE);
    CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY AUTOINCREMENT, anime_id INTEGER,
        next_run REAL, interval_min INTEGER, source TEXT DEFAULT 'manual');
    CREATE TABLE IF NOT EXISTS random_config(id INTEGER PRIMARY KEY CHECK(id=1), count INTEGER, last_date TEXT);
    CREATE TABLE IF NOT EXISTS join_requests(user_id INTEGER, chat_id INTEGER, requested REAL,
        PRIMARY KEY(user_id, chat_id));
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS wallets(user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY, kind TEXT, value INTEGER,
        max_uses INTEGER, created REAL);
    CREATE TABLE IF NOT EXISTS promo_uses(code TEXT, user_id INTEGER, PRIMARY KEY(code, user_id));
    CREATE TABLE IF NOT EXISTS vip_members(user_id INTEGER PRIMARY KEY, expires_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
        amount INTEGER NOT NULL, months INTEGER NOT NULL DEFAULT 0,
        receipt_file_id TEXT NOT NULL, receipt_type TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', decision TEXT DEFAULT '',
        created REAL NOT NULL, decided REAL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS media_export(anime_id INTEGER, kind TEXT, season_number INTEGER DEFAULT 1,
        number INTEGER, message_id INTEGER, PRIMARY KEY(anime_id, kind, season_number, number));
    CREATE TABLE IF NOT EXISTS media_import(anime_id INTEGER, kind TEXT, season_number INTEGER DEFAULT 1,
        number INTEGER, PRIMARY KEY(anime_id, kind, season_number, number));
    CREATE TABLE IF NOT EXISTS media_pending(anime_id INTEGER, kind TEXT, season_number INTEGER DEFAULT 1,
        number INTEGER, file_id TEXT, ftype TEXT,
        PRIMARY KEY(anime_id, kind, season_number, number));
    """)
    # Eski bazalar uchun yangi ustunlarni xavfsiz qo'shish
    cols = {r[1] for r in await (await db.execute("PRAGMA table_info(anime)")).fetchall()}
    if "year" not in cols:
        await db.execute("ALTER TABLE anime ADD COLUMN year TEXT DEFAULT ''")
    if "language" not in cols:
        await db.execute("ALTER TABLE anime ADD COLUMN language TEXT DEFAULT ''")

    # Fasl tizimiga xavfsiz migratsiya: eski qismlar 1-faslga o'tkaziladi.
    ep_cols = {r[1] for r in await (await db.execute("PRAGMA table_info(episodes)")).fetchall()}
    if "season_number" not in ep_cols:
        await db.execute("ALTER TABLE episodes RENAME TO episodes_old")
        await db.execute("""CREATE TABLE episodes(id INTEGER PRIMARY KEY AUTOINCREMENT, anime_id INTEGER,
            season_number INTEGER DEFAULT 1, number INTEGER, file_id TEXT, ftype TEXT,
            UNIQUE(anime_id, season_number, number))""")
        await db.execute("INSERT INTO episodes(id,anime_id,season_number,number,file_id,ftype) "
                         "SELECT id,anime_id,1,number,file_id,ftype FROM episodes_old")
        await db.execute("DROP TABLE episodes_old")
    await db.execute("INSERT OR IGNORE INTO seasons(anime_id,season_number,title,created) "
                     "SELECT DISTINCT anime_id,1,'',? FROM episodes", (time.time(),))
    await db.execute("INSERT OR IGNORE INTO seasons(anime_id,season_number,title,created) "
                     "SELECT id,1,'',? FROM anime", (time.time(),))

    # Media ko'chirish jadvallarida ham fasl raqami bo'lishi shart.
    for table, extra in (("media_export", "message_id INTEGER"),
                         ("media_import", ""),
                         ("media_pending", "file_id TEXT, ftype TEXT")):
        tcols = {r[1] for r in await (await db.execute(f"PRAGMA table_info({table})")).fetchall()}
        if "season_number" not in tcols:
            await db.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
            if table == "media_export":
                await db.execute("CREATE TABLE media_export(anime_id INTEGER,kind TEXT,season_number INTEGER DEFAULT 1,number INTEGER,message_id INTEGER,PRIMARY KEY(anime_id,kind,season_number,number))")
                await db.execute("INSERT INTO media_export SELECT anime_id,kind,1,number,message_id FROM media_export_old")
            elif table == "media_import":
                await db.execute("CREATE TABLE media_import(anime_id INTEGER,kind TEXT,season_number INTEGER DEFAULT 1,number INTEGER,PRIMARY KEY(anime_id,kind,season_number,number))")
                await db.execute("INSERT INTO media_import SELECT anime_id,kind,1,number FROM media_import_old")
            else:
                await db.execute("CREATE TABLE media_pending(anime_id INTEGER,kind TEXT,season_number INTEGER DEFAULT 1,number INTEGER,file_id TEXT,ftype TEXT,PRIMARY KEY(anime_id,kind,season_number,number))")
                await db.execute("INSERT INTO media_pending SELECT anime_id,kind,1,number,file_id,ftype FROM media_pending_old")
            await db.execute(f"DROP TABLE {table}_old")
    schedule_cols = {r[1] for r in await (await db.execute("PRAGMA table_info(schedules)")).fetchall()}
    if "source" not in schedule_cols:
        await db.execute("ALTER TABLE schedules ADD COLUMN source TEXT DEFAULT 'manual'")
    await db.commit()


# ───────────────────────── MongoDB zaxira (SQLite faylini Mongo'da saqlash) ─────────────────────────
# Render Free'da fayl tizimi vaqtinchalik. Shuning uchun baza snapshoti MongoDB'da saqlanadi:
#  • ishga tushganda Mongo'dagi oxirgi snapshot yuklab olinadi;
#  • baza o'zgarsa, har MONGO_SYNC_SEC soniyada yangi snapshot Mongo'ga yoziladi;
#  • bot to'xtatilganda (deploy/restart) oxirgi marta saqlanadi.
_mongo_coll = None
_mongo_last = None  # oxirgi muvaffaqiyatli saqlangan holat: (DB_GEN, total_changes)
_mongo_lock = asyncio.Lock()
MONGO_CHUNK = 4 * 1024 * 1024  # bitta hujjat 16 MB dan oshmasligi uchun bo'laklaymiz


def _mongo_collection():
    global _mongo_coll
    if _mongo_coll is None:
        from pymongo import AsyncMongoClient
        client = AsyncMongoClient(MONGO_URI, serverSelectionTimeoutMS=15000)
        _mongo_coll = client[MONGO_DB]["sqlite_backup"]
    return _mongo_coll


async def mongo_load() -> bool:
    """Mongo'dagi snapshotni DB_PATH ga yozadi. Snapshot bo'lmasa False. Ulanish xatosida istisno ko'taradi."""
    coll = _mongo_collection()
    meta = await coll.find_one({"_id": "meta"})
    if not meta:
        return False
    parts = []
    for i in range(meta["chunks"]):
        doc = await coll.find_one({"_id": f"{meta['gen']}:{i}"})
        if doc is None:
            raise RuntimeError(f"Mongo snapshot buzilgan: {meta['gen']}:{i} bo'lagi yo'q")
        parts.append(bytes(doc["data"]))
    raw = await asyncio.to_thread(zlib.decompress, b"".join(parts))
    test = sqlite3.connect(":memory:")
    try:
        test.deserialize(raw)
        if test.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Mongo snapshot integrity_check dan o'tmadi")
    finally:
        test.close()
    folder = os.path.dirname(os.path.abspath(DB_PATH))
    os.makedirs(folder, exist_ok=True)
    with open(DB_PATH, "wb") as f:
        f.write(raw)
    logging.info("Mongo'dan baza yuklandi: %s bayt (saqlangan: %s)", len(raw), meta.get("ts"))
    return True


async def mongo_save(force=False) -> bool:
    """Baza o'zgargan bo'lsa (yoki force=True) snapshotni Mongo'ga yozadi."""
    global _mongo_last
    if not MONGO_URI or db is None:
        return False
    async with _mongo_lock:
        state = (DB_GEN, db.total_changes)
        if not force and state == _mongo_last:
            return False
        from bson import Binary
        await db.commit()
        target = sqlite3.connect(":memory:")
        try:
            await db.backup(target)
            raw = target.serialize()
        finally:
            target.close()
        blob = await asyncio.to_thread(zlib.compress, raw, 6)
        coll = _mongo_collection()
        old = await coll.find_one({"_id": "meta"})
        gen = str(int(time.time() * 1000))
        chunks = [blob[i:i + MONGO_CHUNK] for i in range(0, len(blob), MONGO_CHUNK)] or [b""]
        for i, part in enumerate(chunks):
            await coll.replace_one({"_id": f"{gen}:{i}"}, {"_id": f"{gen}:{i}", "data": Binary(part)}, upsert=True)
        # meta oxirida almashadi: yarim yozilgan snapshot hech qachon "joriy" bo'lib qolmaydi
        await coll.replace_one({"_id": "meta"}, {"_id": "meta", "gen": gen, "chunks": len(chunks),
                                                 "size": len(raw), "ts": datetime.now(TZ).isoformat()}, upsert=True)
        if old and old.get("gen") != gen:
            await coll.delete_many({"_id": {"$regex": f"^{re.escape(str(old['gen']))}:"}})
        _mongo_last = state
        logging.info("Baza Mongo'ga saqlandi: %s bayt (siqilgan %s)", len(raw), len(blob))
        return True


async def mongo_sync_loop():
    while True:
        await asyncio.sleep(MONGO_SYNC_SEC)
        try:
            await mongo_save()
        except Exception:
            logging.exception("Mongo'ga saqlashda xato (keyingi urinishda qayta uriniladi)")


async def mongo_startup():
    """Bot ishga tushishidan OLDIN chaqiriladi. Ulanib bo'lmasa botni to'xtatadi: bo'sh baza bilan
    ishga tushib, Mongo'dagi yaxshi nusxani ustidan yozib yubormaslik uchun."""
    last = None
    for attempt in range(1, 6):
        try:
            if await mongo_load():
                return
            logging.info("Mongo'da snapshot yo'q: mahalliy bazadan boshlanadi (birinchi saqlash tez orada).")
            return
        except Exception as ex:
            last = ex
            logging.exception("Mongo'ga ulanib bo'lmadi (%s/5)", attempt)
            await asyncio.sleep(5 * attempt)
    raise SystemExit(f"MongoDB'ga ulanib bo'lmadi, ma'lumot yo'qolmasligi uchun bot to'xtadi: {last}")


async def fetch(sql, args=()):
    cur = await db.execute(sql, args)
    return await cur.fetchall()


async def one(sql, args=()):
    cur = await db.execute(sql, args)
    return await cur.fetchone()


async def run(sql, args=()):
    cur = await db.execute(sql, args)
    await db.commit()
    return cur.lastrowid


async def scalar(sql, args=()):
    r = await one(sql, args)
    return r[0] if r and r[0] is not None else 0


async def is_admin(uid):
    return uid in OWNERS or bool(await one("SELECT 1 FROM admins WHERE id=?", (uid,)))


class IsAdmin(BaseFilter):
    async def __call__(self, event) -> bool:
        return bool(event.from_user) and await is_admin(event.from_user.id)


# ───────────────────────── Yordamchilar ─────────────────────────
async def bot_username():
    global _me
    if not _me:
        _me = await bot.me()
    return _me.username


async def rand_sticker(chat_id):
    rows = await fetch("SELECT file_id FROM stickers")
    if rows:
        try:
            await bot.send_sticker(chat_id, random.choice(rows)["file_id"])
        except Exception:
            pass


def caption(a, eps):
    desc = (a["description"] or "")[:550]
    return (f"🎬 <b>{e(a['title'])}</b>\n━━━━━━━━━━━━━━\n"
            f"🎭 Janr: {e(a['genre'])}\n📅 Yil: {e(a['year'])}\n🌐 Til: {e(a['language'])}\n"
            f"🎞 Qismlar: <b>{eps}</b>\n👁 Ko'rishlar: {a['views']}\n🆔 Kod: <code>{a['id']}</code>\n"
            f"━━━━━━━━━━━━━━\n<blockquote>{e(desc)}</blockquote>")


async def anime_kb(aid, uid, page=0):
    seasons = await fetch(
        "SELECT s.season_number,s.title,COUNT(ep.id) AS cnt FROM seasons s "
        "JOIN episodes ep ON ep.anime_id=s.anime_id AND ep.season_number=s.season_number "
        "WHERE s.anime_id=? GROUP BY s.season_number,s.title ORDER BY s.season_number", (aid,))
    b = InlineKeyboardBuilder()
    for r in seasons:
        label = r["title"] or f"{r['season_number']}-fasl"
        b.button(text=f"📺 {label} ({r['cnt']} qism)",
                 callback_data=f"season:{aid}:{r['season_number']}")
    if seasons:
        b.adjust(2)
    fav = await one("SELECT 1 FROM favorites WHERE user_id=? AND anime_id=?", (uid, aid))
    b.row(InlineKeyboardButton(
        text="💔 Sevimlilardan olib tashlash" if fav else "⭐ Sevimlilarga qo'shish",
        callback_data=f"fav:{aid}:{page}"))
    return b.as_markup()


async def season_eps_kb(aid, season_number, uid, page=0):
    per = 20
    eps = await fetch("SELECT number FROM episodes WHERE anime_id=? AND season_number=? ORDER BY number",
                      (aid, season_number))
    chunk = eps[page * per:(page + 1) * per]
    b = InlineKeyboardBuilder()
    for r in chunk:
        b.button(text=str(r["number"]), callback_data=f"ep:{aid}:{season_number}:{r['number']}")
    if chunk:
        b.adjust(5)
    pages = max(1, (len(eps) + per - 1) // per)
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"epp:{aid}:{season_number}:{page-1}"))
        nav.append(InlineKeyboardButton(text=f"{page+1}/{pages}", callback_data="noop"))
        if page + 1 < pages:
            nav.append(InlineKeyboardButton(text="➡️", callback_data=f"epp:{aid}:{season_number}:{page+1}"))
        b.row(*nav)
    if eps:
        b.row(InlineKeyboardButton(text="⚡ Shu faslning barcha qismlari", callback_data=f"epall:{aid}:{season_number}"))
    b.row(InlineKeyboardButton(text="⬅️ Fasllarga qaytish", callback_data=f"seasonback:{aid}"))
    return b.as_markup(), len(eps)


async def send_anime(chat_id, aid, uid):
    a = await one("SELECT * FROM anime WHERE id=?", (aid,))
    if not a:
        await bot.send_message(chat_id, "❌ Bunday kodli anime topilmadi.")
        return
    await run("UPDATE anime SET views=views+1 WHERE id=?", (aid,))
    n = await scalar("SELECT COUNT(*) FROM episodes WHERE anime_id=?", (aid,))
    season_count = await scalar("SELECT COUNT(DISTINCT season_number) FROM episodes WHERE anime_id=?", (aid,))
    kb = await anime_kb(aid, uid)
    await rand_sticker(chat_id)
    details_text = caption(a, n) + f"\n📚 Fasllar: {season_count}"
    if a["poster"]:
        try:
            await bot.send_photo(chat_id, a["poster"], caption=details_text, reply_markup=kb)
            return
        except Exception as ex:
            logging.warning("poster send failed for anime %s: %s", aid, ex)
    await bot.send_message(chat_id, details_text, reply_markup=kb)


async def list_view(kind, page, uid):
    per = 8
    if kind == "fav":
        total = await scalar("SELECT COUNT(*) FROM favorites WHERE user_id=?", (uid,))
        rows = await fetch(
            "SELECT a.*, (SELECT COUNT(*) FROM episodes ep WHERE ep.anime_id=a.id) AS episode_count "
            "FROM anime a JOIN favorites f ON f.anime_id=a.id "
            "WHERE f.user_id=? ORDER BY f.rowid DESC LIMIT ? OFFSET ?",
            (uid, per, page * per))
        head = "⭐ <b>Sevimli animelaringiz:</b>"
        empty = "⭐ Sevimlilar ro'yxati bo'sh."
    else:
        total = await scalar("SELECT COUNT(*) FROM anime")
        rows = await fetch(
            "SELECT a.*, (SELECT COUNT(*) FROM episodes ep WHERE ep.anime_id=a.id) AS episode_count "
            "FROM anime a ORDER BY a.id DESC LIMIT ? OFFSET ?", (per, page * per))
        head = "📚 <b>Barcha animelar:</b>"
        empty = "📚 Hozircha animelar yo'q."
    if not rows:
        return empty, None

    # Janr va qism soni ro'yxatning o'zida to'liq matn ko'rinishida ko'rsatiladi.
    details = []
    b = InlineKeyboardBuilder()
    for index, r in enumerate(rows, start=page * per + 1):
        title = e(r["title"] or "Nomsiz anime")
        genre = e(r["genre"] or "Ko'rsatilmagan")
        details.append(
            f"<b>{index}. {title}</b>\n"
            f"🎭 Janr: {genre}\n"
            f"🎞 Qismlar: {r['episode_count']}"
        )
        b.button(text=f"🎬 {r['title'][:42]}", callback_data=f"an:{r['id']}")
    b.adjust(1)
    pages = (total + per - 1) // per
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"lst:{kind}:{page-1}"))
    nav.append(InlineKeyboardButton(text=f"{page+1}/{pages}", callback_data="noop"))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"lst:{kind}:{page+1}"))
    b.row(*nav)
    return head + "\n\n" + "\n\n".join(details), b.as_markup()


async def not_joined(uid):
    out = []
    for c in await fetch("SELECT * FROM channels WHERE kind='force'"):
        try:
            m = await bot.get_chat_member(c["chat_id"], uid)
            if m.status in ("left", "kicked"):
                # Maxfiy guruhga qo'shilish so'rovi yuborilgan bo'lsa,
                # admin hali tasdiqlamagan bo'lsa ham obuna bajarilgan hisoblanadi.
                requested = await one(
                    "SELECT 1 FROM join_requests WHERE user_id=? AND chat_id=?",
                    (uid, c["chat_id"]))
                if not requested:
                    out.append(c)
        except Exception:
            continue
    return out


def sub_kb(missing):
    b = InlineKeyboardBuilder()
    for c in missing:
        if c["link"]:
            b.row(InlineKeyboardButton(text=f"📢 {c['title']}", url=c["link"]))
    b.row(InlineKeyboardButton(text="💎 VIP tariflari", callback_data="vip:buy"))
    b.row(InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub"))
    return b.as_markup()


async def post_to_channels(aid):
    a = await one("SELECT * FROM anime WHERE id=?", (aid,))
    chans = await fetch("SELECT * FROM channels WHERE kind='post'")
    if not a:
        return 0, 0
    n = await scalar("SELECT COUNT(*) FROM episodes WHERE anime_id=?", (aid,))
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text="▶️ Tomosha qilish", url=f"https://t.me/{await bot_username()}?start=anime_{aid}")]])
    ok = fail = 0
    for c in chans:
        try:
            if a["poster"]:
                try:
                    await bot.send_photo(c["chat_id"], a["poster"], caption=caption(a, n), reply_markup=kb)
                except Exception as photo_ex:
                    logging.warning("poster send failed in channel %s: %s", c["chat_id"], photo_ex)
                    await bot.send_message(c["chat_id"], caption(a, n), reply_markup=kb)
            else:
                await bot.send_message(c["chat_id"], caption(a, n), reply_markup=kb)
            ok += 1
        except Exception as ex:
            logging.warning("post fail %s: %s", c["chat_id"], ex)
            fail += 1
    return ok, fail


def interval_label(m):
    return {0: "Bir marta", 60: "Har soat", 360: "Har 6 soat",
            1440: "Har kuni", 10080: "Har hafta"}.get(m, f"Har {m} daqiqa")


def fmt_ts(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d %H:%M")


async def scheduler():
    while True:
        try:
            now = time.time()
            await generate_daily_random()
            for s in await fetch("SELECT * FROM schedules WHERE next_run<=?", (now,)):
                await post_to_channels(s["anime_id"])
                if s["interval_min"] > 0:
                    nxt = s["next_run"]
                    while nxt <= now:
                        nxt += s["interval_min"] * 60
                    await run("UPDATE schedules SET next_run=? WHERE id=?", (nxt, s["id"]))
                else:
                    await run("DELETE FROM schedules WHERE id=?", (s["id"],))
        except Exception as ex:
            logging.exception("scheduler: %s", ex)
        await asyncio.sleep(20)


# ───────────────────────── Middleware (majburiy obuna) ─────────────────────────
class SubMW(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        chat = getattr(event, "chat", None) or getattr(getattr(event, "message", None), "chat", None)
        if user is None or (chat and chat.type != "private"):
            return await handler(event, data)
        state = data.get("state")
        current_state = await state.get_state() if state else None
        event_text = getattr(event, "text", None)
        callback_data = event.data if isinstance(event, CallbackQuery) else ""
        vip_flow = (
            callback_data.startswith(("vip:", "vipmonths:", "vipmethod:", "wallet:", "payapprove:", "payreject:", "payopen:"))
            or callback_data == "vip_check"
        )
        vip_state = (current_state or "").startswith("PaymentReceipt:")
        now = time.time()
        await db.execute(
            "INSERT INTO users(id,name,username,joined,last_seen) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, username=excluded.username, "
            "last_seen=excluded.last_seen",
            (user.id, user.full_name, user.username, now, now))
        await db.commit()
        if await is_admin(user.id):
            return await handler(event, data)
        # Amaldagi VIP foydalanuvchilar majburiy kanallarga obuna tekshiruvidan ozod.
        if await vip_expiry(user.id) > time.time():
            return await handler(event, data)
        if (isinstance(event, CallbackQuery) and event.data == "check_sub"):
            return await handler(event, data)
        if vip_flow or vip_state or event_text == B_VIP:
            return await handler(event, data)
        missing = await not_joined(user.id)
        if missing:
            text = "❗️ Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:"
            if isinstance(event, CallbackQuery):
                await event.answer("Avval obuna bo'ling!", show_alert=True)
            else:
                await event.answer(text, reply_markup=sub_kb(missing))
            return
        return await handler(event, data)


dp.message.outer_middleware(SubMW())
dp.callback_query.outer_middleware(SubMW())


# ───────────────────────── Holatlar ─────────────────────────
class AddAnime(StatesGroup):
    title = State(); desc = State(); genre = State(); year = State(); language = State(); poster = State()
class AddEp(StatesGroup):
    anime = State(); season = State(); files = State()
class DelAnime(StatesGroup):
    id = State()
class EditAnime(StatesGroup):
    id = State(); field = State(); value = State()
class ChanAdd(StatesGroup):
    wait = State(); link = State()
class Stick(StatesGroup):
    wait = State()
class PostNow(StatesGroup):
    anime = State()
class Sch(StatesGroup):
    anime = State(); time = State(); interval = State()
class Cast(StatesGroup):
    msg = State()
class AdmAdd(StatesGroup):
    wait = State()
class Restore(StatesGroup):
    wait = State()
class Search(StatesGroup):
    q = State()
class Code(StatesGroup):
    c = State()
class MediaCh(StatesGroup):
    wait = State()
class SponsorSet(StatesGroup):
    wait = State()
class VipPriceSet(StatesGroup):
    wait = State()
class VipMonths(StatesGroup):
    count = State()
class VipPurchase(StatesGroup):
    method = State()
class PaymentReceipt(StatesGroup):
    amount = State()
    receipt = State()
class CardSet(StatesGroup):
    wait = State()
class WalletCredit(StatesGroup):
    user_id = State()
    amount = State()


r_menu, r_media, r_admin, r_user = Router(), Router(), Router(), Router()
r_admin.message.filter(IsAdmin())
r_admin.callback_query.filter(IsAdmin())


@r_admin.message(Restore.wait, F.document)
async def restore_db(m:Message,state:FSMContext):
    if m.from_user.id not in OWNERS:
        return await m.answer("Backupni tiklash faqat bot egasiga ruxsat etilgan.")
    doc=m.document
    if not (doc.file_name or "").lower().endswith(".db"):
        return await m.answer("Faqat .db backup faylini yuboring.")
    file=await bot.get_file(doc.file_id)
    buf=io.BytesIO(); await bot.download_file(file.file_path,buf)
    raw=buf.getvalue()
    try:
        test=sqlite3.connect(":memory:"); test.deserialize(raw)
        ok=test.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        test.close()
        if not ok: raise ValueError("integrity")
        keep = {k: await get_setting(k) for k in KEEP_SETTINGS}
        pend = [tuple(r) for r in await fetch(
            "SELECT anime_id,kind,season_number,number,file_id,ftype FROM media_pending")]
        await db.close()
        with open(DB_PATH,"wb") as f: f.write(raw)
        await init_db()
        # Backupdagi file_id lar boshqa botniki bo'lishi mumkin: media holatini noldan boshlaymiz,
        # media sozlamalari va kutayotgan (oldin kelgan) medialar esa saqlanadi.
        for k, v in keep.items():
            await set_setting(k, v)
        await run("DELETE FROM media_import")
        await run("DELETE FROM media_export")
        await run("DELETE FROM media_pending")
        for p in pend:
            await run("INSERT OR REPLACE INTO media_pending VALUES(?,?,?,?,?,?)", p)
        await set_setting("media_migration", "pending")
        applied = await apply_pending()
        await state.clear()
        txt = "✅ Backup tiklandi. Bot ma'lumotlari qayta yuklandi."
        if applied:
            txt += f"\n📥 Oldindan kelgan {applied} ta media o'rnatildi."
        txt += ("\n\n🖼 Video va postlar eski botniki bo'lsa, «🔁 Media ko'chirish» bo'limidan "
                "maxfiy kanal orqali o'rnating.")
        await m.answer(txt, reply_markup=admin_kb())
    except Exception:
        logging.exception("restore failed")
        try:
            await db.execute("SELECT 1")
        except Exception:
            await init_db()
        await m.answer("❌ Backup fayli yaroqsiz yoki tiklab bo'lmadi. Joriy bazani tiklashga urinish tugadi.")




# ───────────────────────── Menyu tugmalari (holatni bekor qiladi) ─────────────────────────
@r_menu.message(F.text.in_({CANCEL, DONE, A_BACK, A_PANEL}))
async def cancel(m: Message, state: FSMContext):
    if m.text == DONE:
        await flush_eps(m.from_user.id, m.chat.id)
    else:
        EP_BUF.pop(m.from_user.id, None)
    prev_state = await state.get_state()
    await state.clear()
    adm = await is_admin(m.from_user.id)
    if m.text == A_BACK or not adm:
        await m.answer("🏠 Asosiy menyu", reply_markup=main_kb(adm))
    elif m.text == A_PANEL:
        await m.answer("🛠 <b>Admin panel</b>\n━━━━━━━━━━━━━━\nBo'limni tanlang 👇", reply_markup=admin_kb())
    else:
        await m.answer("✅ Bajarildi." if m.text == DONE else "❌ Bekor qilindi.",
                       reply_markup=section_kb(prev_state))


@r_menu.message(F.text == B_CODE)
async def b_code(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Code.c)
    await m.answer("🔢 Anime kodini yuboring:")


@r_menu.message(F.text == B_SEARCH)
async def b_search(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Search.q)
    await m.answer("🔎 Anime nomini yozing:")


@r_menu.message(F.text == B_ALL)
async def b_all(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await list_view("all", 0, m.from_user.id)
    await m.answer(t, reply_markup=kb)


@r_menu.message(F.text == B_FAV)
async def b_fav(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await list_view("fav", 0, m.from_user.id)
    await m.answer(t, reply_markup=kb)


async def wallet_balance(uid):
    return int(await scalar("SELECT balance FROM wallets WHERE user_id=?", (uid,)) or 0)


async def vip_expiry(uid):
    row = await one("SELECT expires_at FROM vip_members WHERE user_id=?", (uid,))
    return float(row["expires_at"]) if row else 0.0


async def purchase_vip_from_wallet(uid, months, price):
    """Deduct the VIP price and extend the VIP period in one transaction."""
    try:
        await db.execute("BEGIN IMMEDIATE")
        balance_row = await one("SELECT balance FROM wallets WHERE user_id=?", (uid,))
        balance = int(balance_row["balance"]) if balance_row else 0
        if balance < price:
            await db.rollback()
            return False, balance, 0.0

        expiry_row = await one("SELECT expires_at FROM vip_members WHERE user_id=?", (uid,))
        now = time.time()
        old_expiry = float(expiry_row["expires_at"]) if expiry_row else 0.0
        expiry = max(now, old_expiry) + months * 30 * 86400

        cur = await db.execute(
            "UPDATE wallets SET balance=balance-? WHERE user_id=? AND balance>=?",
            (price, uid, price))
        if cur.rowcount != 1:
            await db.rollback()
            return False, balance, 0.0
        await db.execute(
            "INSERT INTO vip_members(user_id,expires_at) VALUES(?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at",
            (uid, expiry))
        await db.commit()
        return True, balance - price, expiry
    except Exception:
        await db.rollback()
        logging.exception("Wallet VIP purchase failed for user %s", uid)
        return False, await wallet_balance(uid), 0.0


@r_menu.message(F.text == B_RANDOM_USER)
async def random_anime_menu(m: Message, state: FSMContext):
    await state.clear()
    row = await one("SELECT id FROM anime ORDER BY RANDOM() LIMIT 1")
    if not row:
        return await m.answer("Hozircha bazada anime yo'q.")
    await send_anime(m.chat.id, int(row["id"]), m.from_user.id)


@r_menu.message(F.text == B_VIP)
async def vip_menu_button(m: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardBuilder()
    kb.button(text="💎 VIP tariflari", callback_data="vip:buy")
    kb.adjust(1)
    channels = await fetch("SELECT title,link FROM channels WHERE kind='vip'")
    channel_text = "\n".join(f"• {e(ch['title'])}: {e(ch['link'] or 'havola yo‘q')}" for ch in channels)
    await m.answer("💎 <b>VIP bo'limi</b>\n" + (channel_text + "\n\n" if channel_text else "") +
                   "VIP tariflarini ko'rish uchun tugmani bosing.", reply_markup=kb.as_markup())


@r_menu.message(F.text.in_({B_PROFILE, B_PROFILE_SPONSOR}))
async def profile_menu(m: Message, state: FSMContext):
    await state.clear()
    uid = m.from_user.id
    favs = int(await scalar("SELECT COUNT(*) FROM favorites WHERE user_id=?", (uid,)) or 0)
    balance = await wallet_balance(uid)
    expiry = await vip_expiry(uid)
    vip_text = (datetime.fromtimestamp(expiry, TZ).strftime("%d.%m.%Y %H:%M")
                if expiry > time.time() else "Faol emas")
    kb = InlineKeyboardBuilder()
    kb.button(text="💎 VIP tariflari", callback_data="vip:buy")
    kb.button(text="💰 Hisobni to'ldirish", callback_data="wallet:topup")
    kb.adjust(1)
    await m.answer(
        f"👤 <b>Profil</b>\n━━━━━━━━━━━━━━\n🆔 ID: <code>{uid}</code>\n"
        f"⭐ Sevimli animelar: <b>{favs}</b> ta\n"
        f"💰 Balans: <b>{balance:,}</b> so'm\n"
        f"💎 VIP: <b>{e(vip_text)}</b>\n"
        f"🤝 Homiy: <b>@{e((await get_setting('sponsor_username', '')).strip().lstrip('@') or 'Belgilanmagan')}</b>",
        reply_markup=kb.as_markup())


def vip_tariffs_kb():
    b = InlineKeyboardBuilder()
    for months in (1, 3, 6, 12):
        b.button(text=f"{months} oy", callback_data=f"vipmonths:{months}")
    b.adjust(2)
    return b.as_markup()


def vip_payment_method_kb():
    b = InlineKeyboardBuilder()
    b.button(text="💰 Hisobdan olish", callback_data="vipmethod:wallet")
    b.button(text="💳 To'lov qilish", callback_data="vipmethod:card")
    b.adjust(1)
    return b.as_markup()


async def vip_channels_missing(uid):
    missing = []
    for channel in await fetch("SELECT * FROM channels WHERE kind='vip'"):
        try:
            member = await bot.get_chat_member(channel["chat_id"], uid)
            if member.status in ("left", "kicked"):
                missing.append(channel)
        except Exception:
            missing.append(channel)
    return missing


def vip_channels_kb(channels):
    b = InlineKeyboardBuilder()
    for channel in channels:
        if channel["link"]:
            b.row(InlineKeyboardButton(text=f"📢 {channel['title']}", url=channel["link"]))
    b.row(InlineKeyboardButton(text="✅ Tekshirish", callback_data="vip_check"))
    return b.as_markup()


@r_user.callback_query(F.data == "wallet:topup")
async def wallet_topup_start(c: CallbackQuery, state: FSMContext):
    card = (await get_setting("payment_card", "")).strip()
    if not card:
        return await c.answer("Admin hali to'lov kartasini sozlamagan.", show_alert=True)
    await state.set_state(PaymentReceipt.amount)
    await c.answer()
    await c.message.answer("💰 Hisobingizga qancha pul kiritmoqchisiz? Summani so'mda yuboring:",
                           reply_markup=cancel_kb())


@r_user.message(PaymentReceipt.amount, F.text)
async def wallet_topup_amount(m: Message, state: FSMContext):
    raw = m.text.replace(" ", "").replace(",", "")
    if not raw.isdigit() or int(raw) < 1000:
        return await m.answer("Summani kamida 1 000 so'm qilib, faqat raqamda yuboring:")
    card = (await get_setting("payment_card", "")).strip()
    if not card:
        await state.clear()
        return await m.answer("To'lov kartasi hali sozlanmagan.")
    await state.update_data(pay_amount=int(raw), pay_months=0)
    await state.set_state(PaymentReceipt.receipt)
    await m.answer(
        f"💳 <b>To'lov ma'lumotlari</b>\nSumma: <b>{int(raw):,} so'm</b>\n"
        f"Karta: <code>{e(card)}</code>\n\nTo'lovdan keyin chek rasmini yoki PDF yuboring.",
        reply_markup=cancel_kb())


@r_user.callback_query(F.data == "vip:buy")
async def buy_vip(c: CallbackQuery, state: FSMContext):
    monthly_price = max(0, int(await get_setting("vip_price", "10000") or "10000"))
    if monthly_price <= 0:
        return await c.answer("VIP hozircha sotuvda emas.", show_alert=True)
    await state.clear()
    await c.answer()
    await c.message.answer(
        f"💎 <b>VIP tariflari</b>\n1 oy: <b>{monthly_price:,} so'm</b>\n"
        f"3 oy: <b>{monthly_price*3:,} so'm</b>\n"
        f"6 oy: <b>{monthly_price*6:,} so'm</b>\n"
        f"12 oy: <b>{monthly_price*12:,} so'm</b>\n\nKerakli tarifni tanlang:",
        reply_markup=vip_tariffs_kb())


@r_user.callback_query(F.data == "vip_check")
async def vip_check(c: CallbackQuery, state: FSMContext):
    missing = await vip_channels_missing(c.from_user.id)
    if missing:
        kb = vip_channels_kb(missing)
        await c.answer("Hali VIP kanallarga obuna bo'lmagansiz!", show_alert=True)
        await c.message.answer(
            "❗️ VIP tarifini olish uchun quyidagi kanallarga obuna bo'ling:",
            reply_markup=kb)
        return
    await c.answer("Obuna tasdiqlandi!")
    await c.message.answer("💎 VIP tarifini tanlang:", reply_markup=vip_tariffs_kb())


@r_user.callback_query(F.data.startswith("vipmonths:"))
async def vip_month_choice(c: CallbackQuery, state: FSMContext):
    months = int(c.data.split(":")[1])
    if months not in (1, 3, 6, 12):
        return await c.answer("Tarif topilmadi.", show_alert=True)
    price = max(0, int(await get_setting("vip_price", "10000") or "10000")) * months
    if price <= 0:
        return await c.answer("Admin hali VIP narxini sozlamagan.", show_alert=True)

    await state.update_data(pay_months=months, pay_amount=price)
    await state.set_state(VipPurchase.method)
    await c.answer()
    await c.message.answer(
        f"💎 Tanlangan tarif: <b>{months} oy</b>\nNarxi: <b>{price:,} so'm</b>\n\n"
        "To'lov usulini tanlang:",
        reply_markup=vip_payment_method_kb())


@r_user.callback_query(VipPurchase.method, F.data.startswith("vipmethod:"))
async def vip_payment_method(c: CallbackQuery, state: FSMContext):
    method = c.data.split(":")[1]
    data = await state.get_data()
    months, price = int(data.get("pay_months", 0)), int(data.get("pay_amount", 0))
    if months not in (1, 3, 6, 12) or price <= 0:
        await state.clear()
        return await c.answer("VIP xarid ma'lumoti topilmadi. Qaytadan boshlang.", show_alert=True)

    if method == "wallet":
        purchased, balance, expiry = await purchase_vip_from_wallet(c.from_user.id, months, price)
        if not purchased:
            return await c.answer(
                f"Balansingizda {balance:,} so'm bor, VIP uchun {price:,} so'm kerak.",
                show_alert=True)
        await state.clear()
        await c.answer("VIP hisobingizdan to'landi.", show_alert=True)
        await c.message.answer(
            f"✅ <b>VIP faollashtirildi</b>\nTarif: <b>{months} oy</b>\n"
            f"To'lov: <b>{price:,} so'm</b>\nQolgan balans: <b>{balance:,} so'm</b>\n"
            f"Amal qilish muddati: <b>{datetime.fromtimestamp(expiry, TZ).strftime('%d.%m.%Y %H:%M')}</b>")
        return

    if method != "card":
        return await c.answer("To'lov usuli topilmadi.", show_alert=True)
    card = (await get_setting("payment_card", "")).strip()
    if not card:
        return await c.answer("Admin hali to'lov kartasini sozlamagan.", show_alert=True)
    await state.set_state(PaymentReceipt.receipt)
    await c.answer()
    await c.message.answer(
        f"💳 <b>To'lov ma'lumotlari</b>\nTarif: <b>{months} oy</b>\n"
        f"Summa: <b>{price:,} so'm</b>\nKarta: <code>{e(card)}</code>\n\n"
        "To'lovni amalga oshirgach, chek rasmini yoki PDF hujjatini shu chatga yuboring. "
        "Chek admin tekshiruviga yuboriladi.", reply_markup=cancel_kb())


@r_user.message(PaymentReceipt.receipt, F.photo | F.document)
async def payment_receipt(m: Message, state: FSMContext):
    data = await state.get_data()
    if not data.get("pay_amount"):
        await state.clear()
        return await m.answer("To'lov so'rovi topilmadi. VIP menyusidan qayta boshlang.")
    if m.document and not ((m.document.mime_type or "").startswith("image/") or
                           m.document.mime_type == "application/pdf"):
        return await m.answer("Chekni rasm yoki PDF ko'rinishida yuboring.")
    fid = m.photo[-1].file_id if m.photo else m.document.file_id
    ftype = "photo" if m.photo else "document"
    pid = await run(
        "INSERT INTO payments(user_id,amount,months,receipt_file_id,receipt_type,status,created) "
        "VALUES(?,?,?,?,?,'pending',?)",
        (m.from_user.id, int(data["pay_amount"]), int(data["pay_months"]), fid, ftype, time.time()))
    await state.clear()
    await m.answer(f"✅ Chek #{pid} adminga yuborildi. Holat: <b>Jarayonda</b>. "
                   "Admin tekshirganidan so'ng hisobingiz to'ldiriladi yoki VIP yoqiladi.")
    admins = OWNERS | {int(r["id"]) for r in await fetch("SELECT id FROM admins")}
    for admin_id in admins:
        try:
            caption_text = (f"🧾 <b>Yangi to'lov #{pid}</b>\n"
                f"Foydalanuvchi: <code>{m.from_user.id}</code>\n"
                f"Summa: <b>{int(data['pay_amount']):,} so'm</b>\n"
                f"VIP muddati: {data['pay_months']} oy\nHolat: ⏳ Jarayonda")
            review_kb = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🧾 To'lovni ko'rib chiqish",
                                     callback_data=f"payopen:{pid}")]])
            if ftype == "photo":
                await bot.send_photo(admin_id, fid, caption=caption_text, reply_markup=review_kb)
            else:
                await bot.send_document(admin_id, fid, caption=caption_text, reply_markup=review_kb)
        except Exception:
            logging.warning("Payment notification failed for admin %s", admin_id)


@r_user.message(PaymentReceipt.receipt)
async def payment_receipt_invalid(m: Message):
    await m.answer("Chekni rasm yoki PDF hujjat qilib yuboring.")


@r_menu.message(F.text == B_SPONSOR)
async def sponsor_menu(m: Message, state: FSMContext):
    await state.clear()
    username = (await get_setting("sponsor_username", "")).strip().lstrip("@")
    if not username:
        return await m.answer("🤝 Hozircha homiy belgilanmagan.")
    await m.answer(f"🤝 <b>Homiyimiz:</b> @{e(username)}")


async def payments_view():
    rows = await fetch("SELECT * FROM payments ORDER BY "
                       "CASE status WHEN 'pending' THEN 0 ELSE 1 END, created DESC LIMIT 40")
    b = InlineKeyboardBuilder()
    for row in rows:
        status = "⏳ Jarayonda" if row["status"] == "pending" else (
            "✅ Tugallangan" if row["status"] == "completed" else "❌ Rad etilgan")
        b.row(InlineKeyboardButton(
            text=f"{status} • #{row['id']} • {row['amount']:,} so'm",
            callback_data=f"payopen:{row['id']}"))
    pending = sum(1 for row in rows if row["status"] == "pending")
    completed = sum(1 for row in rows if row["status"] == "completed")
    return (f"🧾 <b>To'lovlar</b>\n⏳ Jarayonda: <b>{pending}</b> | "
            f"✅ Tugallangan: <b>{completed}</b>\n\n" +
            ("Ro'yxatdan to'lovni tanlang." if rows else "Hozircha to'lovlar yo'q.")), b.as_markup()


@r_menu.message(F.text == A_PAYMENTS, IsAdmin())
async def admin_payments(m: Message, state: FSMContext):
    await state.clear()
    txt, kb = await payments_view()
    await m.answer(txt, reply_markup=kb)


@r_admin.callback_query(F.data.startswith("payopen:"))
async def payment_open(c: CallbackQuery):
    pid = int(c.data.split(":")[1])
    row = await one("SELECT * FROM payments WHERE id=?", (pid,))
    if not row:
        return await c.answer("To'lov topilmadi.", show_alert=True)
    if row["receipt_type"] == "photo":
        await bot.send_photo(c.message.chat.id, row["receipt_file_id"])
    else:
        await bot.send_document(c.message.chat.id, row["receipt_file_id"])
    b = InlineKeyboardBuilder()
    if row["status"] == "pending":
        b.button(text="💰 Hisobni to'ldirish", callback_data=f"payapprove:{pid}:wallet")
        if int(row["months"]) > 0:
            b.button(text="💎 VIP berish", callback_data=f"payapprove:{pid}:vip")
        b.button(text="❌ Rad etish", callback_data=f"payreject:{pid}")
        b.adjust(1)
    status_label = {"pending": "⏳ Jarayonda", "completed": "✅ Tugallangan",
                    "rejected": "❌ Rad etilgan"}.get(row["status"], row["status"])
    await c.answer()
    await c.message.answer(
        f"🧾 <b>To'lov #{pid}</b>\nFoydalanuvchi: <code>{row['user_id']}</code>\n"
        f"Summa: <b>{row['amount']:,} so'm</b>\nVIP tarifi: {row['months']} oy\n"
        f"Holat: <b>{status_label}</b>\n"
        + ("Chekni tekshirib, amalni tanlang:" if row["status"] == "pending"
           else f"Qaror: <b>{e(row['decision'])}</b>"),
        reply_markup=b.as_markup() if row["status"] == "pending" else None)


@r_admin.callback_query(F.data.startswith("payapprove:"))
async def payment_approve(c: CallbackQuery):
    _, raw_id, decision = c.data.split(":")
    pid = int(raw_id)
    row = await one("SELECT * FROM payments WHERE id=?", (pid,))
    if not row or row["status"] != "pending":
        return await c.answer("Bu to'lov allaqachon ko'rib chiqilgan.", show_alert=True)
    uid, amount = int(row["user_id"]), int(row["amount"])
    if decision not in ("wallet", "vip") or (decision == "vip" and int(row["months"]) <= 0):
        return await c.answer("Bu to'lov uchun bunday amal mumkin emas.", show_alert=True)
    try:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "UPDATE payments SET status='completed',decision=?,decided=? "
            "WHERE id=? AND status='pending'", (decision, time.time(), pid))
        if cur.rowcount != 1:
            await db.rollback()
            return await c.answer("To'lov boshqa admin tomonidan ko'rib chiqilgan.", show_alert=True)
        if decision == "wallet":
            await db.execute(
                "INSERT INTO wallets(user_id,balance) VALUES(?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance",
                (uid, amount))
            notice = f"💰 Hisobingiz {amount:,} so'mga to'ldirildi."
        else:
            now = time.time()
            expiry_row = await one("SELECT expires_at FROM vip_members WHERE user_id=?", (uid,))
            old_expiry = float(expiry_row["expires_at"]) if expiry_row else 0.0
            expiry = max(now, old_expiry) + int(row["months"]) * 30 * 86400
            await db.execute(
                "INSERT INTO vip_members(user_id,expires_at) VALUES(?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET expires_at=excluded.expires_at", (uid, expiry))
            notice = (f"💎 VIP faollashtirildi: {row['months']} oy. "
                      f"Amal qilish muddati: {datetime.fromtimestamp(expiry, TZ).strftime('%d.%m.%Y %H:%M')}")
        await db.commit()
    except Exception:
        await db.rollback()
        logging.exception("Payment approval failed: %s", pid)
        return await c.answer("To'lovni tasdiqlashda xatolik yuz berdi.", show_alert=True)
    try:
        await bot.send_message(uid, "✅ To'lovingiz tasdiqlandi.\n" + notice)
    except Exception:
        pass
    await c.answer("To'lov tasdiqlandi.")
    await c.message.edit_text(f"✅ To'lov #{pid} tugallandi. Amal: {decision}.")


@r_admin.callback_query(F.data.startswith("payreject:"))
async def payment_reject(c: CallbackQuery):
    pid = int(c.data.split(":")[1])
    row = await one("SELECT * FROM payments WHERE id=?", (pid,))
    if not row or row["status"] != "pending":
        return await c.answer("Bu to'lov allaqachon ko'rib chiqilgan.", show_alert=True)
    await run("UPDATE payments SET status='rejected',decision='rejected',decided=? WHERE id=?",
              (time.time(), pid))
    try:
        await bot.send_message(row["user_id"], f"❌ To'lov #{pid} rad etildi. Chekni tekshirib qayta yuboring.")
    except Exception:
        pass
    await c.answer("To'lov rad etildi.")
    await c.message.edit_text(f"❌ To'lov #{pid} rad etildi.")


@r_menu.message(F.text == A_SETTINGS, IsAdmin())
async def admin_settings_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("⚙️ <b>Bot sozlamalari</b>\nKerakli bo'limni tanlang:",
                   reply_markup=admin_settings_kb())


@r_menu.message(F.text == A_SPONSOR_SET, IsAdmin())
async def sponsor_set_start(m: Message, state: FSMContext):
    await state.set_state(SponsorSet.wait)
    current = await get_setting("sponsor_username", "")
    await m.answer(f"Homiy Telegram username'ini yuboring (masalan: @username).\n"
                   f"Joriy: {e(current) or 'Belgilanmagan'}", reply_markup=cancel_kb())


@r_admin.message(SponsorSet.wait, F.text)
async def sponsor_set_save(m: Message, state: FSMContext):
    value = m.text.strip().replace("https://t.me/", "").replace("http://t.me/", "").strip("@/")
    if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", value):
        return await m.answer("Username noto'g'ri. Masalan: @my_channel")
    await set_setting("sponsor_username", value)
    await state.clear()
    await m.answer(f"✅ Homiy yangilandi: @{e(value)}", reply_markup=admin_settings_kb())


@r_menu.message(F.text == A_VIP_PRICE, IsAdmin())
async def vip_price_start(m: Message, state: FSMContext):
    await state.set_state(VipPriceSet.wait)
    current = await get_setting("vip_price", "10000")
    await m.answer(f"VIP 1 oylik narxini so'mda yuboring. Joriy narx: {e(current)}",
                   reply_markup=cancel_kb())


@r_admin.message(VipPriceSet.wait, F.text)
async def vip_price_save(m: Message, state: FSMContext):
    raw = m.text.replace(" ", "").replace(",", "")
    if not raw.isdigit():
        return await m.answer("Faqat 0 yoki undan katta butun son yuboring.")
    await set_setting("vip_price", int(raw))
    await state.clear()
    await m.answer(f"✅ VIP narxi {int(raw):,} so'm qilib belgilandi.",
                   reply_markup=admin_settings_kb())


@r_menu.message(F.text == A_CARD, IsAdmin())
async def card_set_start(m: Message, state: FSMContext):
    await state.set_state(CardSet.wait)
    current = await get_setting("payment_card", "")
    await m.answer("💳 Karta ma'lumotini yuboring (karta raqami va karta egasi).\n"
                   f"Joriy: {e(current) or 'Kiritilmagan'}", reply_markup=cancel_kb())


@r_admin.message(CardSet.wait, F.text)
async def card_set_save(m: Message, state: FSMContext):
    value = m.text.strip()
    if len(value) < 5:
        return await m.answer("Karta ma'lumoti juda qisqa. Qayta yuboring:")
    await set_setting("payment_card", value)
    await state.clear()
    await m.answer("✅ To'lov kartasi saqlandi.", reply_markup=admin_settings_kb())


@r_menu.message(F.text == A_CREDIT, IsAdmin())
async def wallet_credit_start(m: Message, state: FSMContext):
    await state.set_state(WalletCredit.user_id)
    await m.answer("Balans to'ldiriladigan foydalanuvchining Telegram ID raqamini yuboring:",
                   reply_markup=cancel_kb())


@r_admin.message(WalletCredit.user_id, F.text)
async def wallet_credit_user(m: Message, state: FSMContext):
    if not m.text.isdigit():
        return await m.answer("ID faqat raqamlardan iborat bo'lishi kerak.")
    await state.update_data(target_uid=int(m.text))
    await state.set_state(WalletCredit.amount)
    await m.answer("Qo'shiladigan summani so'mda yuboring:")


@r_admin.message(WalletCredit.amount, F.text)
async def wallet_credit_amount(m: Message, state: FSMContext):
    raw = m.text.replace(" ", "").replace(",", "")
    if not raw.isdigit() or int(raw) <= 0:
        return await m.answer("Summa 0 dan katta butun son bo'lishi kerak.")
    data = await state.get_data()
    uid, amount = int(data["target_uid"]), int(raw)
    await run("INSERT INTO wallets(user_id,balance) VALUES(?,?) "
              "ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance",
              (uid, amount))
    await state.clear()
    await m.answer(f"✅ <code>{uid}</code> foydalanuvchi balansiga {amount:,} so'm qo'shildi.",
                   reply_markup=admin_settings_kb())
    try:
        await bot.send_message(uid, f"💰 Hisobingizga {amount:,} so'm qo'shildi.")
    except Exception:
        pass


@r_menu.message(F.text.in_({B_ADMIN}), IsAdmin())
async def b_admin(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>\n━━━━━━━━━━━━━━\nBo'limni tanlang 👇", reply_markup=admin_kb())


@r_menu.message(F.text == A_PANEL, IsAdmin())
async def a_panel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>\n━━━━━━━━━━━━━━\nBo'limni tanlang 👇", reply_markup=admin_kb())


@r_menu.message(F.text == A_ANIME, IsAdmin())
async def a_anime_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🎬 Anime bo'limi", reply_markup=admin_anime_kb())


@r_menu.message(F.text == A_POSTS, IsAdmin())
async def a_posts_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📮 Postlar bo'limi", reply_markup=admin_posts_kb())


@r_menu.message(F.text == A_ADD, IsAdmin())
async def a_add(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(AddAnime.title)
    await m.answer("🎬 Anime nomini yuboring:", reply_markup=cancel_kb())


@r_menu.message(F.text == A_EP, IsAdmin())
async def a_ep(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(AddEp.anime)
    await m.answer("🆔 Qism qo'shiladigan anime kodini yuboring:", reply_markup=cancel_kb())


@r_menu.message(F.text == A_EDIT, IsAdmin())
async def a_edit(m: Message, state: FSMContext):
    await state.clear(); await state.set_state(EditAnime.id)
    await m.answer("✏️ Tahrirlanadigan anime kodini yuboring:", reply_markup=cancel_kb())


@r_admin.message(EditAnime.id, F.text)
async def edit_id(m: Message, state: FSMContext):
    if not m.text.isdigit() or not await one("SELECT 1 FROM anime WHERE id=?", (int(m.text),)):
        return await m.answer("Anime kodi topilmadi. Qayta yuboring:")
    await state.update_data(aid=int(m.text)); await state.set_state(EditAnime.field)
    b=InlineKeyboardBuilder()
    for key,label in [("title","Nomi"),("description","Tavsif"),("genre","Janr"),("year","Yil"),("language","Til")]:
        b.button(text=label,callback_data=f"editfield:{key}")
    b.adjust(2)
    await m.answer("Qaysi ma'lumotni o'zgartiramiz?",reply_markup=b.as_markup())


@r_admin.callback_query(EditAnime.field, F.data.startswith("editfield:"))
async def edit_field(c: CallbackQuery,state:FSMContext):
    await state.update_data(field=c.data.split(":",1)[1]); await state.set_state(EditAnime.value)
    await c.answer(); await c.message.answer("Yangi qiymatni yuboring:",reply_markup=cancel_kb())


@r_admin.message(EditAnime.value, F.text)
async def edit_value(m:Message,state:FSMContext):
    d=await state.get_data(); field=d["field"]
    if field not in {"title","description","genre","year","language"}:
        return await state.clear()
    await run(f"UPDATE anime SET {field}=? WHERE id=?",(m.text.strip(),d["aid"]))
    await state.clear(); await m.answer("✅ Anime ma'lumoti yangilandi.",reply_markup=admin_anime_kb())


@r_menu.message(F.text == A_DEL, IsAdmin())
async def a_del(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(DelAnime.id)
    await m.answer("🗑 O'chiriladigan anime kodini yuboring:", reply_markup=cancel_kb())


async def channels_view(kind):
    rows = await fetch("SELECT * FROM channels WHERE kind=?", (kind,))
    title = {"force": "📢 Majburiy kanallar", "post": "📣 Post kanallar", "vip": "💎 VIP majburiy kanallar"}.get(kind, "📢 Kanallar")
    b = InlineKeyboardBuilder()
    for c in rows:
        b.row(InlineKeyboardButton(text=f"❌ {c['title']}", callback_data=f"chdel:{kind}:{c['chat_id']}"))
    b.row(InlineKeyboardButton(text="➕ Kanal qo'shish", callback_data=f"chadd:{kind}"))
    txt = f"<b>{title}</b>\n\n" + ("\n".join(f"• {e(c['title'])}" for c in rows) or "Hozircha yo'q.")
    return txt, b.as_markup()


@r_menu.message(F.text == A_CHANNELS, IsAdmin())
async def admin_channels_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📡 <b>Kanallar</b>", reply_markup=admin_channels_kb())


@r_menu.message(F.text == A_TOOLS, IsAdmin())
async def admin_tools_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🧰 <b>Boshqa sozlamalar</b>", reply_markup=admin_tools_kb())


@r_menu.message(F.text.in_({A_FORCE, A_POSTCH, A_VIPCH}), IsAdmin())
async def a_channels(m: Message, state: FSMContext):
    await state.clear()
    kind = "force" if m.text == A_FORCE else ("post" if m.text == A_POSTCH else "vip")
    t, kb = await channels_view(kind)
    await m.answer(t, reply_markup=kb)


@r_menu.message(F.text == A_POST, IsAdmin())
async def a_post(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(PostNow.anime)
    await m.answer("📤 Post kanallarga yuboriladigan anime kodini yuboring:", reply_markup=cancel_kb())


async def sch_view():
    rows = await fetch("SELECT s.*, a.title FROM schedules s LEFT JOIN anime a ON a.id=s.anime_id "
                       "ORDER BY next_run")
    b = InlineKeyboardBuilder()
    lines = []
    for s in rows:
        lines.append(f"#{s['id']} • {e(s['title'])}\n   🕒 {fmt_ts(s['next_run'])} • {interval_label(s['interval_min'])}")
        b.row(InlineKeyboardButton(text=f"❌ #{s['id']} o'chirish", callback_data=f"schdel:{s['id']}"))
    b.row(InlineKeyboardButton(text="➕ Yangi reja", callback_data="schadd"))
    return "📅 <b>Rejalashtirilgan postlar</b>\n\n" + ("\n\n".join(lines) or "Hozircha yo'q."), b.as_markup()


@r_menu.message(F.text == A_SCH, IsAdmin())
async def a_sch(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await sch_view()
    await m.answer(t, reply_markup=kb)


@r_menu.message(F.text == A_RANDOM, IsAdmin())
async def random_menu(m: Message, state: FSMContext):
    await state.clear()
    b = InlineKeyboardBuilder()
    for count in (4, 8, 12, 16, 20):
        b.button(text=f"Kuniga {count} ta anime", callback_data=f"randomset:{count}")
    b.button(text="O'chirish", callback_data="randomset:0")
    b.adjust(2, 2, 1)
    cfg = await one("SELECT count FROM random_config WHERE id=1")
    current = cfg["count"] if cfg else 0
    await m.answer(
        f"🎲 <b>Kunlik tasodifiy post</b>\nHozirgi sozlama: <b>{current} ta/kun</b>.\n"
        "Har bir post uchun vaqt alohida va tasodifiy tanlanadi.",
        reply_markup=b.as_markup())


@r_admin.callback_query(F.data.startswith("randomset:"))
async def random_set(c: CallbackQuery):
    count = int(c.data.split(":")[1])
    if count not in (0, 4, 8, 12, 16, 20):
        return await c.answer("Noto'g'ri tanlov", show_alert=True)
    # Faqat avtomatik tasodifiy rejalarni yangilaymiz; admin qo'shgan oddiy rejalar saqlanadi.
    await run("DELETE FROM schedules WHERE source='random'", ())
    if count == 0:
        await run("DELETE FROM random_config WHERE id=1")
        await c.answer("Kunlik avtomatik post o'chirildi", show_alert=True)
    else:
        await run(
            "INSERT INTO random_config(id,count,last_date) VALUES(1,?,'') "
            "ON CONFLICT(id) DO UPDATE SET count=excluded.count,last_date=''",
            (count,))
        await c.answer(f"Kuniga {count} ta post yoqildi. Vaqtlar tasodifiy belgilanadi.", show_alert=True)


async def generate_daily_random():
    cfg = await one("SELECT * FROM random_config WHERE id=1")
    if not cfg:
        return
    now_dt = datetime.now(TZ)
    today = now_dt.strftime("%Y-%m-%d")
    if cfg["last_date"] == today:
        return
    ids = [r[0] for r in await fetch("SELECT id FROM anime ORDER BY id")]
    if not ids:
        return

    count = int(cfg["count"])
    # Agar tanlangan son animelar sonidan ko'p bo'lsa, ro'yxat yangi aralashtirilgan
    # sikllar bilan to'ldiriladi; imkon qadar ketma-ket bir xil anime tushmaydi.
    if count <= len(ids):
        chosen = random.sample(ids, count)
    else:
        chosen = []
        while len(chosen) < count:
            pool = ids[:]
            random.shuffle(pool)
            if len(pool) > 1 and chosen and pool[0] == chosen[-1]:
                pool[0], pool[1] = pool[1], pool[0]
            chosen.extend(pool[:count - len(chosen)])

    day_start = now_dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    # 09:00 dan 22:59 gacha. Hozirgi vaqtdan kamida 2 daqiqa keyin boshlanadi.
    start_minute = max(9 * 60, int((time.time() - day_start) // 60) + 2)
    end_minute = 23 * 60
    available = list(range(start_minute, end_minute))
    # Bugun qolgan vaqt tanlangan postlar soniga yetmasa, ertangi siklni kutamiz.
    if len(available) < count:
        return
    minutes = sorted(random.sample(available, count))
    for aid, minute in zip(chosen, minutes):
        ts = day_start + minute * 60
        await run(
            "INSERT INTO schedules(anime_id,next_run,interval_min,source) VALUES(?,?,0,'random')",
            (aid, ts))
    await run("UPDATE random_config SET last_date=? WHERE id=1", (today,))


@r_menu.message(F.text == A_STICK, IsAdmin())
async def a_stick(m: Message, state: FSMContext):
    await state.clear()
    n = await scalar("SELECT COUNT(*) FROM stickers")
    b = InlineKeyboardBuilder()
    b.button(text="➕ Stiker qo'shish", callback_data="stadd")
    b.button(text="🧹 Hammasini tozalash", callback_data="stclear")
    b.adjust(1)
    await m.answer(f"🎭 Stikerlar soni: <b>{n}</b>\nBot start va anime ochilganda tasodifiy stiker yuboradi.",
                   reply_markup=b.as_markup())


@r_menu.message(F.text == A_CAST, IsAdmin())
async def a_cast(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Cast.msg)
    await m.answer("📨 Yuboriladigan xabarni yuboring (matn/rasm/video):",
                   reply_markup=cancel_kb())


async def admins_view():
    rows = await fetch("SELECT id FROM admins")
    b = InlineKeyboardBuilder()
    for r in rows:
        b.row(InlineKeyboardButton(text=f"❌ {r['id']}", callback_data=f"admdel:{r['id']}"))
    b.row(InlineKeyboardButton(text="➕ Admin tayinlash", callback_data="admadd"))
    txt = ("👮 <b>Adminlar</b>\n\n👑 Egalar: " + ", ".join(f"<code>{o}</code>" for o in OWNERS) +
           "\n\n" + ("\n".join(f"• <code>{r['id']}</code>" for r in rows) or "Qo'shimcha adminlar yo'q."))
    return txt, b.as_markup()


@r_menu.message(F.text == A_ADMINS, IsAdmin())
async def a_admins(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await admins_view()
    await m.answer(t, reply_markup=kb)


@r_menu.message(F.text == A_BACKUP, IsAdmin())
async def make_backup(m:Message):
    await db.commit()
    # SQLite backup API produces a consistent snapshot, even while bot is running.
    target = sqlite3.connect(":memory:")
    await db.backup(target)
    raw = target.serialize(); target.close()
    await m.answer_document(BufferedInputFile(raw, filename=f"anime_backup_{datetime.now(TZ).strftime('%Y%m%d_%H%M%S')}.db"),
                            caption="📦 Ma'lumotlar bazasi backup nusxasi")


@r_menu.message(F.text == A_RESTORE, IsAdmin())
async def ask_restore(m:Message,state:FSMContext):
    await state.clear(); await state.set_state(Restore.wait)
    await m.answer("♻️ Backup .db faylini yuboring. Hozirgi baza uning bilan almashtiriladi!",reply_markup=cancel_kb())


@r_menu.message(F.text == A_STATS, IsAdmin())
async def a_stats(m: Message, state: FSMContext):
    await state.clear()
    now = time.time()
    midnight = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    top = await fetch("SELECT id,title,views FROM anime ORDER BY views DESC LIMIT 5")
    txt = (
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{await scalar('SELECT COUNT(*) FROM users')}</b>\n"
        f"🆕 Bugun qo'shilgan: <b>{await scalar('SELECT COUNT(*) FROM users WHERE joined>=?', (midnight,))}</b>\n"
        f"🟢 24 soatda faol: <b>{await scalar('SELECT COUNT(*) FROM users WHERE last_seen>=?', (now-86400,))}</b>\n\n"
        f"🎬 Animelar: <b>{await scalar('SELECT COUNT(*) FROM anime')}</b>\n"
        f"🎞 Qismlar: <b>{await scalar('SELECT COUNT(*) FROM episodes')}</b>\n"
        f"👁 Jami ko'rishlar: <b>{await scalar('SELECT SUM(views) FROM anime')}</b>\n"
        f"⭐ Sevimlilar: <b>{await scalar('SELECT COUNT(*) FROM favorites')}</b>\n\n"
        f"📢 Majburiy kanallar: <b>{await scalar('SELECT COUNT(*) FROM channels WHERE kind=?', ('force',))}</b>\n"
        f"📣 Post kanallar: <b>{await scalar('SELECT COUNT(*) FROM channels WHERE kind=?', ('post',))}</b>\n"
        f"📅 Rejalar: <b>{await scalar('SELECT COUNT(*) FROM schedules')}</b>\n"
        f"👮 Adminlar: <b>{len(OWNERS) + await scalar('SELECT COUNT(*) FROM admins')}</b>\n"
    )
    if top:
        txt += "\n🔥 <b>Top animelar:</b>\n" + "\n".join(
            f"{i}. {e(t['title'])} — {t['views']} 👁" for i, t in enumerate(top, 1))
    await m.answer(txt)


# ───────────────────────── Admin: anime qo'shish ─────────────────────────
@r_admin.message(AddAnime.title, F.text)
async def aa_title(m: Message, state: FSMContext):
    await state.update_data(title=m.text)
    await state.set_state(AddAnime.desc)
    await m.answer(desc_prompt(), reply_markup=desc_kb())


@r_admin.message(AddAnime.desc, F.text)
async def aa_desc(m: Message, state: FSMContext):
    await state.update_data(desc="" if m.text == "-" else m.text)
    await state.set_state(AddAnime.genre)
    await m.answer("🎭 Janrni yuboring (masalan: Action, Drama) yoki «-»:")


@r_admin.message(AddAnime.genre, F.text)
async def aa_genre(m: Message, state: FSMContext):
    await state.update_data(genre="" if m.text == "-" else m.text)
    await state.set_state(AddAnime.year)
    await m.answer("📅 Chiqqan yilini yuboring, «????» tugmasini bosing yoki «-» yuboring:", reply_markup=year_kb())


async def _save_anime(m: Message, state: FSMContext, poster):
    d = await state.get_data()
    aid = await run("INSERT INTO anime(title,description,genre,poster,created,year,language) VALUES(?,?,?,?,?,?,?)",
                    (d["title"], d["desc"], d["genre"], poster, time.time(), d.get("year", ""), d.get("language", "")))
    await run("INSERT OR IGNORE INTO seasons(anime_id,season_number,title,created) VALUES(?,1,'',?)",
              (aid, time.time()))
    if poster:
        await run("INSERT OR IGNORE INTO media_import(anime_id,kind,season_number,number) VALUES(?,?,1,?)",
                  (aid, "poster", 0))
    await state.clear()
    b = InlineKeyboardBuilder()
    b.button(text="🎞 Qism qo'shish", callback_data=f"epstart:{aid}")
    b.button(text="📤 Kanalga yuborish", callback_data=f"postnow:{aid}")
    b.adjust(1)
    await m.answer(f"✅ Anime qo'shildi!\n🆔 Kod: <code>{aid}</code>", reply_markup=admin_anime_kb())
    await m.answer("Keyingi amal:", reply_markup=b.as_markup())


@r_admin.message(AddAnime.year, F.text)
async def aa_year(m: Message, state: FSMContext):
    await state.update_data(year="" if m.text.strip() == "-" else m.text.strip())
    await state.set_state(AddAnime.language)
    await m.answer("🌐 Anime tilini yuboring yoki tugmani bosing (o'tkazish uchun «-»):", reply_markup=lang_kb())


@r_admin.message(AddAnime.language, F.text)
async def aa_language(m: Message, state: FSMContext):
    await state.update_data(language="" if m.text.strip() == "-" else m.text.strip())
    await state.set_state(AddAnime.poster)
    await m.answer("🖼 Poster (rasm) yuboring yoki «-»:")


@r_admin.message(AddAnime.poster, F.photo)
async def aa_poster(m: Message, state: FSMContext):
    await _save_anime(m, state, m.photo[-1].file_id)


@r_admin.message(AddAnime.poster, F.text == "-")
async def aa_noposter(m: Message, state: FSMContext):
    await _save_anime(m, state, None)


def desc_prompt():
    return ("📝 Tavsifini yuboring, tayyor variantlardan birini tanlang yoki «-» yuboring:\n\n"
            + "\n\n".join(f"<b>{i}.</b> {e(t)}" for i, t in enumerate(DESC_PRESETS, 1)))


def desc_kb():
    b = InlineKeyboardBuilder()
    for i in range(len(DESC_PRESETS)):
        b.button(text=f"{i + 1}-tavsif", callback_data=f"adesc:{i}")
    b.adjust(2)
    return b.as_markup()


def year_kb():
    b = InlineKeyboardBuilder()
    b.button(text=YEAR_UNKNOWN, callback_data="ayear:unk")
    return b.as_markup()


def lang_kb():
    b = InlineKeyboardBuilder()
    b.button(text="🇺🇿 " + LANG_UZ, callback_data="alang:uz")
    return b.as_markup()


@r_admin.callback_query(AddAnime.desc, F.data.startswith("adesc:"))
async def aa_desc_pick(c: CallbackQuery, state: FSMContext):
    i = int(c.data.split(":")[1])
    if not 0 <= i < len(DESC_PRESETS):
        return await c.answer("Noto'g'ri tanlov", show_alert=True)
    await state.update_data(desc=DESC_PRESETS[i])
    await state.set_state(AddAnime.genre)
    await c.answer("✅ Tavsif tanlandi")
    await c.message.answer("🎭 Janrni yuboring (masalan: Action, Drama) yoki «-»:")


@r_admin.callback_query(AddAnime.year, F.data == "ayear:unk")
async def aa_year_unknown(c: CallbackQuery, state: FSMContext):
    await state.update_data(year=YEAR_UNKNOWN)
    await state.set_state(AddAnime.language)
    await c.answer()
    await c.message.answer("🌐 Anime tilini yuboring yoki tugmani bosing (o'tkazish uchun «-»):",
                           reply_markup=lang_kb())


@r_admin.callback_query(AddAnime.language, F.data == "alang:uz")
async def aa_lang_uz(c: CallbackQuery, state: FSMContext):
    await state.update_data(language=LANG_UZ)
    await state.set_state(AddAnime.poster)
    await c.answer()
    await c.message.answer("🖼 Poster (rasm) yuboring yoki «-»:")


# ───────────────────────── Admin: qism qo'shish ─────────────────────────
async def _season_picker(msg: Message, state: FSMContext, aid: int):
    a = await one("SELECT title FROM anime WHERE id=?", (aid,))
    if not a:
        await msg.answer("❌ Bunday kodli anime yo'q. Qayta yuboring:")
        return
    await state.update_data(aid=aid)
    await state.set_state(AddEp.season)
    await _send_season_picker(msg, aid)


async def _send_season_picker(msg: Message, aid: int):
    rows = await fetch("SELECT s.season_number,s.title,COUNT(ep.id) AS cnt FROM seasons s "
                       "LEFT JOIN episodes ep ON ep.anime_id=s.anime_id AND ep.season_number=s.season_number "
                       "WHERE s.anime_id=? GROUP BY s.season_number,s.title ORDER BY s.season_number", (aid,))
    b = InlineKeyboardBuilder()
    for r in rows:
        label = r["title"] or f"{r['season_number']}-fasl"
        b.button(text=f"{label} • {r['cnt']} qism", callback_data=f"epseason:{aid}:{r['season_number']}")
    b.button(text="➕ Fasl qo'shish", callback_data=f"seasonadd:{aid}")
    b.adjust(2)
    await msg.answer("📚 Qaysi faslga qism joylaysiz?", reply_markup=b.as_markup())


async def _start_eps(msg: Message, state: FSMContext, aid: int, season_number: int):
    a = await one("SELECT title FROM anime WHERE id=?", (aid,))
    if not a:
        await msg.answer("❌ Anime topilmadi.")
        return
    await state.update_data(aid=aid, season_number=season_number)
    await state.set_state(AddEp.files)
    await msg.answer(f"🎞 <b>{e(a['title'])}</b> • <b>{season_number}-fasl</b>\n"
                     "Qism videolarini ketma-ket yuboring. Raqam avtomatik 1 dan boshlanadi "
                     "(yoki video izohiga qism raqamini yozing).\nTugagach «✅ Tugatish» ni bosing.",
                     reply_markup=cancel_kb(done=True))


@r_admin.message(AddEp.anime, F.text)
async def ae_anime(m: Message, state: FSMContext):
    if not m.text.isdigit():
        return await m.answer("Faqat raqam yuboring:")
    await _season_picker(m, state, int(m.text))


@r_admin.callback_query(AddEp.season, F.data.startswith("epseason:"))
async def cb_epseason(c: CallbackQuery, state: FSMContext):
    _, aid, sn = c.data.split(":")
    d = await state.get_data()
    if d.get("aid") != int(aid):
        return await c.answer("Bu tanlov eskirgan. Qaytadan boshlang.", show_alert=True)
    await c.answer()
    await _start_eps(c.message, state, int(aid), int(sn))


@r_admin.callback_query(AddEp.season, F.data.startswith("seasonadd:"))
async def cb_seasonadd(c: CallbackQuery, state: FSMContext):
    aid = int(c.data.split(":")[1])
    d = await state.get_data()
    if d.get("aid") != aid:
        return await c.answer("Avval anime kodini kiriting.", show_alert=True)
    sn = int(await scalar("SELECT COALESCE(MAX(season_number),0)+1 FROM seasons WHERE anime_id=?", (aid,)))
    await run("INSERT INTO seasons(anime_id,season_number,title,created) VALUES(?,?,?,?)",
              (aid, sn, "", time.time()))
    await c.answer(f"{sn}-fasl yaratildi")
    await _send_season_picker(c.message, aid)


EP_BUF = {}  # uid -> {aid, season_number, items, last, task}


async def flush_eps(uid, chat_id):
    buf = EP_BUF.pop(uid, None)
    if not buf or not buf["items"]:
        return
    items = sorted(buf["items"], key=lambda x: x[0])
    aid, sn = buf["aid"], buf["season_number"]
    nxt = int(await scalar("SELECT COALESCE(MAX(number),0)+1 FROM episodes WHERE anime_id=? AND season_number=?",
                           (aid, sn)))
    nums = []
    for _, fid, ft, cap in items:
        num = int(cap.strip()) if cap and cap.strip().isdigit() else nxt
        nxt = num + 1
        await run("INSERT OR REPLACE INTO episodes(anime_id,season_number,number,file_id,ftype) VALUES(?,?,?,?,?)",
                  (aid, sn, num, fid, ft))
        await run("INSERT OR IGNORE INTO media_import(anime_id,kind,season_number,number) VALUES(?,?,?,?)",
                  (aid, "ep", sn, num))
        nums.append(num)
    if len(nums) == 1:
        await bot.send_message(chat_id, f"✅ {sn}-faslga {nums[0]}-qism qo'shildi.")
    else:
        await bot.send_message(chat_id, f"✅ {sn}-faslga {len(nums)} ta qism qo'shildi: {nums[0]}–{nums[-1]}")


async def _delayed_flush(uid, chat_id):
    while True:
        buf = EP_BUF.get(uid)
        if not buf or time.time() - buf["last"] >= 1.5:
            break
        await asyncio.sleep(0.5)
    await flush_eps(uid, chat_id)


@r_admin.message(AddEp.files, F.video | F.document)
async def ae_file(m: Message, state: FSMContext):
    d = await state.get_data()
    aid, sn = d["aid"], d["season_number"]
    fid, ft = (m.video.file_id, "video") if m.video else (m.document.file_id, "document")
    buf = EP_BUF.get(m.from_user.id)
    if not buf or buf["aid"] != aid or buf["season_number"] != sn:
        old = EP_BUF.get(m.from_user.id)
        if old:
            await flush_eps(m.from_user.id, m.chat.id)
        buf = EP_BUF[m.from_user.id] = {"aid": aid, "season_number": sn, "items": [], "last": 0, "task": None}
    buf["items"].append((m.message_id, fid, ft, m.caption))
    buf["last"] = time.time()
    if not buf["task"]:
        buf["task"] = asyncio.create_task(_delayed_flush(m.from_user.id, m.chat.id))


@r_admin.callback_query(F.data.startswith("epstart:"))
async def cb_epstart(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.clear()
    await _season_picker(c.message, state, int(c.data.split(":")[1]))


# ───────────────────────── Admin: o'chirish / post ─────────────────────────
@r_admin.message(DelAnime.id, F.text)
async def del_anime(m: Message, state: FSMContext):
    if not m.text.isdigit():
        return await m.answer("Faqat raqam yuboring:")
    aid = int(m.text)
    if not await one("SELECT 1 FROM anime WHERE id=?", (aid,)):
        return await m.answer("❌ Topilmadi.")
    for t in ("episodes", "seasons", "favorites", "schedules", "media_export", "media_import", "media_pending"):
        await run(f"DELETE FROM {t} WHERE anime_id=?", (aid,))
    await run("DELETE FROM anime WHERE id=?", (aid,))
    await state.clear()
    await m.answer("🗑 O'chirildi.", reply_markup=admin_anime_kb())


@r_admin.message(PostNow.anime, F.text)
async def post_now(m: Message, state: FSMContext):
    if not m.text.isdigit():
        return await m.answer("Faqat raqam yuboring:")
    if not await one("SELECT 1 FROM anime WHERE id=?", (int(m.text),)):
        return await m.answer("❌ Topilmadi.")
    ok, fail = await post_to_channels(int(m.text))
    await state.clear()
    await m.answer(f"📤 Yuborildi: {ok}, xato: {fail}", reply_markup=admin_posts_kb())


@r_admin.callback_query(F.data.startswith("postnow:"))
async def cb_postnow(c: CallbackQuery):
    ok, fail = await post_to_channels(int(c.data.split(":")[1]))
    await c.answer(f"Yuborildi: {ok}, xato: {fail}", show_alert=True)


# ───────────────────────── Admin: kanallar ─────────────────────────
@r_admin.callback_query(F.data.startswith("chadd:"))
async def cb_chadd(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(ChanAdd.wait)
    await state.update_data(kind=c.data.split(":")[1])
    await c.message.answer("Kanal @username yoki ID (-100...) yuboring,\nyoki kanaldan biror postni shu yerga FORWARD qiling.\n"
                           "⚠️ Bot kanalda ADMIN bo'lishi shart.", reply_markup=cancel_kb())


async def _save_channel(m: Message, state: FSMContext, chat_id, title, link):
    kind = (await state.get_data())["kind"]
    await run("INSERT OR REPLACE INTO channels VALUES(?,?,?,?)", (chat_id, kind, title, link))
    await state.clear()
    await m.answer(f"✅ Qo'shildi: {e(title)}", reply_markup=admin_channels_kb())
    t, kb = await channels_view(kind)
    await m.answer(t, reply_markup=kb)


@r_admin.message(ChanAdd.wait)
async def chan_add(m: Message, state: FSMContext):
    fo = m.forward_origin
    if fo is not None and getattr(fo, "chat", None):
        ref = fo.chat.id
    elif m.text:
        key = m.text.strip()
        ref = int(key) if key.lstrip("-").isdigit() else key
    else:
        return await m.answer("Kanal @username, ID yuboring yoki kanaldan biror postni forward qiling.")
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status not in ("administrator", "creator"):
            return await m.answer("❌ Bot bu kanalda admin emas. Admin qiling va qayta yuboring.")
    except Exception as ex:
        return await m.answer(f"❌ Kanal topilmadi: {e(ex)}")
    if chat.username:
        return await _save_channel(m, state, chat.id, chat.title, f"https://t.me/{chat.username}")
    await state.update_data(chat_id=chat.id, title=chat.title)
    await state.set_state(ChanAdd.link)
    await m.answer("🔗 Bu maxfiy kanal. Taklif havolasini yuboring (https://t.me/+...)\n"
                   "yoki «-» yuboring (bot o'zi havola yaratadi).")


@r_admin.message(ChanAdd.link, F.text)
async def chan_link(m: Message, state: FSMContext):
    d = await state.get_data()
    link = m.text.strip()
    if link == "-":
        try:
            link = await bot.export_chat_invite_link(d["chat_id"])
        except Exception:
            link = None
    elif not link.startswith("https://t.me/"):
        return await m.answer("❌ Havola https://t.me/ bilan boshlanishi kerak.")
    await _save_channel(m, state, d["chat_id"], d["title"], link)


@r_admin.callback_query(F.data.startswith("chdel:"))
async def cb_chdel(c: CallbackQuery):
    _, kind, cid = c.data.split(":")
    await run("DELETE FROM channels WHERE chat_id=? AND kind=?", (int(cid), kind))
    await c.answer("O'chirildi")
    t, kb = await channels_view(kind)
    await c.message.edit_text(t, reply_markup=kb)


# ───────────────────────── Admin: stikerlar ─────────────────────────
@r_admin.callback_query(F.data == "stadd")
async def cb_stadd(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(Stick.wait)
    await c.message.answer("🎭 Stikerlarni yuboring (bir nechta mumkin). Tugagach «✅ Tugatish».",
                           reply_markup=cancel_kb(done=True))


@r_admin.message(Stick.wait, F.sticker)
async def st_save(m: Message):
    await run("INSERT OR IGNORE INTO stickers(file_id) VALUES(?)", (m.sticker.file_id,))
    await m.answer("✅ Saqlandi.")


@r_admin.callback_query(F.data == "stclear")
async def cb_stclear(c: CallbackQuery):
    await run("DELETE FROM stickers")
    await c.answer("Tozalandi", show_alert=True)


# ───────────────────────── Admin: rejalashtirish ─────────────────────────
@r_admin.callback_query(F.data == "schadd")
async def cb_schadd(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(Sch.anime)
    await c.message.answer("📅 Qaysi anime (kod)?", reply_markup=cancel_kb())


@r_admin.message(Sch.anime, F.text)
async def sch_anime(m: Message, state: FSMContext):
    if not m.text.isdigit() or not await one("SELECT 1 FROM anime WHERE id=?", (int(m.text),)):
        return await m.answer("❌ Anime topilmadi. Kodni qayta yuboring:")
    await state.update_data(aid=int(m.text))
    await state.set_state(Sch.time)
    await m.answer(f"🕒 Vaqtni yuboring ({TZ.key}):\n<code>2026-12-31 18:30</code>\nyoki «hozir»")


@r_admin.message(Sch.time, F.text)
async def sch_time(m: Message, state: FSMContext):
    txt = m.text.strip().lower()
    if txt == "hozir":
        ts = time.time() + 5
    else:
        ts = None
        for f in ("%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M"):
            try:
                ts = datetime.strptime(txt, f).replace(tzinfo=TZ).timestamp()
                break
            except ValueError:
                pass
        if ts is None:
            return await m.answer("❌ Format noto'g'ri. Masalan: <code>2026-12-31 18:30</code>")
    await state.update_data(ts=ts)
    await state.set_state(Sch.interval)
    b = InlineKeyboardBuilder()
    for mins in (0, 60, 360, 1440, 10080):
        b.button(text=interval_label(mins), callback_data=f"schint:{mins}")
    b.adjust(2)
    await m.answer("🔁 Takrorlash turi:", reply_markup=b.as_markup())


@r_admin.callback_query(Sch.interval, F.data.startswith("schint:"))
async def sch_int(c: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    mins = int(c.data.split(":")[1])
    await run("INSERT INTO schedules(anime_id,next_run,interval_min) VALUES(?,?,?)",
              (d["aid"], d["ts"], mins))
    await state.clear()
    await c.answer()
    await c.message.answer(f"✅ Reja qo'shildi: {fmt_ts(d['ts'])} • {interval_label(mins)}",
                           reply_markup=admin_posts_kb())


@r_admin.callback_query(F.data.startswith("schdel:"))
async def cb_schdel(c: CallbackQuery):
    await run("DELETE FROM schedules WHERE id=?", (int(c.data.split(":")[1]),))
    await c.answer("O'chirildi")
    t, kb = await sch_view()
    await c.message.edit_text(t, reply_markup=kb)


# ───────────────────────── Admin: xabar yuborish ─────────────────────────
async def broadcast(send, ids):
    ok = fail = 0
    for chat_id in ids:
        try:
            await _retry(lambda: send(chat_id))
            ok += 1
        except Exception as ex:
            logging.warning("broadcast fail %s: %s", chat_id, ex)
            fail += 1
        await asyncio.sleep(0.05)
    return ok, fail


async def user_ids():
    return [r["id"] for r in await fetch("SELECT id FROM users")]


async def post_channel_ids():
    return [r["chat_id"] for r in await fetch("SELECT chat_id FROM channels WHERE kind='post'")]


@r_admin.message(Cast.msg)
async def cast_choose(m: Message, state: FSMContext):
    await state.clear()
    b = InlineKeyboardBuilder()
    b.button(text="👥 Faqat foydalanuvchilarga", callback_data=f"cast:u:{m.message_id}")
    b.button(text="📣 Faqat kanalga", callback_data=f"cast:c:{m.message_id}")
    b.button(text="❌ Bekor qilish", callback_data="cast:x:0")
    b.adjust(1)
    await m.answer("📨 Xabar qayerga yuborilsin?", reply_markup=admin_kb())
    await m.reply("👇 Tanlang:", reply_markup=b.as_markup())


async def run_cast(admin_chat, message_id, mode):
    ids = await user_ids() if mode == "u" else await post_channel_ids()
    if not ids:
        return await bot.send_message(admin_chat, "⚠️ Yuborish uchun manzil yo'q.")
    ok, fail = await broadcast(lambda chat_id: bot.copy_message(chat_id, admin_chat, message_id), ids)
    name = "👥 Foydalanuvchilar" if mode == "u" else "📣 Kanallar"
    await bot.send_message(admin_chat, f"📨 <b>Tugadi</b>\n{name}: ✅ {ok} • ❌ {fail}")


@r_admin.callback_query(F.data.startswith("cast:"))
async def cast_send(c: CallbackQuery):
    _, mode, mid = c.data.split(":")
    try:
        await c.message.edit_reply_markup(reply_markup=None)  # ikki marta yuborilmasin
    except TelegramBadRequest:
        return await c.answer("Allaqachon tanlangan.")
    if mode == "x":
        return await c.answer("Bekor qilindi.")
    await c.answer("⏳ Yuborilmoqda...")
    spawn(run_cast(c.message.chat.id, int(mid), mode))


# ───────────────────────── Admin: adminlar ─────────────────────────
@r_admin.callback_query(F.data == "admadd")
async def cb_admadd(c: CallbackQuery, state: FSMContext):
    if c.from_user.id not in OWNERS:
        return await c.answer("Faqat bot egasi admin tayinlay oladi", show_alert=True)
    await c.answer()
    await state.set_state(AdmAdd.wait)
    await c.message.answer("Yangi admin Telegram ID raqamini yuboring:", reply_markup=cancel_kb())


@r_admin.message(AdmAdd.wait, F.text)
async def adm_add(m: Message, state: FSMContext):
    if not m.text.strip().isdigit():
        return await m.answer("Faqat raqam yuboring:")
    await run("INSERT OR IGNORE INTO admins VALUES(?)", (int(m.text),))
    await state.clear()
    await m.answer("✅ Admin tayinlandi.", reply_markup=admin_kb())
    t, kb = await admins_view()
    await m.answer(t, reply_markup=kb)


@r_admin.callback_query(F.data.startswith("admdel:"))
async def cb_admdel(c: CallbackQuery):
    if c.from_user.id not in OWNERS:
        return await c.answer("Faqat bot egasi", show_alert=True)
    await run("DELETE FROM admins WHERE id=?", (int(c.data.split(":")[1]),))
    await c.answer("O'chirildi")
    t, kb = await admins_view()
    await c.message.edit_text(t, reply_markup=kb)


# ───────────────────────── Media ko'chirish (eski bot → maxfiy kanal → yangi bot) ─────────────────────────
# Telegram file_id faqat uni bergan botda ishlaydi, shuning uchun bazani (janr, tavsif, yil...) backup
# orqali tiklaymiz, video va posterlarni esa maxfiy kanal orqali ko'chiramiz:
#  • ESKI botda «Eksport»: har bir video/poster maxfiy kanalga yuboriladi. Izohida joylashuvi
#    (anime kodi, qism raqami, turi) yozilgan teg bo'ladi:  KIKOMEDIA|v1|ep|<anime>|<qism>|<tur>
#  • YANGI botda «Import»: bot kanal postlarini (yoki admin forward qilgan postlarni) o'qib,
#    teg bo'yicha tegishli anime/qismga O'ZINING file_id sini yozadi.
TAG_RE = re.compile(
    r"KIKOMEDIA\|v(?P<ver>1|2)\|(?:ep\|(?P<eaid>\d+)\|(?:(?P<season>\d+)\|)?(?P<num>\d+)\|(?P<ft>video|document)"
    r"|poster\|(?P<paid>\d+))")
KEEP_SETTINGS = ("media_channel", "import_on", "import_admin")
EXPORT = {"running": False, "stop": False}
IMP_BUF = {}   # chat_id -> {"ok","pending","bad","last"}
BG_TASKS = set()


def spawn(coro):
    t = asyncio.create_task(coro)
    BG_TASKS.add(t)
    t.add_done_callback(BG_TASKS.discard)
    return t


async def get_setting(key, default=""):
    r = await one("SELECT value FROM settings WHERE key=?", (key,))
    return r[0] if r and r[0] is not None else default


async def set_setting(key, value):
    await run("INSERT INTO settings(key,value) VALUES(?,?) "
              "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def make_tag(kind, aid, num=0, ftype="", season_number=1):
    if kind == "poster":
        return f"KIKOMEDIA|v1|poster|{aid}"
    return f"KIKOMEDIA|v2|ep|{aid}|{season_number}|{num}|{ftype}"


class MediaTag(BaseFilter):
    """Izohida KIKOMEDIA tegi bor xabarlarni ushlaydi va tegni `tag` sifatida beradi."""
    async def __call__(self, m: Message):
        if not m.caption:
            return False
        mt = TAG_RE.search(m.caption)
        return {"tag": mt.groupdict()} if mt else False


async def media_counts():
    ep_total = await scalar("SELECT COUNT(*) FROM episodes")
    ep_done = await scalar(
        "SELECT COUNT(*) FROM episodes e WHERE EXISTS(SELECT 1 FROM media_import i "
        "WHERE i.anime_id=e.anime_id AND i.kind='ep' AND i.season_number=e.season_number AND i.number=e.number)")
    p_total = await scalar("SELECT COUNT(*) FROM anime WHERE poster IS NOT NULL AND poster!=''")
    p_done = await scalar(
        "SELECT COUNT(*) FROM anime a WHERE a.poster IS NOT NULL AND a.poster!='' AND "
        "EXISTS(SELECT 1 FROM media_import i WHERE i.anime_id=a.id AND i.kind='poster' AND i.number=0)")
    return ep_total, ep_done, p_total, p_done


async def media_status_text():
    et, ed, pt, pdone = await media_counts()
    pend = await scalar("SELECT COUNT(*) FROM media_pending")
    exported = await scalar("SELECT COUNT(*) FROM media_export")
    if await get_setting("media_migration") == "pending":
        lines = [f"🎞 Qismlar: <b>{ed}/{et}</b> yangi botga o'rnatilgan",
                 f"🖼 Postlar: <b>{pdone}/{pt}</b> yangi botga o'rnatilgan"]
    else:
        lines = [f"🎞 Qismlar: <b>{et}</b>", f"🖼 Postlar: <b>{pt}</b>"]
    if pend:
        lines.append(f"⏳ Kutilayotgan (anime hali bazada yo'q): <b>{pend}</b>")
    if exported:
        lines.append(f"📤 Kanalga eksport qilingan: <b>{exported}</b>")
    return "\n".join(lines)


async def media_menu_view():
    ch = await get_setting("media_channel")
    imp = await get_setting("import_on") == "1"
    mig = await get_setting("media_migration") == "pending"
    pend = await scalar("SELECT COUNT(*) FROM media_pending")
    ch_txt = "belgilanmagan"
    if ch:
        try:
            title = (await bot.get_chat(int(ch))).title or ""
        except Exception:
            title = "kanalga ulanib bo'lmadi"
        ch_txt = f"<b>{e(title)}</b> <code>{ch}</code>"
    imp_txt = "yoqilgan ✅" if imp else "o'chirilgan"
    txt = (f"🔁 <b>Media ko'chirish</b>\n\n🗄 Media kanal: {ch_txt}\n"
           f"📥 Import rejimi: <b>{imp_txt}</b>\n\n" + await media_status_text())
    if mig:
        txt += "\n\n⚠️ Backup tiklangan: video va postlar bu botga o'rnatilishi kerak."
    b = InlineKeyboardBuilder()
    b.button(text="🗄 Kanalni belgilash", callback_data="mm:ch")
    b.button(text="📤 Eksport (eski botda)", callback_data="mm:exp")
    b.button(text="🔎 Kanaldan avtomatik o'qish (yangi botda)", callback_data="mm:scan")
    b.button(text="📥 Importni o'chirish" if imp else "📥 Importni yoqish (yangi botda)",
             callback_data="mm:imp")
    if pend:
        b.button(text="⏳ Kutayotganlarni qo'llash", callback_data="mm:apply")
    if mig:
        b.button(text="✅ Ko'chirish kerak emas", callback_data="mm:skip")
    b.button(text="🔄 Yangilash", callback_data="mm:stat")
    b.adjust(1)
    return txt, b.as_markup()


async def _show_menu(c: CallbackQuery):
    t, kb = await media_menu_view()
    try:
        await c.message.edit_text(t, reply_markup=kb)
    except Exception:
        pass  # "message is not modified"


@r_menu.message(F.text == A_MEDIA, IsAdmin())
async def a_media(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await media_menu_view()
    await m.answer(t, reply_markup=kb)


@r_admin.message(MediaCh.wait)
async def media_channel_set(m: Message, state: FSMContext):
    fo = m.forward_origin
    if fo is not None and getattr(fo, "chat", None):
        ref = fo.chat.id
    elif m.text:
        key = m.text.strip()
        ref = int(key) if key.lstrip("-").isdigit() else key
    else:
        return await m.answer("Kanal @username/ID yuboring yoki kanaldan biror postni forward qiling.")
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status not in ("administrator", "creator"):
            return await m.answer("❌ Bot bu kanalda admin emas. Admin qiling va qayta yuboring.")
    except Exception as ex:
        return await m.answer(f"❌ Kanal topilmadi: {e(ex)}")
    await set_setting("media_channel", chat.id)
    await state.clear()
    await m.answer(f"✅ Media kanal belgilandi: {e(chat.title)}", reply_markup=admin_kb())
    t, kb = await media_menu_view()
    await m.answer(t, reply_markup=kb)


# ── Eksport (eski bot) ──
async def _retry(factory):
    for _ in range(6):
        try:
            return await factory()
        except TelegramRetryAfter as ex:
            await asyncio.sleep(ex.retry_after + 1)
    return await factory()


def _export_text(done, total, failed):
    return f"📤 Eksport: <b>{done}/{total}</b>" + (f"  •  ❌ {failed}" if failed else "")


async def export_media(chat_id, full):
    EXPORT.update(running=True, stop=False)
    prog = None
    stop_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⛔ To'xtatish", callback_data="mm:stop")]])
    try:
        ch = int(await get_setting("media_channel") or 0)
        if not ch:
            await bot.send_message(chat_id, "❌ Avval media kanalni belgilang.")
            return
        if full:
            await run("DELETE FROM media_export")
        items = []
        for a in await fetch("SELECT id,title,poster FROM anime "
                             "WHERE poster IS NOT NULL AND poster!='' ORDER BY id"):
            items.append(("poster", a["id"], 0, a["poster"], "photo", a["title"]))
        for r in await fetch("SELECT e.anime_id,e.season_number,e.number,e.file_id,e.ftype,a.title FROM episodes e "
                             "JOIN anime a ON a.id=e.anime_id ORDER BY e.anime_id,e.season_number,e.number"):
            items.append(("ep", r["anime_id"], r["number"], r["file_id"], r["ftype"], r["title"], r["season_number"]))
        done = {(r[0], r[1], r[2], r[3]) for r in await fetch("SELECT anime_id,kind,season_number,number FROM media_export")}
        items = [i for i in items if (i[1], i[0], (i[6] if i[0] == "ep" else 1), i[2]) not in done]
        total = len(items)
        if not total:
            await bot.send_message(chat_id, "✅ Yuboriladigan yangi media yo'q (hammasi eksport qilingan).")
            return
        prog = await bot.send_message(chat_id, _export_text(0, total, 0), reply_markup=stop_kb)
        ok, failed = 0, []
        for idx, item in enumerate(items, 1):
            kind, aid, num, fid, ft, title = item[:6]
            season_number = item[6] if len(item) > 6 else 1
            if EXPORT["stop"]:
                break
            name = e((title or "")[:150])
            try:
                if kind == "poster":
                    cap = f"🖼 {name}\n{make_tag('poster', aid)}"
                    msg = await _retry(lambda: bot.send_photo(ch, fid, caption=cap))
                else:
                    tp = "video" if ft == "video" else "document"
                    cap = f"🎬 {name}\n📚 {season_number}-fasl • 🎞 {num}-qism\n{make_tag('ep', aid, num, tp, season_number)}"
                    send = bot.send_video if tp == "video" else bot.send_document
                    msg = await _retry(lambda: send(ch, fid, caption=cap))
                await run("INSERT OR REPLACE INTO media_export(anime_id,kind,season_number,number,message_id) VALUES(?,?,?,?,?)",
                          (aid, kind, season_number, num, msg.message_id))
                ok += 1
            except Exception as ex:
                logging.warning("export fail anime=%s %s=%s: %s", aid, kind, num, ex)
                failed.append(f"#{aid} poster" if kind == "poster" else f"#{aid} {num}-qism")
            if idx % 10 == 0:
                try:
                    await prog.edit_text(_export_text(ok, total, len(failed)), reply_markup=stop_kb)
                except Exception:
                    pass
            await asyncio.sleep(1.5)
        head = "⛔ To'xtatildi" if EXPORT["stop"] else "✅ Eksport tugadi"
        txt = f"{head}: <b>{ok}/{total}</b>"
        if failed:
            txt += f"\n❌ Yuborilmadi ({len(failed)}): " + ", ".join(failed[:25])
            if len(failed) > 25:
                txt += " ..."
            txt += "\nQayta urinish uchun «Eksport → davom ettirish» ni bosing."
        else:
            txt += ("\n\n➡️ Yangi botda: backupni tiklang, shu kanalni belgilang va "
                    "«🔎 Kanaldan avtomatik o'qish» ni bosing.")
        try:
            await prog.edit_text(txt)
        except Exception:
            await bot.send_message(chat_id, txt)
    except Exception as ex:
        logging.exception("export_media")
        await bot.send_message(chat_id, f"❌ Eksportda xatolik: {e(ex)}")
    finally:
        EXPORT["running"] = False


# ── Import (yangi bot) ──
async def _install_media(kind, aid, num, fid, ftype, season_number=1):
    """file_id ni anime/qismga yozadi. Anime bazada bo'lmasa False qaytaradi."""
    if not await one("SELECT 1 FROM anime WHERE id=?", (aid,)):
        return False
    if kind == "poster":
        await db.execute("UPDATE anime SET poster=? WHERE id=?", (fid, aid))
    else:
        await db.execute(
            "INSERT INTO seasons(anime_id,season_number,title,created) VALUES(?,?,?,?) "
            "ON CONFLICT(anime_id,season_number) DO NOTHING", (aid, season_number, "", time.time()))
        await db.execute(
            "INSERT INTO episodes(anime_id,season_number,number,file_id,ftype) VALUES(?,?,?,?,?) "
            "ON CONFLICT(anime_id,season_number,number) DO UPDATE SET file_id=excluded.file_id, ftype=excluded.ftype",
            (aid, season_number, num, fid, ftype))
    await db.execute("INSERT OR IGNORE INTO media_import(anime_id,kind,season_number,number) VALUES(?,?,?,?)",
                     (aid, kind, season_number, num))
    await db.commit()
    return True


async def apply_pending():
    n = 0
    for r in await fetch("SELECT * FROM media_pending"):
        if await _install_media(r["kind"], r["anime_id"], r["number"], r["file_id"], r["ftype"], r["season_number"]):
            await run("DELETE FROM media_pending WHERE anime_id=? AND kind=? AND season_number=? AND number=?",
                      (r["anime_id"], r["kind"], r["season_number"], r["number"]))
            n += 1
    return n


def _imp_note(chat_id, result):
    if not chat_id:
        return
    s = IMP_BUF.get(chat_id)
    if not s:
        s = IMP_BUF[chat_id] = {"ok": 0, "pending": 0, "bad": 0, "last": 0}
        spawn(_imp_report(chat_id))
    s[result] += 1
    s["last"] = time.time()


async def _imp_report(chat_id):
    s = None
    try:
        while True:
            s = IMP_BUF.get(chat_id)
            if not s or time.time() - s["last"] >= 3:
                break
            await asyncio.sleep(1)
        s = IMP_BUF.pop(chat_id, None)
        if not s:
            return
        txt = f"📥 <b>Media import</b>: ✅ {s['ok']}"
        if s["pending"]:
            txt += f" • ⏳ {s['pending']} (anime hali yo'q — backup tiklangach o'rnatiladi)"
        if s["bad"]:
            txt += f" • ⚠️ {s['bad']} (o'qib bo'lmadi)"
        txt += "\n\n" + await media_status_text()
        if await get_setting("media_migration") == "pending":
            et, ed, pt, pdone = await media_counts()
            if ed >= et and pdone >= pt and not await scalar("SELECT COUNT(*) FROM media_pending"):
                await set_setting("media_migration", "done")
                txt += ("\n\n🎉 Hamma video va postlar yangi botga o'rnatildi! "
                        "Importni o'chirib qo'yishingiz mumkin.")
        await bot.send_message(chat_id, txt)
    except Exception:
        logging.exception("imp_report")
    finally:
        IMP_BUF.pop(chat_id, None)


async def handle_media_message(m: Message, tag: dict, notify_chat):
    if tag.get("paid"):
        kind, aid, num = "poster", int(tag["paid"]), 0
        if not m.photo:
            _imp_note(notify_chat, "bad")
            return "bad"
        fid, ft = m.photo[-1].file_id, "photo"
    else:
        kind, aid, num = "ep", int(tag["eaid"]), int(tag["num"])
        season_number = int(tag.get("season") or 1)
        if m.video:
            fid, ft = m.video.file_id, "video"
        elif m.document:
            fid, ft = m.document.file_id, "document"
        else:
            _imp_note(notify_chat, "bad")
            return "bad"
    if await _install_media(kind, aid, num, fid, ft, season_number if kind == "ep" else 1):
        _imp_note(notify_chat, "ok")
        return "ok"
    # Anime hali bazada yo'q (backup tiklanmagan) — saqlab qo'yamiz, tiklangach o'zi o'rnatiladi.
    await run("INSERT OR REPLACE INTO media_pending VALUES(?,?,?,?,?,?)",
              (aid, kind, season_number if kind == "ep" else 1, num, fid, ft))
    _imp_note(notify_chat, "pending")
    return "pending"


# ── Kanalni avtomatik skanerlash (yangi bot) ──
# Bot boshqa botning kanal postlarini ko'rmaydi. Lekin kanalda admin bo'lgan bot postni message_id
# bo'yicha o'z chatiga FORWARD qila oladi, va Telegram unga O'ZINING file_id sini beradi.
SCAN = {"running": False, "stop": False}
SCAN_GAP_STOP = 100  # ketma-ket shuncha bo'sh id chiqsa, kanal tugadi deb hisoblanadi
_SCAN_MISS = ("message to forward not found", "can't be forwarded", "message_id_invalid")


async def scan_channel(chat_id, start):
    SCAN.update(running=True, stop=False)
    stop_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⛔ To'xtatish", callback_data="mm:sstop")]])
    prog = None
    mid = max(1, start)
    stats = {"ok": 0, "pending": 0, "bad": 0, "other": 0}
    try:
        ch = int(await get_setting("media_channel") or 0)
        if not ch:
            await bot.send_message(chat_id, "❌ Avval media kanalni belgilang.")
            return
        chat = await bot.get_chat(ch)
        if getattr(chat, "has_protected_content", False):
            await bot.send_message(
                chat_id, "❌ Kanalda «Restrict saving content» yoqilgan, forward qilib bo'lmaydi. "
                         "Kanal sozlamalarida uni o'chirib, qayta urinib ko'ring.")
            return
        prog = await bot.send_message(chat_id, "🔎 Kanal skanerlanmoqda...", reply_markup=stop_kb)
        misses = 0
        hits = 0
        while misses < SCAN_GAP_STOP and not SCAN["stop"]:
            try:
                fm = await _retry(lambda: bot.forward_message(chat_id, ch, mid))
            except TelegramBadRequest as ex:
                if any(k in str(ex).lower() for k in _SCAN_MISS):
                    misses += 1
                    mid += 1
                    await asyncio.sleep(0.25)
                    continue
                raise
            misses = 0
            hits += 1
            mt = TAG_RE.search(fm.caption or "")
            if mt:
                stats[await handle_media_message(fm, mt.groupdict(), 0)] += 1
            else:
                stats["other"] += 1
            try:
                await bot.delete_message(chat_id, fm.message_id)
            except Exception:
                pass
            mid += 1
            if hits % 10 == 0:
                await set_setting("scan_pos", mid)
                try:
                    await prog.edit_text(
                        f"🔎 Skanerlanmoqda... post #{mid}\n✅ {stats['ok']}  ⏳ {stats['pending']}  ⚠️ {stats['bad']}",
                        reply_markup=stop_kb)
                except Exception:
                    pass
            await asyncio.sleep(1.1)
        await set_setting("scan_pos", mid)
        head = "⛔ To'xtatildi" if SCAN["stop"] else "✅ Skanerlash tugadi"
        txt = (f"{head}\n✅ O'rnatildi: <b>{stats['ok']}</b>  ⏳ Kutmoqda: <b>{stats['pending']}</b>  "
               f"⚠️ O'qilmadi: <b>{stats['bad']}</b>\n\n" + await media_status_text())
        if stats["pending"]:
            txt += "\n\n⏳ Anime bazada yo'q: avval «♻️ Backup tiklash» qiling, media o'zi o'rnatiladi."
        if await get_setting("media_migration") == "pending":
            et, ed, pt, pdone = await media_counts()
            if ed >= et and pdone >= pt and not await scalar("SELECT COUNT(*) FROM media_pending"):
                await set_setting("media_migration", "done")
                txt += "\n\n🎉 Hamma video va postlar yangi botga o'rnatildi!"
        try:
            await prog.edit_text(txt)
        except Exception:
            await bot.send_message(chat_id, txt)
    except Exception as ex:
        logging.exception("scan_channel")
        await bot.send_message(chat_id, f"❌ Skanerlashda xatolik: {e(ex)}")
    finally:
        SCAN["running"] = False


@r_media.channel_post(MediaTag())
async def media_from_channel(m: Message, tag: dict):
    if await get_setting("import_on") != "1":
        return
    if str(m.chat.id) != await get_setting("media_channel"):
        return
    await handle_media_message(m, tag, int(await get_setting("import_admin") or 0))


# Zaxira yo'l: kanal postlarini botga (private chat) forward qilsa ham o'rnatiladi.
@r_media.message(StateFilter(None), F.chat.type == "private", IsAdmin(), MediaTag())
async def media_from_forward(m: Message, tag: dict):
    await handle_media_message(m, tag, m.chat.id)


# ── Menyu tugmalari ──
@r_admin.callback_query(F.data.startswith("mm:"))
async def cb_media(c: CallbackQuery, state: FSMContext):
    parts = c.data.split(":")
    act = parts[1]
    if act == "ch":
        await c.answer()
        await state.set_state(MediaCh.wait)
        await c.message.answer(
            "🗄 Maxfiy media kanalni yuboring (@username yoki -100... ID) yoki undan biror postni "
            "FORWARD qiling.\n⚠️ Eski va yangi bot — ikkalasi ham shu kanalda ADMIN bo'lishi shart.",
            reply_markup=cancel_kb())
    elif act == "exp":
        if not await get_setting("media_channel"):
            return await c.answer("Avval media kanalni belgilang", show_alert=True)
        if EXPORT["running"]:
            return await c.answer("Eksport allaqachon ketmoqda", show_alert=True)
        n_ep = await scalar("SELECT COUNT(*) FROM episodes")
        n_p = await scalar("SELECT COUNT(*) FROM anime WHERE poster IS NOT NULL AND poster!=''")
        exported = await scalar("SELECT COUNT(*) FROM media_export")
        mins = max(1, round((n_ep + n_p) * 1.6 / 60))
        b = InlineKeyboardBuilder()
        b.button(text="▶️ Davom ettirish (yuborilmaganlarni)" if exported else "▶️ Boshlash",
                 callback_data="mm:go:resume")
        if exported:
            b.button(text="🔄 Hammasini qaytadan yuborish", callback_data="mm:go:full")
        b.button(text="⬅️ Orqaga", callback_data="mm:stat")
        b.adjust(1)
        await c.answer()
        await c.message.edit_text(
            f"📤 <b>Eksport</b>\n\nJami: 🎞 {n_ep} qism, 🖼 {n_p} poster.\n"
            f"Allaqachon yuborilgan: {exported}.\n\n"
            f"Bu ESKI botda bajariladi. Taxminan {mins} daqiqa ketadi.", reply_markup=b.as_markup())
    elif act == "go":
        if EXPORT["running"]:
            return await c.answer("Eksport allaqachon ketmoqda", show_alert=True)
        EXPORT.update(running=True, stop=False)
        await c.answer("Eksport boshlandi")
        spawn(export_media(c.message.chat.id, parts[2] == "full"))
    elif act == "stop":
        EXPORT["stop"] = True
        await c.answer("To'xtatilmoqda...")
    elif act == "scan":
        if not await get_setting("media_channel"):
            return await c.answer("Avval media kanalni belgilang", show_alert=True)
        if SCAN["running"]:
            return await c.answer("Skanerlash allaqachon ketmoqda", show_alert=True)
        pos = int(await get_setting("scan_pos") or 1)
        b = InlineKeyboardBuilder()
        b.button(text="▶️ Boshidan boshlash", callback_data="mm:sgo:new")
        if pos > 1:
            b.button(text=f"⏩ Davom ettirish (#{pos} dan)", callback_data="mm:sgo:resume")
        b.button(text="⬅️ Orqaga", callback_data="mm:stat")
        b.adjust(1)
        await c.answer()
        await c.message.edit_text(
            "🔎 <b>Kanaldan avtomatik o'qish</b>\n\nBu YANGI botda bajariladi. Bot kanaldagi postlarni "
            "birma-bir o'z chatingizga forward qilib, o'zining file_id sini oladi va o'chirib turadi "
            "(taxminan 1 post = 1 soniya).\n\n"
            "Oldin: ♻️ Backup tiklang, ikkala bot kanalda ADMIN bo'lsin, eski botda eksport tugagan bo'lsin.",
            reply_markup=b.as_markup())
    elif act == "sgo":
        if SCAN["running"]:
            return await c.answer("Skanerlash allaqachon ketmoqda", show_alert=True)
        SCAN.update(running=True, stop=False)
        start = int(await get_setting("scan_pos") or 1) if parts[2] == "resume" else 1
        await c.answer("Skanerlash boshlandi")
        spawn(scan_channel(c.message.chat.id, start))
    elif act == "sstop":
        SCAN["stop"] = True
        await c.answer("To'xtatilmoqda...")
    elif act == "imp":
        if await get_setting("import_on") == "1":
            await set_setting("import_on", "0")
            await c.answer("Import o'chirildi")
        else:
            if not await get_setting("media_channel"):
                return await c.answer("Avval media kanalni belgilang", show_alert=True)
            await set_setting("import_on", "1")
            await set_setting("import_admin", c.message.chat.id)
            await c.answer("Import yoqildi. Eski botda eksportni boshlang.", show_alert=True)
        await _show_menu(c)
    elif act == "apply":
        n = await apply_pending()
        await c.answer(f"O'rnatildi: {n}", show_alert=True)
        await _show_menu(c)
    elif act == "skip":
        await set_setting("media_migration", "done")
        await c.answer("Belgilandi")
        await _show_menu(c)
    else:  # stat
        await c.answer()
        await _show_menu(c)


# ───────────────────────── Maxfiy guruh join request ─────────────────────────
@r_user.chat_join_request()
async def save_join_request(event: ChatJoinRequest):
    """Saqlangan majburiy kanal/guruhga yuborilgan so'rovni obuna deb hisoblash."""
    channel = await one(
        "SELECT 1 FROM channels WHERE chat_id=? AND kind='force'",
        (event.chat.id,))
    if not channel:
        return
    await run(
        "INSERT OR REPLACE INTO join_requests(user_id, chat_id, requested) VALUES(?,?,?)",
        (event.from_user.id, event.chat.id, time.time()))
    logging.info("Join request saved: user=%s chat=%s", event.from_user.id, event.chat.id)


# ───────────────────────── Foydalanuvchi ─────────────────────────
@r_user.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    adm = await is_admin(m.from_user.id)
    await rand_sticker(m.chat.id)
    vip_channels = await fetch("SELECT * FROM channels WHERE kind='vip'")
    if vip_channels:
        b = InlineKeyboardBuilder()
        for ch in vip_channels:
            if ch["link"]:
                b.row(InlineKeyboardButton(text=f"💎 {ch['title']}", url=ch["link"]))
        b.row(InlineKeyboardButton(text="💎 VIP tariflari", callback_data="vip:buy"))
        await m.answer("💎 <b>VIP majburiy kanallar</b>\nVIP xarid qilish uchun quyidagi kanallarga obuna bo'ling:",
                       reply_markup=b.as_markup())
    await m.answer(f"✨ Salom, <b>{e(m.from_user.first_name)}</b>!\n━━━━━━━━━━━━━━\n"
                   "🎌 Anime olamiga xush kelibsiz!\n👇 Kerakli bo'limni tanlang:",
                   reply_markup=main_kb(adm))
    parts = m.text.split(maxsplit=1)
    if len(parts) > 1 and parts[1].startswith("anime_") and parts[1][6:].isdigit():
        await send_anime(m.chat.id, int(parts[1][6:]), m.from_user.id)


@r_user.callback_query(F.data == "check_sub")
async def check_sub(c: CallbackQuery):
    missing = await not_joined(c.from_user.id)
    if missing:
        return await c.answer("❌ Hali hamma kanalga obuna bo'lmadingiz!", show_alert=True)
    await c.answer("✅ Rahmat!")
    try:
        await c.message.delete()
    except Exception:
        pass
    await c.message.answer("✅ Obuna tasdiqlandi!", reply_markup=main_kb(await is_admin(c.from_user.id)))


@r_user.callback_query(F.data == "noop")
async def noop(c: CallbackQuery):
    await c.answer()


@r_user.callback_query(F.data.startswith("an:"))
async def cb_anime(c: CallbackQuery):
    await c.answer()
    await send_anime(c.message.chat.id, int(c.data.split(":")[1]), c.from_user.id)


@r_user.callback_query(F.data.startswith("lst:"))
async def cb_list(c: CallbackQuery):
    _, kind, page = c.data.split(":")
    t, kb = await list_view(kind, int(page), c.from_user.id)
    await c.answer()
    await c.message.edit_text(t, reply_markup=kb)


@r_user.callback_query(F.data.startswith("season:"))
async def cb_season(c: CallbackQuery):
    _, aid, sn = c.data.split(":")
    aid, sn = int(aid), int(sn)
    kb, count = await season_eps_kb(aid, sn, c.from_user.id)
    if not count:
        return await c.answer("Bu faslda hali qism yo'q", show_alert=True)
    await c.answer()
    await c.message.edit_reply_markup(reply_markup=kb)


@r_user.callback_query(F.data.startswith("seasonback:"))
async def cb_seasonback(c: CallbackQuery):
    aid = int(c.data.split(":")[1])
    await c.message.edit_reply_markup(reply_markup=await anime_kb(aid, c.from_user.id))
    await c.answer()


@r_user.callback_query(F.data.startswith("epp:"))
async def cb_epp(c: CallbackQuery):
    _, aid, sn, page = c.data.split(":")
    kb, _ = await season_eps_kb(int(aid), int(sn), c.from_user.id, int(page))
    await c.message.edit_reply_markup(reply_markup=kb)
    await c.answer()


@r_user.callback_query(F.data.startswith("fav:"))
async def cb_fav(c: CallbackQuery):
    _, aid, page = c.data.split(":")
    aid = int(aid)
    if await one("SELECT 1 FROM favorites WHERE user_id=? AND anime_id=?", (c.from_user.id, aid)):
        await run("DELETE FROM favorites WHERE user_id=? AND anime_id=?", (c.from_user.id, aid))
        await c.answer("💔 Sevimlilardan olib tashlandi")
    else:
        await run("INSERT INTO favorites VALUES(?,?)", (c.from_user.id, aid))
        await c.answer("⭐ Sevimlilarga qo'shildi")
    await c.message.edit_reply_markup(reply_markup=await anime_kb(aid, c.from_user.id, int(page)))


@r_user.callback_query(F.data.startswith("ep:"))
async def cb_ep(c: CallbackQuery):
    _, aid, sn, num = c.data.split(":")
    aid, sn, num = int(aid), int(sn), int(num)
    ep = await one("SELECT * FROM episodes WHERE anime_id=? AND season_number=? AND number=?", (aid, sn, num))
    a = await one("SELECT title FROM anime WHERE id=?", (aid,))
    if not ep or not a:
        return await c.answer("Topilmadi", show_alert=True)
    await c.answer()
    b = InlineKeyboardBuilder()
    nav = []
    if await one("SELECT 1 FROM episodes WHERE anime_id=? AND season_number=? AND number=?", (aid, sn, num - 1)):
        nav.append(InlineKeyboardButton(text="⏮ Oldingi", callback_data=f"ep:{aid}:{sn}:{num-1}"))
    if await one("SELECT 1 FROM episodes WHERE anime_id=? AND season_number=? AND number=?", (aid, sn, num + 1)):
        nav.append(InlineKeyboardButton(text="Keyingi ⏭", callback_data=f"ep:{aid}:{sn}:{num+1}"))
    if nav:
        b.row(*nav)
    cap = f"🎬 <b>{e(a['title'])}</b>\n📚 {sn}-fasl\n🎞 {num}-qism"
    send = bot.send_video if ep["ftype"] == "video" else bot.send_document
    try:
        await send(c.message.chat.id, ep["file_id"], caption=cap, reply_markup=b.as_markup(), protect_content=False)
    except Exception as ex:
        logging.exception("episode send failed: anime=%s season=%s episode=%s", aid, sn, num)
        await bot.send_message(c.message.chat.id,
            "⚠️ Bu qism videosini yuborib bo'lmadi. Eski botning Telegram file_id si yangi botda ishlamasligi mumkin. "
            "Videoni yangi botga qayta yuklash kerak.\n\n" f"Texnik xabar: {e(str(ex)[:300])}")


SENDING_ALL = set()


async def _send_all_eps(chat_id, uid, title, season_number, eps):
    failed, in_row = [], 0
    try:
        for ep in eps:
            cap = f"🎬 <b>{e(title)}</b>\n📚 {season_number}-fasl\n🎞 {ep['number']}-qism"
            send = bot.send_video if ep["ftype"] == "video" else bot.send_document
            try:
                await _retry(lambda: send(chat_id, ep["file_id"], caption=cap))
                in_row = 0
            except Exception as ex:
                logging.warning("send-all fail ep=%s: %s", ep["number"], ex)
                failed.append(ep["number"])
                in_row += 1
                if in_row >= 3:
                    break
            await asyncio.sleep(0.5)
    finally:
        SENDING_ALL.discard(uid)
    if failed:
        await bot.send_message(chat_id, "⚠️ Yuborib bo'lmaydigan qismlar: " + ", ".join(map(str, failed[:30])))
    else:
        await bot.send_message(chat_id, f"✅ {len(eps)} ta qism yuborildi.")


@r_user.callback_query(F.data.startswith("epall:"))
async def cb_epall(c: CallbackQuery):
    _, aid, sn = c.data.split(":")
    aid, sn = int(aid), int(sn)
    if c.from_user.id in SENDING_ALL:
        return await c.answer("⏳ Qismlar yuborilmoqda, biroz kuting...", show_alert=True)
    a = await one("SELECT title FROM anime WHERE id=?", (aid,))
    eps = await fetch("SELECT number,file_id,ftype FROM episodes WHERE anime_id=? AND season_number=? ORDER BY number", (aid, sn))
    if not a or not eps:
        return await c.answer("Qismlar topilmadi", show_alert=True)
    SENDING_ALL.add(c.from_user.id)
    await c.answer(f"⚡ {sn}-fasl: {len(eps)} ta qism ketma-ket yuboriladi")
    spawn(_send_all_eps(c.message.chat.id, c.from_user.id, a["title"], sn, eps))


async def _by_code(m: Message, code: str):
    await send_anime(m.chat.id, int(code), m.from_user.id)


async def _search(m: Message, q: str):
    rows = await fetch("SELECT id,title FROM anime WHERE title LIKE ? ORDER BY title LIMIT 30",
                       (f"%{q}%",))
    if not rows:
        return await m.answer("😕 Hech narsa topilmadi.")
    b = InlineKeyboardBuilder()
    for r in rows:
        b.button(text=f"🎬 {r['title'][:38]} • {r['id']}", callback_data=f"an:{r['id']}")
    b.adjust(1)
    await m.answer(f"🔎 Natijalar: {len(rows)} ta", reply_markup=b.as_markup())


@r_user.message(Code.c, F.text)
async def st_code(m: Message, state: FSMContext):
    if not m.text.strip().isdigit():
        return await m.answer("🔢 Faqat raqam (kod) yuboring:")
    await state.clear()
    await _by_code(m, m.text.strip())


@r_user.message(Search.q, F.text)
async def st_search(m: Message, state: FSMContext):
    await state.clear()
    await _search(m, m.text.strip())


@r_user.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def fallback(m: Message):
    t = m.text.strip()
    if t.isdigit():
        await _by_code(m, t)
    else:
        await _search(m, t)


# ───────────────────────── Premyera post ─────────────────────────
class Premiere(StatesGroup):
    anime = State()


async def send_premiere(chat_id, a, markup=None):
    n = await scalar("SELECT COUNT(*) FROM episodes WHERE anime_id=?", (a["id"],))
    text = "🌟 <b>P R E M Y E R A</b> 🌟\n\n" + caption(a, n)
    if markup is None:
        markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text="▶️ Hoziroq tomosha qilish",
            url=f"https://t.me/{await bot_username()}?start=anime_{a['id']}")]])
    if a["poster"]:
        try:
            return await bot.send_photo(chat_id, a["poster"], caption=text, reply_markup=markup)
        except TelegramRetryAfter:
            raise
        except Exception as ex:
            logging.warning("premiere poster fail %s: %s", chat_id, ex)
    return await bot.send_message(chat_id, text, reply_markup=markup)


@r_menu.message(F.text == A_PREM, IsAdmin())
async def prem_start(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(Premiere.anime)
    await m.answer("🌟 Premyera qilinadigan anime kodini yuboring:", reply_markup=cancel_kb())


@r_admin.message(Premiere.anime, F.text)
async def prem_preview(m: Message, state: FSMContext):
    a = await one("SELECT * FROM anime WHERE id=?", (int(m.text),)) if m.text.isdecimal() else None
    if not a:
        return await m.answer("❌ Topilmadi. Anime kodini yuboring:")
    await state.clear()
    b = InlineKeyboardBuilder()
    b.button(text="👥 Foydalanuvchilarga", callback_data=f"prem:u:{a['id']}")
    b.button(text="📣 Foydalanuvchi + kanal", callback_data=f"prem:a:{a['id']}")
    b.button(text="❌ Bekor qilish", callback_data="prem:x:0")
    b.adjust(1)
    await m.answer("👀 Ko'rib chiqing va qayerga yuborishni tanlang:", reply_markup=admin_posts_kb())
    await send_premiere(m.chat.id, a, b.as_markup())


async def run_premiere(admin_chat, a, with_channels):
    send = lambda chat_id: send_premiere(chat_id, a)
    ok, fail = await broadcast(send, await user_ids())
    text = f"🌟 <b>Premyera yuborildi</b>\n👥 Foydalanuvchilar: ✅ {ok} • ❌ {fail}"
    if with_channels:
        ok, fail = await broadcast(send, await post_channel_ids())
        text += f"\n📣 Kanallar: ✅ {ok} • ❌ {fail}"
    await bot.send_message(admin_chat, text)


@r_admin.callback_query(F.data.startswith("prem:"))
async def prem_send(c: CallbackQuery):
    _, mode, aid = c.data.split(":")
    try:
        await c.message.edit_reply_markup(reply_markup=None)  # ikki marta yuborilmasin
    except TelegramBadRequest:
        return await c.answer("Allaqachon tanlangan.")
    a = await one("SELECT * FROM anime WHERE id=?", (int(aid),))
    if mode == "x" or not a:
        return await c.answer("Bekor qilindi.")
    await c.answer("⏳ Yuborilmoqda...")
    spawn(run_premiere(c.message.chat.id, a, mode == "a"))


# ───────────────────────── Promo kod ─────────────────────────
class PromoAdd(StatesGroup):
    code = State()
    kind = State()
    value = State()
    uses = State()


class PromoUse(StatesGroup):
    code = State()


def reward_label(kind, value):
    return f"💎 {value} oylik VIP" if kind == "vip" else f"💰 {value:,} so'm"


async def promo_view():
    rows = await fetch("SELECT p.*, (SELECT COUNT(*) FROM promo_uses u WHERE u.code=p.code) AS used "
                       "FROM promos p ORDER BY created DESC LIMIT 20")
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="➕ Yangi promo kod", callback_data="prnew"))
    lines = []
    for r in rows:
        mark = "🟢" if r["used"] < r["max_uses"] else "🔴"
        lines.append(f"{mark} <code>{r['code']}</code> — {reward_label(r['kind'], r['value'])} • {r['used']}/{r['max_uses']}")
        b.row(InlineKeyboardButton(text=f"🗑 {r['code']}", callback_data=f"prdel:{r['code']}"))
    return "🎁 <b>Promo kodlar</b>\n━━━━━━━━━━━━━━\n" + ("\n".join(lines) or "Hozircha yo'q."), b.as_markup()


@r_menu.message(F.text == A_PROMO, IsAdmin())
async def promo_menu(m: Message, state: FSMContext):
    await state.clear()
    t, kb = await promo_view()
    await m.answer(t, reply_markup=kb)


@r_admin.callback_query(F.data == "prnew")
async def promo_new(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(PromoAdd.code)
    await c.message.answer("✍️ Yangi kodni yozing (3–32 ta harf yoki raqam, masalan <code>ANIME2027</code>):",
                           reply_markup=cancel_kb())


@r_admin.message(PromoAdd.code, F.text)
async def promo_code(m: Message, state: FSMContext):
    code = m.text.strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{3,32}", code):
        return await m.answer("Faqat lotin harflari, raqam, _ va - (3–32 ta):")
    if await one("SELECT 1 FROM promos WHERE code=?", (code,)):
        return await m.answer("Bu kod mavjud, boshqasini yozing:")
    await state.update_data(code=code)
    await state.set_state(PromoAdd.kind)
    b = InlineKeyboardBuilder()
    b.button(text="💎 VIP (oy)", callback_data="prkind:vip")
    b.button(text="💰 Balans (so'm)", callback_data="prkind:wallet")
    await m.answer("🎁 Sovg'a turini tanlang:", reply_markup=b.as_markup())


@r_admin.callback_query(PromoAdd.kind, F.data.startswith("prkind:"))
async def promo_kind(c: CallbackQuery, state: FSMContext):
    kind = c.data.split(":")[1]
    await c.answer()
    await state.update_data(kind=kind)
    await state.set_state(PromoAdd.value)
    await c.message.answer("Necha oylik VIP?" if kind == "vip" else "Necha so'm?")


@r_admin.message(PromoAdd.value, F.text)
async def promo_value(m: Message, state: FSMContext):
    raw = m.text.replace(" ", "")
    data = await state.get_data()
    limit = 120 if data["kind"] == "vip" else 100_000_000
    if not raw.isdecimal() or not 0 < int(raw) <= limit:
        return await m.answer(f"1 dan {limit:,} gacha son yuboring:")
    await state.update_data(value=int(raw))
    await state.set_state(PromoAdd.uses)
    await m.answer("👥 Necha kishi ishlata oladi?")


@r_admin.message(PromoAdd.uses, F.text)
async def promo_uses(m: Message, state: FSMContext):
    raw = m.text.replace(" ", "")
    if not raw.isdecimal() or not 0 < int(raw) <= 1_000_000:
        return await m.answer("1 dan 1 000 000 gacha son yuboring:")
    d = await state.get_data()
    await run("INSERT OR IGNORE INTO promos VALUES(?,?,?,?,?)",
              (d["code"], d["kind"], d["value"], int(raw), time.time()))
    await state.clear()
    await m.answer(f"✅ <b>Promo kod tayyor</b>\n━━━━━━━━━━━━━━\n🎟 <code>{d['code']}</code>\n"
                   f"🎁 {reward_label(d['kind'], d['value'])}\n👥 Limit: {int(raw)} kishi", reply_markup=admin_kb())


@r_admin.callback_query(F.data.startswith("prdel:"))
async def promo_del(c: CallbackQuery):
    code = c.data.split(":", 1)[1]
    await run("DELETE FROM promo_uses WHERE code=?", (code,))
    await run("DELETE FROM promos WHERE code=?", (code,))
    await c.answer("O'chirildi")
    t, kb = await promo_view()
    await c.message.edit_text(t, reply_markup=kb)


@r_menu.message(F.text == B_PROMO)
async def promo_ask(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(PromoUse.code)
    await m.answer("🎁 <b>Promo kod</b>\n━━━━━━━━━━━━━━\nKodingizni yuboring 👇")


@r_user.message(PromoUse.code, F.text)
async def promo_redeem(m: Message, state: FSMContext):
    code, uid = m.text.strip().upper(), m.from_user.id
    p = await one("SELECT * FROM promos WHERE code=?", (code,))
    await state.clear()
    if not p:
        return await m.answer("❌ Bunday promo kod yo'q. Qayta urinish uchun «🎁 Promo kod» ni bosing.")
    # Limit va takroriy ishlatish bitta so'rovda tekshiriladi
    cur = await db.execute(
        "INSERT OR IGNORE INTO promo_uses(code,user_id) SELECT code,? FROM promos WHERE code=? "
        "AND (SELECT COUNT(*) FROM promo_uses WHERE code=?) < max_uses", (uid, code, code))
    if cur.rowcount != 1:
        used = await one("SELECT 1 FROM promo_uses WHERE code=? AND user_id=?", (code, uid))
        return await m.answer("⚠️ Siz bu kodni ishlatgansiz." if used else "😔 Bu kodning limiti tugagan.")
    if p["kind"] == "vip":
        now = time.time()
        await db.execute(
            "INSERT INTO vip_members(user_id,expires_at) VALUES(?,?) ON CONFLICT(user_id) "
            "DO UPDATE SET expires_at=MAX(vip_members.expires_at,?)+?",
            (uid, now + p["value"] * 30 * 86400, now, p["value"] * 30 * 86400))
    else:
        await db.execute(
            "INSERT INTO wallets(user_id,balance) VALUES(?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance", (uid, p["value"]))
    await db.commit()
    await m.answer(f"🎉 <b>Tabriklaymiz!</b>\nSizga {reward_label(p['kind'], p['value'])} berildi.")


# ───────────────────────── Ishga tushirish (Render) ─────────────────────────
async def start_web():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Anime bot ishlayapti ✅"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()


async def main():
    if not TOKEN:
        raise SystemExit("BOT_TOKEN o'rnatilmagan!")
    if MONGO_URI:
        await mongo_startup()
    await init_db()
    dp.include_routers(r_menu, r_media, r_admin, r_user)
    await start_web()
    asyncio.create_task(scheduler())
    if MONGO_URI:
        asyncio.create_task(mongo_sync_loop())
        try:
            await mongo_save(force=True)  # birinchi snapshot darhol (masalan, yangi bo'sh baza yoki mahalliy baza)
        except Exception:
            logging.exception("Birinchi Mongo saqlash bajarilmadi")
    await bot.delete_webhook(drop_pending_updates=True)
    try:
        await dp.start_polling(bot)
    finally:
        if MONGO_URI:
            try:
                await mongo_save(force=True)  # deploy/restart paytida oxirgi nusxa
            except Exception:
                logging.exception("To'xtashdan oldingi Mongo saqlash bajarilmadi")


if __name__ == "__main__":
    asyncio.run(main())