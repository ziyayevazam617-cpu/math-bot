"""5-qadam: /yol - Ipak yo'li xaritasi (5-sinf kasrlari)."""
import itertools
import random
import sqlite3

from aiogram import Router, types, F as Filter
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup

from kasr_ustoz import add_or_sub, compare, part_of_number

QUESTIONS_PER_CITY = 5
CITIES = [
    dict(name="Toshkent", icon="🏙️", task="Sonning kasr qismi", makers=[part_of_number],
         story="Karvon Toshkentdan yo'lga chiqdi. Savdogarlar ham yuklarni teng ulushlarga bo'lib olishdi, siz ham shunday qildingiz!"),
    dict(name="Samarqand", icon="🕌", task="Kasrlarni solishtirish", makers=[compare],
         story="Samarqandda Mirzo Ulug'bek yulduzlarni kuzatish uchun rasadxona qurdirgan. Aniq kuzatish uchun aniq solishtirish kerak, siz buni uddaladingiz!"),
    dict(name="Buxoro", icon="🕍", task="Kasrlarni qo'shish va ayirish", makers=[add_or_sub],
         story="Buxoro yaqinida tug'ilgan Ibn Sino tabib va olim bo'lgan. Dori miqdorini aniq o'lchash ham kasrlarsiz bo'lmaydi!"),
    dict(name="Xiva", icon="🏰", task="Bosh sinov: hammasi aralash", makers=[add_or_sub, compare, part_of_number],
         story="Xorazmlik al-Xorazmiy kitobidan \"algebra\" so'zi, uning ismidan esa \"algoritm\" so'zi kelib chiqqan. Endi siz ham uning shogirdisiz!"),
]


def stars_for(correct):
    return 3 if correct >= 5 else 2 if correct == 4 else 1 if correct == 3 else 0


def build_router(app):
    router = Router()
    sessions = {}
    ids = itertools.count(random.randint(1, 10**6))

    # ---------- progress (baza) ----------
    def progress(user_id):
        conn = sqlite3.connect(app.DB_NAME)
        conn.execute("CREATE TABLE IF NOT EXISTS road_progress (user_id INTEGER, city INTEGER, stars INTEGER, PRIMARY KEY (user_id, city))")
        rows = conn.execute("SELECT city, stars FROM road_progress WHERE user_id=?", (user_id,)).fetchall()
        conn.close()
        return dict(rows)

    def save_stars(user_id, city, stars):
        progress(user_id)
        conn = sqlite3.connect(app.DB_NAME)
        conn.execute("INSERT INTO road_progress (user_id, city, stars) VALUES (?, ?, ?) "
                     "ON CONFLICT(user_id, city) DO UPDATE SET stars = MAX(stars, excluded.stars)", (user_id, city, stars))
        conn.commit()
        conn.close()

    def unlocked(prog, i):
        return i == 0 or prog.get(i - 1, 0) >= 1

    def map_view(user_id):
        prog = progress(user_id)
        lines, rows = ["🗺️ Buyuk Ipak yo'li\n"], []
        for i, c in enumerate(CITIES):
            if unlocked(prog, i):
                st = prog.get(i, 0)
                mark = "⭐" * st + "☆" * (3 - st)
                lines.append(f"{c['icon']} {c['name']}: {c['task']}  {mark}")
                rows.append([Btn(text=f"{c['icon']} {c['name']}", callback_data=f"y:m:c{i}")])
            else:
                lines.append(f"🔒 {c['name']}")
        if all(prog.get(i, 0) >= 1 for i in range(len(CITIES))):
            lines.append("\n🏆 Siz butun yo'lni bosib o'tdingiz, Ipak yo'li ustasi!")
        else:
            lines.append("\nKeyingi shaharni ochish uchun hozirgisidan kamida 1 ⭐ oling.")
        return "\n".join(lines), Markup(inline_keyboard=rows)

    # ---------- savol ----------
    def new_question(s):
        q = random.choice(CITIES[s["city"]]["makers"])()
        s.update(q=q, level=0, tried=set(), done=False, recorded=False, note="", clean=True)

    def q_view(s):
        c, q = CITIES[s["city"]], s["q"]
        names = ["💡 Ishora", "👣 Birinchi qadam", "📖 To'liq yechim"]
        text = f"{c['icon']} {c['name']}  ·  savol {s['n'] + 1}/{QUESTIONS_PER_CITY}\n\n{q['text']}"
        for i in range(s["level"]):
            text += f"\n\n{names[i]}: {q['hints'][i]}"
        if s["note"]:
            text += f"\n\n{s['note']}"
        if s["done"]:
            return text, Markup(inline_keyboard=[[Btn(text="➡️ Davom etamiz", callback_data=f"y:{s['id']}:n")]])
        rows = [[Btn(text=v, callback_data=f"y:{s['id']}:a{i}")] for i, (v, _) in enumerate(q["options"]) if i not in s["tried"]]
        if s["level"] < 3:
            rows.append([Btn(text=names[s["level"]], callback_data=f"y:{s['id']}:h")])
        return text, Markup(inline_keyboard=rows)

    def record(user_id, first_name, q, correct):
        user = app.get_user(user_id, first_name)
        app.log_daily_answer(user_id, correct)
        if correct:
            app.update_user(user_id, correct=user["correct"] + 1)
            app.update_topic_stat(user_id, q["topic"], correct_delta=1)
            app.add_weekly_correct(user_id)
            app.update_streak(user_id)
        else:
            app.update_user(user_id, wrong=user["wrong"] + 1)
            app.update_topic_stat(user_id, q["topic"], wrong_delta=1)
            app.log_mistake(user_id, q["topic"], q["text"], q["answer"])
            app.schedule_review(user_id, q["topic"], stage=0)

    def finish_view(user_id, s):
        c = CITIES[s["city"]]
        stars = stars_for(s["correct"])
        save_stars(user_id, s["city"], stars)
        head = f"{c['icon']} {c['name']}: {s['correct']}/{QUESTIONS_PER_CITY} savol to'g'ri  {'⭐' * stars}{'☆' * (3 - stars)}\n\n"
        if stars:
            text = head + "🎉 Karvon yo'lini davom ettiradi!\n\n📜 " + c["story"]
            if s["city"] + 1 < len(CITIES):
                text += f"\n\n🔓 Ochildi: {CITIES[s['city'] + 1]['name']}"
        else:
            text = head + "🌱 Karvon bir oz dam oladi. Yana bir bor urinib ko'ring, bu safar ishora va qadamlardan foydalaning!"
        return text, Markup(inline_keyboard=[[Btn(text="🗺️ Xaritaga qaytish", callback_data="y:m:map")]])

    # ---------- handlerlar ----------
    @router.message(Command("yol"))
    async def road(message: types.Message):
        app.get_user(message.from_user.id, message.from_user.first_name)
        text, kb = map_view(message.from_user.id)
        await message.answer(text, reply_markup=kb)

    @router.callback_query(Filter.data.startswith("y:"))
    async def press(callback: types.CallbackQuery):
        uid = callback.from_user.id
        _, key, action = callback.data.split(":")
        if key == "m":
            if action == "map":
                text, kb = map_view(uid)
            else:
                city = int(action[1:])
                if not unlocked(progress(uid), city):
                    await callback.answer("Bu shahar hali yopiq 🔒", show_alert=True)
                    return
                s = dict(id=str(next(ids)), city=city, n=0, correct=0)
                new_question(s)
                sessions[uid] = s
                text, kb = q_view(s)
            await callback.message.edit_text(text, reply_markup=kb)
            await callback.answer()
            return

        s = sessions.get(uid)
        if not s or s["id"] != key:
            await callback.answer("Bu savol eskirgan. /yol deb yozing.", show_alert=True)
            return
        q = s["q"]
        if action == "n":
            if not s["done"]:
                await callback.answer()
                return
            s["n"] += 1
            if s["n"] >= QUESTIONS_PER_CITY:
                text, kb = finish_view(uid, s)
                sessions.pop(uid, None)
                await callback.message.edit_text(text, reply_markup=kb)
                await callback.answer()
                return
            new_question(s)
        elif s["done"]:
            await callback.answer()
            return
        elif action == "h":
            s["level"] = min(3, s["level"] + 1)
        else:
            i = int(action[1:])
            value, why = q["options"][i]
            if value == q["answer"]:
                if s["clean"] and s["level"] < 3:
                    s["correct"] += 1
                    record(uid, callback.from_user.first_name, q, True)
                elif s["clean"]:
                    record(uid, callback.from_user.first_name, q, False)
                s.update(done=True, note=f"✅ Barakalla! To'g'ri javob: {value}")
            else:
                if s["clean"]:
                    record(uid, callback.from_user.first_name, q, False)
                s["clean"] = False
                s["tried"].add(i)
                s["note"] = f"🌱 Hali emas. {why}\nYana bir urinib ko'ring!"
        text, kb = q_view(s)
        await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()

    return router
