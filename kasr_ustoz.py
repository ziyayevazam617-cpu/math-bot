"""5-sinf kasrlari: aqlli variantlar va 3 pog'onali yordam. Buyruq: /kasr"""
import itertools
import random
from fractions import Fraction as F
from math import lcm

from aiogram import Router, types, F as Filter
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup

ADD_SUB = "fraction_add_sub5_professional"
COMPARE = "compare_fractions5_professional"
PART = "fraction5_professional"


def _build(topic, text, answer, mistakes, hints):
    """mistakes: [(variant, izoh)]. To'g'ri javobga teng yoki takror variantlar tashlanadi."""
    options = {str(answer): None}
    for value, why in mistakes:
        if value > 0 and str(value) not in options and len(options) < 4:
            options[str(value)] = why
    step = F(1, answer.denominator)
    k = 1
    while len(options) < 4:
        options.setdefault(str(answer + k * step), "Hisobda adashish bor. Har bir qadamni qayta tekshiring.")
        k += 1
    items = list(options.items())
    random.shuffle(items)
    return {"topic": topic, "text": text, "answer": str(answer), "options": items, "hints": hints}


def _pair():
    while True:
        b, d = random.sample([2, 3, 4, 5, 6, 8, 10], 2)
        x, y = F(random.randint(1, b - 1), b), F(random.randint(1, d - 1), d)
        if x != y and x.denominator != y.denominator:
            return x, y


def add_or_sub():
    x, y = _pair()
    plus = random.random() < 0.5
    if not plus and x < y:
        x, y = y, x
    a, b, c, d = x.numerator, x.denominator, y.numerator, y.denominator
    m = lcm(b, d)
    a2, c2 = a * m // b, c * m // d
    sign = "+" if plus else "−"
    top = a + c if plus else a - c
    mistakes = []
    bottom = b + d if plus else abs(b - d)
    mistakes.append((F(abs(top), bottom),
                     f"Maxrajlar ham {'qo‘shib' if plus else 'ayirib'} yuborildi. Maxraj bo'laklarning kattaligini bildiradi, avval ularni bir xil qiling."))
    mistakes.append((F(abs(top), m),
                     "Umumiy maxraj topildi, lekin suratlar kengaytirilmadi."))
    mistakes.append((abs(x - y) if plus else x + y,
                     "Amal almashib ketdi. Ishoraga yana bir qarang."))
    result = x + y if plus else x - y
    hints = [
        "Bo'laklarning kattaligi har xil. Ularni to'g'ridan-to'g'ri qo'shib yoki ayirib bo'ladimi?",
        f"Umumiy maxraj {m}. {x} = {a2}/{m}, {y} = ?/{m}",
        f"{x} = {a2}/{m}, {y} = {c2}/{m}. {a2}/{m} {sign} {c2}/{m} = {result}",
    ]
    return _build(ADD_SUB, f"{x} {sign} {y} = ?  (qisqartirilgan javobni tanlang)", result, mistakes, hints)


def compare():
    x, y = _pair()
    big, small = max(x, y), min(x, y)
    m = lcm(x.denominator, y.denominator)
    why = "Faqat surat yoki maxrajga qarash yetmaydi. Ikkalasini umumiy maxrajga keltirib solishtiring."
    options = [(str(big), None), (str(small), why), ("Ular teng", why)]
    random.shuffle(options)
    hints = [
        "Bir xil pitsani har xil sondagi bo'lakka bo'lsak, bo'laklar kattaligi bir xil bo'ladimi?",
        f"Ikkala kasrni {m} maxrajga keltiring.",
        f"{x} = {x.numerator * m // x.denominator}/{m}, {y} = {y.numerator * m // y.denominator}/{m}. Kattasi: {big}",
    ]
    return {"topic": COMPARE, "text": f"Qaysi biri katta: {x} yoki {y}?", "answer": str(big),
            "options": options, "hints": hints}


def part_of_number():
    n = random.choice([3, 4, 5, 6, 8])
    k = random.randint(2, n - 1)
    one = random.randint(3, 12)
    total, result = n * one, k * one
    mistakes = [
        (F(one), f"Bu faqat bitta ulush (1/{n}). Sizga {k} ta ulush kerak."),
        (F(total - result), "Bu qolgan qism. Savolda nima so'ralganini qayta o'qing."),
        (F(total, k), "Son suratga bo'lib yuborildi. Avval maxrajga bo'linadi."),
    ]
    hints = [
        f"Butun {n} ta teng qismga bo'lingan. Bitta qismda nechta olma bor?",
        f"{total} : {n} = {one}. Endi nechta qism kerak?",
        f"{total} : {n} = {one}, {one} × {k} = {result}",
    ]
    return _build(PART, f"Savatda {total} ta olma bor. Uning {k}/{n} qismi nechta olma?",
                  F(result), mistakes, hints)


MAKERS = [add_or_sub, add_or_sub, compare, part_of_number]


def build_router(app):
    """app - asosiy bot moduli (statistika funksiyalari shundan olinadi)."""
    router = Router()
    sessions = {}
    ids = itertools.count(random.randint(1, 10**6))

    def new_question(user_id):
        q = random.choice(MAKERS)()
        q.update(id=str(next(ids)), level=0, tried=set(), recorded=False, done=False, note="")
        sessions[user_id] = q
        return q

    def view(q):
        text = f"🍰 Kasrlar ustaxonasi\n\n{q['text']}"
        names = ["💡 Ishora", "👣 Birinchi qadam", "📖 To'liq yechim"]
        for i in range(q["level"]):
            text += f"\n\n{names[i]}: {q['hints'][i]}"
        if q["note"]:
            text += f"\n\n{q['note']}"
        rows = []
        if q["done"]:
            rows.append([Btn(text="➡️ Keyingi savol", callback_data=f"k:{q['id']}:n")])
        else:
            for i, (value, _) in enumerate(q["options"]):
                if i not in q["tried"]:
                    rows.append([Btn(text=value, callback_data=f"k:{q['id']}:a{i}")])
            if q["level"] < 3:
                rows.append([Btn(text=names[q["level"]], callback_data=f"k:{q['id']}:h")])
        return text, Markup(inline_keyboard=rows)

    def record(user_id, first_name, q, correct):
        # Har bir savol statistikaga faqat bir marta, birinchi urinish bo'yicha yoziladi
        if q["recorded"]:
            return
        q["recorded"] = True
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

    @router.message(Command("kasr"))
    async def start(message: types.Message):
        app.get_user(message.from_user.id, message.from_user.first_name)
        text, keyboard = view(new_question(message.from_user.id))
        await message.answer(text, reply_markup=keyboard)

    @router.callback_query(Filter.data.startswith("k:"))
    async def press(callback: types.CallbackQuery):
        user_id = callback.from_user.id
        _, qid, action = callback.data.split(":")
        q = sessions.get(user_id)
        if not q or q["id"] != qid:
            await callback.answer("Bu savol eskirgan. /kasr deb yozing.", show_alert=True)
            return
        if action == "n":
            if not q["done"]:
                await callback.answer()
                return
            q = new_question(user_id)
        elif q["done"]:
            await callback.answer()
            return
        elif action == "h":
            q["level"] = min(3, q["level"] + 1)
        else:
            i = int(action[1:])
            value, why = q["options"][i]
            if value == q["answer"]:
                # To'liq yechimni ko'rgandan keyingi javob hisobga qo'shilmaydi
                if q["level"] < 3:
                    record(user_id, callback.from_user.first_name, q, True)
                q["done"] = True
                q["note"] = f"✅ Barakalla! To'g'ri javob: {value}"
            else:
                record(user_id, callback.from_user.first_name, q, False)
                q["tried"].add(i)
                q["note"] = f"🌱 Hali emas. {why}\nYana bir urinib ko'ring!"
        text, keyboard = view(q)
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer()

    return router
