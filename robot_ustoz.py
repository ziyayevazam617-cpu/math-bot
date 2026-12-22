"""3-qadam: /robot (Robotga ustoz bo'l)  va  4-qadam: /test (Bilim xaritasi)."""
import itertools
import random
import sqlite3

from aiogram import Router, types, F as Filter
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup

from kasr_ustoz import add_or_sub, compare, part_of_number, ADD_SUB, COMPARE, PART

LEVELS = [(0, "Bolakay Robot 🤖"), (5, "Shogird Robot 🧒🤖"), (15, "Usta Robot 🛠️🤖"), (30, "Alloma Robot 🎓🤖")]
TOPIC_NAMES = {ADD_SUB: "Kasrlarni qo'shish va ayirish", COMPARE: "Kasrlarni solishtirish", PART: "Sonning kasr qismi"}


def robot_level(xp):
    name = LEVELS[0][1]
    for need, title in LEVELS:
        if xp >= need:
            name = title
    return name


def build_router(app):
    router = Router()
    robots, tests = {}, {}
    ids = itertools.count(random.randint(1, 10**6))

    # ---------- umumiy yordamchilar ----------
    def xp_get(user_id):
        conn = sqlite3.connect(app.DB_NAME)
        conn.execute("CREATE TABLE IF NOT EXISTS robot_xp (user_id INTEGER PRIMARY KEY, xp INTEGER NOT NULL DEFAULT 0)")
        row = conn.execute("SELECT xp FROM robot_xp WHERE user_id=?", (user_id,)).fetchone()
        conn.close()
        return row[0] if row else 0

    def xp_add(user_id, delta):
        xp_get(user_id)
        conn = sqlite3.connect(app.DB_NAME)
        conn.execute("INSERT INTO robot_xp (user_id, xp) VALUES (?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET xp = xp + excluded.xp", (user_id, delta))
        conn.commit()
        conn.close()

    def record(user_id, first_name, topic, text, answer, correct):
        user = app.get_user(user_id, first_name)
        app.log_daily_answer(user_id, correct)
        if correct:
            app.update_user(user_id, correct=user["correct"] + 1)
            app.update_topic_stat(user_id, topic, correct_delta=1)
            app.add_weekly_correct(user_id)
            app.update_streak(user_id)
        else:
            app.update_user(user_id, wrong=user["wrong"] + 1)
            app.update_topic_stat(user_id, topic, wrong_delta=1)
            app.log_mistake(user_id, topic, text, answer)
            app.schedule_review(user_id, topic, stage=0)

    # ---------- /robot ----------
    def new_robot_round(user_id):
        for _ in range(50):
            q = random.choice([add_or_sub, part_of_number])()
            wrong = [(v, why) for v, why in q["options"] if why and not why.startswith("Hisobda adashish")]
            if len(wrong) >= 3:
                break
        robot_val, robot_why = random.choice(wrong)
        reasons = [why for _, why in wrong]
        random.shuffle(reasons)
        s = dict(id=str(next(ids)), q=q, robot_val=robot_val, robot_why=robot_why, reasons=reasons,
                 stage="why", errors=0, note="", wrong_tried=set(), xp_gain=0)
        robots[user_id] = s
        return s

    def robot_view(user_id, s):
        xp = xp_get(user_id)
        head = f"{robot_level(xp)}  ·  ⭐ {xp}\n\n{s['q']['text']}\n\n🤖 Robot javobi: {s['robot_val']}"
        rows = []
        if s["stage"] == "why":
            text = head + "\n\nRobot adashibdi. Nega adashdi?\n\n"
            text += "\n".join(f"{i + 1}) {r}" for i, r in enumerate(s["reasons"]))
            for i in range(len(s["reasons"])):
                if i not in s["wrong_tried"]:
                    rows.append(Btn(text=str(i + 1), callback_data=f"r:{s['id']}:w{i}"))
            rows = [rows]
        elif s["stage"] == "ans":
            text = head + "\n\nEndi robotga to'g'ri javobni o'rgating 👇"
            rows = [[Btn(text=v, callback_data=f"r:{s['id']}:a{i}")]
                    for i, (v, _) in enumerate(s["q"]["options"])
                    if v != s["robot_val"] and i not in s["wrong_tried"]]
        else:
            text = head + f"\n\n✅ To'g'ri javob: {s['q']['answer']}"
            rows = [[Btn(text="➡️ Yana bir misol", callback_data=f"r:{s['id']}:n")]]
        if s["note"]:
            text += f"\n\n{s['note']}"
        return text, Markup(inline_keyboard=rows)

    @router.message(Command("robot"))
    async def robot_start(message: types.Message):
        app.get_user(message.from_user.id, message.from_user.first_name)
        uid = message.from_user.id
        text, kb = robot_view(uid, new_robot_round(uid))
        await message.answer(text, reply_markup=kb)

    @router.callback_query(Filter.data.startswith("r:"))
    async def robot_press(callback: types.CallbackQuery):
        uid = callback.from_user.id
        _, rid, action = callback.data.split(":")
        s = robots.get(uid)
        if not s or s["id"] != rid:
            await callback.answer("Bu o'yin eskirgan. /robot deb yozing.", show_alert=True)
            return
        q = s["q"]
        if action == "n":
            if s["stage"] != "done":
                await callback.answer()
                return
            s = new_robot_round(uid)
        elif s["stage"] == "done":
            await callback.answer()
            return
        elif action.startswith("w") and s["stage"] == "why":
            i = int(action[1:])
            if s["reasons"][i] == s["robot_why"]:
                s.update(stage="ans", wrong_tried=set(), note="✅ Topdingiz! Robot xatosini tushundi.")
            else:
                s["errors"] += 1
                s["wrong_tried"].add(i)
                s["note"] = "🌱 Hali emas. Robot qanday hisoblagan bo'lishi mumkin? Yana o'ylab ko'ring."
        elif action.startswith("a") and s["stage"] == "ans":
            i = int(action[1:])
            if q["options"][i][0] == q["answer"]:
                gain = 2 if s["errors"] == 0 else 1
                xp_add(uid, gain)
                record(uid, callback.from_user.first_name, q["topic"], q["text"], q["answer"], s["errors"] == 0)
                s.update(stage="done", note=f"🎉 Robot o'rgandi, rahmat ustoz! +{gain} ⭐")
            else:
                s["errors"] += 1
                s["wrong_tried"].add(i)
                s["note"] = "🌱 Robot buni sinab ko'rdi, lekin ishlamadi. Yana urinib ko'ring!"
        else:
            await callback.answer()
            return
        text, kb = robot_view(uid, s)
        await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()

    # ---------- /test (Bilim xaritasi) ----------
    def test_view(t):
        q = t["questions"][t["i"]]
        text = f"🧭 Bilim xaritasi  ·  {t['i'] + 1}/{len(t['questions'])}\n\n{q['text']}"
        rows = [[Btn(text=v, callback_data=f"d:{t['id']}:{j}")] for j, (v, _) in enumerate(q["options"])]
        return text, Markup(inline_keyboard=rows)

    def test_summary(t):
        by = {}
        for q, ok in zip(t["questions"], t["results"]):
            c = by.setdefault(q["topic"], [0, 0])
            c[0] += ok
            c[1] += 1
        lines, weak = [], []
        for topic, (ok, total) in by.items():
            icon = "🌟" if ok == total else "🌱"
            lines.append(f"{icon} {TOPIC_NAMES[topic]}: {ok}/{total}")
            if ok < total:
                weak.append(TOPIC_NAMES[topic])
        text = "🧭 Bilim xaritangiz tayyor!\n\n" + "\n".join(lines)
        if weak:
            text += "\n\nO'sish joylari: " + ", ".join(weak) + ".\nShu mavzularni /kasr va /robot bilan mashq qilamiz."
        else:
            text += "\n\nBarakalla, hammasi a'lo! /robot bilan mantiq o'yinlariga o'ting."
        return text

    @router.message(Command("test"))
    async def test_start(message: types.Message):
        app.get_user(message.from_user.id, message.from_user.first_name)
        questions = [add_or_sub() for _ in range(3)] + [compare() for _ in range(2)] + [part_of_number() for _ in range(3)]
        random.shuffle(questions)
        t = dict(id=str(next(ids)), questions=questions, i=0, results=[])
        tests[message.from_user.id] = t
        text, kb = test_view(t)
        await message.answer("Keling, qaysi mavzularda kuchli ekaningizni bilib olamiz. "
                             "Bu imtihon emas, faqat yo'l xaritasi 🧭\n\n" + text, reply_markup=kb)

    @router.callback_query(Filter.data.startswith("d:"))
    async def test_press(callback: types.CallbackQuery):
        uid = callback.from_user.id
        _, tid, j = callback.data.split(":")
        t = tests.get(uid)
        if not t or t["id"] != tid or t["i"] >= len(t["questions"]):
            await callback.answer("Bu test eskirgan. /test deb yozing.", show_alert=True)
            return
        q = t["questions"][t["i"]]
        ok = q["options"][int(j)][0] == q["answer"]
        record(uid, callback.from_user.first_name, q["topic"], q["text"], q["answer"], ok)
        t["results"].append(ok)
        t["i"] += 1
        if t["i"] >= len(t["questions"]):
            await callback.message.edit_text(test_summary(t))
        else:
            text, kb = test_view(t)
            await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()

    return router
