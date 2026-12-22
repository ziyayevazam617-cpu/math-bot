"""A1: ro'yxatdan o'tish (ism, familiya, sinf, maktab) va sinf qulfi."""
import re
import sqlite3
import time

from aiogram import Router, types, F as Filter
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup

GRADES = {5: "easy", 6: "sixth", 7: "seventh", 8: "eighth", 9: "medium", 10: "hard", 11: "eleventh"}
KEY_TO_NUM = {v: k for k, v in GRADES.items()}
NAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳʻʼ'’`\- ]{2,30}$")


def clean_name(text):
    text = " ".join((text or "").split())
    if not NAME_RE.match(text):
        return None
    return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))


def short_name(first, last):
    """Reytingda ko'rinadigan nom: 'Ali K.'"""
    return f"{first} {last[:1]}." if last else first


def build_router(app):
    router = Router()
    states = {}  # user_id -> {"step": ..., "first": ..., "last": ..., "grade": ...}

    # ---------- baza ----------
    def _conn():
        conn = sqlite3.connect(app.DB_NAME)
        conn.execute("""CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
            grade INTEGER NOT NULL, school TEXT, created_at INTEGER NOT NULL)""")
        return conn

    def get_profile(user_id):
        conn = _conn()
        row = conn.execute("SELECT first_name, last_name, grade, school FROM profiles WHERE user_id=?", (user_id,)).fetchone()
        conn.close()
        return dict(first=row[0], last=row[1], grade=row[2], school=row[3]) if row else None

    def save_profile(user_id, first, last, grade, school):
        conn = _conn()
        conn.execute("INSERT OR REPLACE INTO profiles VALUES (?, ?, ?, ?, ?, ?)",
                     (user_id, first, last, grade, school, int(time.time())))
        conn.commit()
        conn.close()

    # bot.py ichidagi qulf funksiyalari shu yerdan ulanadi
    def locked_grade(user_id):
        p = get_profile(user_id)
        return GRADES[p["grade"]] if p else None

    # ---------- suhbat ----------
    def grade_keyboard():
        rows = [[Btn(text=f"{n}-sinf", callback_data=f"reg_g{n}") for n in (5, 6, 7, 8)],
                [Btn(text=f"{n}-sinf", callback_data=f"reg_g{n}") for n in (9, 10, 11)]]
        return Markup(inline_keyboard=rows)

    async def welcome_back(message, user_id, profile):
        key = GRADES[profile["grade"]]
        app.update_user(user_id, grade=key)
        await message.answer(f"Qaytganingiz bilan, {profile['first']}! 🌟\nSinfingiz: {profile['grade']}-sinf.\n\n"
                             f"Mavzuni tanlang yoki /yol, /robot, /kasr, /test buyruqlarini sinab ko'ring:",
                             reply_markup=app.get_topics_keyboard(key))

    async def registration_start(message: types.Message):
        user_id = message.from_user.id
        app.get_user(user_id, message.from_user.first_name)
        profile = get_profile(user_id)
        if profile:
            await welcome_back(message, user_id, profile)
            return True
        states[user_id] = {"step": "first"}
        await message.answer(
            "Salom! 👋 Men matematika karvonining yo'lboshchisiman.\n\n"
            "Keling, tanishib olamiz. Ismingiz va familiyangiz sertifikatlaringizga yoziladi, "
            "reytingda esa faqat \"Ali K.\" ko'rinishida chiqadi. Kichik bo'lsangiz, ota-onangiz bilan birga to'ldiring.\n\n"
            "Ismingiz nima?")
        return True

    app.registration_start = registration_start
    app.get_locked_grade = locked_grade

    @router.message(lambda m: m.from_user and m.from_user.id in states and m.text and not m.text.startswith("/"))
    async def steps(message: types.Message):
        user_id = message.from_user.id
        st = states[user_id]
        if st["step"] == "first":
            name = clean_name(message.text)
            if not name:
                await message.answer("Ismni harflar bilan, 2–30 belgida yozing. Masalan: Ali")
                return
            st.update(first=name, step="last")
            await message.answer(f"Tanishganimdan xursandman, {name}! Familiyangiz?")
        elif st["step"] == "last":
            name = clean_name(message.text)
            if not name:
                await message.answer("Familiyani harflar bilan, 2–30 belgida yozing. Masalan: Karimov")
                return
            st.update(last=name, step="grade")
            await message.answer("Nechanchi sinfda o'qiysiz?", reply_markup=grade_keyboard())
        elif st["step"] == "school":
            school = " ".join(message.text.split())[:40]
            await finish(message, user_id, school)
        else:
            await message.answer("Pastdagi tugmalardan birini tanlang 👇")

    @router.callback_query(Filter.data.startswith("reg_"))
    async def buttons(callback: types.CallbackQuery):
        user_id = callback.from_user.id
        st = states.get(user_id)
        action = callback.data[4:]
        if not st:
            await callback.answer("Ro'yxatdan o'tish uchun /start yozing.", show_alert=True)
            return
        if action.startswith("g") and st["step"] == "grade":
            n = int(action[1:])
            if n not in GRADES:
                await callback.answer()
                return
            st["pick"] = n
            await callback.message.edit_text(
                f"Siz {n}-sinf o'quvchisimisiz?\n\nSinfni keyinchalik o'zingiz o'zgartira olmaysiz, shunda reyting hamma uchun adolatli bo'ladi.",
                reply_markup=Markup(inline_keyboard=[[Btn(text=f"Ha, {n}-sinf", callback_data=f"reg_ok{n}"),
                                                      Btn(text="↩️ Orqaga", callback_data="reg_back")]]))
        elif action == "back" and st["step"] == "grade":
            await callback.message.edit_text("Nechanchi sinfda o'qiysiz?", reply_markup=grade_keyboard())
        elif action.startswith("ok") and st["step"] == "grade" and st.get("pick") == int(action[2:]):
            st.update(grade=int(action[2:]), step="school")
            await callback.message.edit_text(
                "Maktabingiz raqamini yozing (masalan: 12-maktab). Maktablar kubogi uchun kerak bo'ladi.",
                reply_markup=Markup(inline_keyboard=[[Btn(text="⏭️ O'tkazib yuborish", callback_data="reg_skip")]]))
        elif action == "skip" and st["step"] == "school":
            await finish(callback.message, user_id, None, edit=True)
        await callback.answer()

    async def finish(message, user_id, school, edit=False):
        st = states.pop(user_id)
        save_profile(user_id, st["first"], st["last"], st["grade"], school)
        key = GRADES[st["grade"]]
        # Mavjud /top va boshqa bo'limlarda to'liq ism emas, qisqa nom ko'rinadi
        app.update_user(user_id, grade=key, first_name=short_name(st["first"], st["last"]))
        text = (f"🎉 Xush kelibsiz, {st['first']}!\n\nSinfingiz: {st['grade']}-sinf. "
                f"Savollar shu sinf darajasiga moslanadi.\n\n"
                f"Mavzuni tanlang yoki /yol, /robot, /kasr, /test buyruqlarini sinab ko'ring 👇")
        if edit:
            await message.edit_text(text)
            await message.answer("Mavzuni tanlang:", reply_markup=app.get_topics_keyboard(key))
        else:
            await message.answer(text)
            await message.answer("Mavzuni tanlang:", reply_markup=app.get_topics_keyboard(key))

    # ---------- profil va admin ----------
    @router.message(Command("profil"))
    async def profile(message: types.Message):
        p = get_profile(message.from_user.id)
        if not p:
            await message.answer("Siz hali ro'yxatdan o'tmagansiz. /start yozing.")
            return
        text = f"👤 {p['first']} {p['last']}\n🎓 {p['grade']}-sinf"
        if p["school"]:
            text += f"\n🏫 {p['school']}"
        text += "\n\nMa'lumot xato bo'lsa, administratorga yozing."
        await message.answer(text)

    @router.message(Command("setgrade"))
    async def setgrade(message: types.Message):
        if not app.ADMIN_ID or message.from_user.id != app.ADMIN_ID:
            return
        parts = (message.text or "").split()
        if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit() or int(parts[2]) not in GRADES:
            await message.answer("Format: /setgrade <user_id> <5-11>")
            return
        uid, n = int(parts[1]), int(parts[2])
        p = get_profile(uid)
        if not p:
            await message.answer("Bu foydalanuvchi ro'yxatdan o'tmagan.")
            return
        save_profile(uid, p["first"], p["last"], n, p["school"])
        app.update_user(uid, grade=GRADES[n])
        await message.answer(f"✅ {uid} endi {n}-sinfda.")

    return router
