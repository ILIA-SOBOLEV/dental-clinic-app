"""Telegram-бот онлайн-записи. Пишет в ту же базу dental.db, что и программа клиники."""
import asyncio
import os
from datetime import date, datetime

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from dotenv import load_dotenv

import db

load_dotenv()
bot = Bot(token=os.getenv("BOT_TOKEN"))
ADMIN_ID = int(os.getenv("ADMIN_ID"))
dp = Dispatcher()

WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


class Booking(StatesGroup):
    name = State()   # ждём ФИО
    phone = State()  # ждём телефон


def kb(rows):
    """Список (текст, метка) -> клавиатура с кнопками в столбик."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d)] for t, d in rows]
    )


def active_doctors():
    with db.get_conn() as conn:
        return conn.execute("SELECT id, name FROM doctors WHERE active = 1 ORDER BY name").fetchall()


def doctor_name(doc_id):
    with db.get_conn() as conn:
        row = conn.execute("SELECT name FROM doctors WHERE id = ?", (doc_id,)).fetchone()
    return row["name"] if row else "—"


def nice_day(day):
    """'2026-12-03' -> 'Чт 03.12'"""
    d = date.fromisoformat(day)
    return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}"


async def show_days(message, doc_id, text="Выберите дату:"):
    days = db.suggest(doc_id, date.today().isoformat(), days_ahead=14)[:7]
    if not days:
        await message.answer("К этому врачу на ближайшие две недели всё занято 😔\nВыберите другого: /start")
        return
    rows = [(nice_day(d), f"day:{doc_id}:{d}") for d, _ in days]
    await message.answer(text, reply_markup=kb(rows))


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    docs = active_doctors()
    if not docs:
        await message.answer("Онлайн-запись временно недоступна. Позвоните нам, пожалуйста.")
        return
    await message.answer(
        "Здравствуйте! Я бот записи в стоматологию 🦷\nВыберите врача:",
        reply_markup=kb([(d["name"], f"doc:{d['id']}") for d in docs]),
    )


@dp.callback_query(F.data.startswith("doc:"))
async def choose_doctor(callback: CallbackQuery):
    doc_id = int(callback.data.split(":")[1])
    await show_days(callback.message, doc_id)
    await callback.answer()


@dp.callback_query(F.data.startswith("day:"))
async def choose_day(callback: CallbackQuery):
    _, doc_id, day = callback.data.split(":")
    doc_id = int(doc_id)
    free = []
    for d, times in db.suggest(doc_id, day, days_ahead=1):
        if d == day:
            free = times
    if not free:
        await show_days(callback.message, doc_id, "На этот день время уже разобрали 😔\nВыберите другую дату:")
    else:
        # двоеточие у нас разделитель в метке, поэтому 10:00 кладём как 1000
        rows = [(t, f"time:{doc_id}:{day}:{t.replace(':', '')}") for t in free]
        await callback.message.answer(f"{nice_day(day)}. Выберите время:", reply_markup=kb(rows))
    await callback.answer()


@dp.callback_query(F.data.startswith("time:"))
async def choose_time(callback: CallbackQuery, state: FSMContext):
    _, doc_id, day, hm = callback.data.split(":")
    await state.update_data(doc_id=int(doc_id), day=day, time=f"{hm[:2]}:{hm[2:]}")
    await state.set_state(Booking.name)
    await callback.message.answer("Напишите, пожалуйста, фамилию и имя.\nНапример: Иванова Анна")
    await callback.answer()


@dp.message(Booking.name)
async def get_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if len(name.split()) < 2:
        await message.answer("Нужны фамилия и имя через пробел. Например: Иванова Анна")
        return
    await state.update_data(name=name)
    await state.set_state(Booking.phone)
    keyboard = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Отправить мой номер", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer("Ваш номер телефона: нажмите кнопку ниже или напишите номер.", reply_markup=keyboard)


@dp.message(Booking.phone)
async def get_phone(message: Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else (message.text or "").strip()
    if len(db._digits(phone)) < 10:
        await message.answer("Похоже, в номере не хватает цифр. Напишите номер полностью, например +7 900 123-45-67")
        return
    data = await state.get_data()
    await state.clear()

    patient_id = db.find_or_create_patient(data["name"], phone)
    ok = db.book(data["doc_id"], data["day"], data["time"], data["name"], phone,
                 patient_id, source="telegram", tg_id=message.from_user.id)
    if not ok:  # пока клиент вводил данные, это время успел занять другой
        await message.answer("Извините, это время только что заняли 😔", reply_markup=ReplyKeyboardRemove())
        await show_days(message, data["doc_id"], "Выберите другую дату:")
        return

    text = (
        f"Врач: {doctor_name(data['doc_id'])}\n"
        f"Дата: {nice_day(data['day'])}\n"
        f"Время: {data['time']}\n"
        f"Пациент: {data['name']}\n"
        f"Телефон: {phone}"
    )
    await message.answer("✅ Вы записаны!\n\n" + text + "\n\nЖдём вас! Накануне пришлём напоминание.\n"
                         "Ваши записи: /my", reply_markup=ReplyKeyboardRemove())
    await bot.send_message(ADMIN_ID, "🔔 Новая запись из Telegram\n\n" + text)


# ---------- Мои записи, подтверждение и отмена ----------

def appointment_text(a):
    return f"{nice_day(a['day'])} в {a['time']}, врач {a['doctor'] or '—'}"


@dp.message(Command("my"))
async def my_appointments(message: Message):
    rows = db.tg_appointments(message.from_user.id)
    if not rows:
        await message.answer("У вас нет предстоящих записей. Записаться: /start")
        return
    for a in rows:
        mark = " ✅" if a["confirmed"] else ""
        await message.answer(appointment_text(a) + mark,
                             reply_markup=kb([("❌ Отменить запись", f"cancel:{a['id']}")]))


@dp.callback_query(F.data.startswith("confirm:"))
async def confirm(callback: CallbackQuery):
    aid = int(callback.data.split(":")[1])
    a = db.tg_get(aid, callback.from_user.id)
    if not a:
        await callback.answer("Запись не найдена", show_alert=True)
        return
    db.tg_confirm(aid, callback.from_user.id)
    await callback.message.edit_text(f"✅ Спасибо! Ждём вас: {appointment_text(a)}")
    await callback.answer()


@dp.callback_query(F.data.startswith("cancel:"))
async def cancel(callback: CallbackQuery):
    aid = int(callback.data.split(":")[1])
    a = db.tg_get(aid, callback.from_user.id)
    if not a:
        await callback.answer("Запись уже отменена", show_alert=True)
        return
    db.tg_cancel(aid, callback.from_user.id)
    await callback.message.edit_text(f"Запись отменена: {appointment_text(a)}\nЗаписаться снова: /start")
    await bot.send_message(ADMIN_ID, f"❌ Пациент отменил запись\n\n{a['name']}, {a['phone']}\n{appointment_text(a)}")
    await callback.answer()


# ---------- Напоминания накануне ----------

REMIND_FROM, REMIND_TO = 10, 20   # отправляем днём, не ночью


async def send_reminders():
    """Один проход: отправить напоминания о завтрашних записях."""
    if not REMIND_FROM <= datetime.now().hour < REMIND_TO:
        return 0
    sent = 0
    for a in db.due_reminders():
        try:
            await bot.send_message(
                a["tg_id"],
                f"🔔 Напоминаем: завтра у вас приём в стоматологии\n{appointment_text(a)}",
                reply_markup=kb([("✅ Подтверждаю", f"confirm:{a['id']}"),
                                 ("❌ Отменить", f"cancel:{a['id']}")]),
            )
            sent += 1
        except TelegramAPIError as e:      # например, пациент заблокировал бота
            print("Не удалось отправить напоминание:", e)
        db.mark_reminded(a["id"])          # отмечаем в любом случае, чтобы не слать повторно
    return sent


async def reminder_loop():
    while True:
        try:
            await send_reminders()
        except Exception as e:             # ошибка в напоминаниях не должна ронять бота
            print("Ошибка напоминаний:", e)
        await asyncio.sleep(600)           # проверяем каждые 10 минут


async def main():
    db.init_db()
    asyncio.create_task(reminder_loop())
    print("Бот записи запущен (напоминания включены)")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
