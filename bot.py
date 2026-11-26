"""
Бот для выдачи документов: клиент вводит номер заявки → получает готовый PDF.
Пример: заявление на возврат. Шаблон заполняется автоматически.

Переменные окружения:
  BOT_TOKEN  - токен от @BotFather
  OWNER_ID   - твой ID (только ты видишь все заявки)
  AGENCY_NAME, AGENCY_INN и т.д. - реквизиты агентства (опционально)
"""

import asyncio, io, os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

BOT_TOKEN = os.environ["BOT_TOKEN"]
OWNER_ID  = int(os.environ.get("OWNER_ID", "0"))

# Подставьте свои реквизиты в Variables (или оставьте примеры-заглушки)
AGENCY_NAME   = os.environ.get("AGENCY_NAME",   "ИП Иванов Иван Иванович")
AGENCY_INN    = os.environ.get("AGENCY_INN",    "000000000000")
AGENCY_OGRN   = os.environ.get("AGENCY_OGRN",   "000000000000000")
AGENCY_ADDR   = os.environ.get("AGENCY_ADDR",   "г. Москва, ул. Примерная, д. 1")
AGENCY_BANK   = os.environ.get("AGENCY_BANK",   "Ваш банк")
AGENCY_RS     = os.environ.get("AGENCY_RS",     "40802810000000000000")
AGENCY_BIK    = os.environ.get("AGENCY_BIK",    "044525000")

bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp  = Dispatcher()


class Refund(StatesGroup):
    order  = State()
    amount = State()
    reason = State()


def make_refund_pdf(order: str, amount: str, reason: str) -> bytes:
    buf = io.BytesIO()
    c   = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(w / 2, h - 80, "ZAЯВЛЕНИЕ o возврате денежных средств")

    c.setFont("Helvetica", 11)
    lines = [
        f"Прошу Вас произвести возврат в связи с отказом от тура по заявке N {order}.",
        f"Сумма к возврату: {amount} руб.",
        f"Основание: {reason}.",
        "",
        "Получатель: " + AGENCY_NAME,
        "ИНН: " + AGENCY_INN + "   ОГРНИП: " + AGENCY_OGRN,
        "Адрес: " + AGENCY_ADDR,
        "Банк: " + AGENCY_BANK,
        "Р/с: " + AGENCY_RS + "   БИК: " + AGENCY_BIK,
    ]
    y = h - 140
    for line in lines:
        c.drawString(72, y, line)
        y -= 20

    c.setFont("Helvetica", 10)
    from datetime import date
    c.drawString(72, 100, f"Дата: {date.today().strftime('%d.%m.%Y')}")
    c.drawString(72, 80,  "Подпись: ____________________")

    c.save()
    return buf.getvalue()


@dp.message(CommandStart())
async def start(msg: types.Message):
    kb = types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="📄 Заявление на возврат")]],
        resize_keyboard=True,
    )
    await msg.answer("Выбери нужный документ:", reply_markup=kb)


@dp.message(F.text == "📄 Заявление на возврат")
async def refund_start(msg: types.Message, state: FSMContext):
    await state.set_state(Refund.order)
    await msg.answer("Введи номер заявки (например, КМ159069):")


@dp.message(Refund.order)
async def refund_order(msg: types.Message, state: FSMContext):
    await state.update_data(order=msg.text.strip())
    await state.set_state(Refund.amount)
    await msg.answer("Сумма возврата (рублей):")


@dp.message(Refund.amount)
async def refund_amount(msg: types.Message, state: FSMContext):
    await state.update_data(amount=msg.text.strip())
    await state.set_state(Refund.reason)
    await msg.answer("Основание (например: отмена круиза):")


@dp.message(Refund.reason)
async def refund_done(msg: types.Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    pdf = make_refund_pdf(data["order"], data["amount"], msg.text.strip())
    fname = f"Zayavlenie_{data['order']}.pdf"
    await msg.answer_document(
        types.BufferedInputFile(pdf, filename=fname),
        caption=f"Заявка {data['order']}, сумма {data['amount']} руб.",
    )


async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
