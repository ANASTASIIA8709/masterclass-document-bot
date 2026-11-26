"""
Бот-генератор документов.
Участник определяет свои типы документов в словаре DOCUMENTS:
каждый тип — это название, список полей и текстовый шаблон.
Бот собирает данные через диалог и генерирует PDF.

Переменные окружения:
  BOT_TOKEN  — токен от @BotFather
  OWNER_ID   — твой Telegram ID (только ты работаешь с ботом)

  Реквизиты (подставляются в шаблоны документов):
  AGENCY_NAME  — название ИП или ООО
  AGENCY_INN   — ИНН
  AGENCY_OGRN  — ОГРНИП или ОГРН
  AGENCY_ADDR  — адрес
  AGENCY_BANK  — название банка
  AGENCY_RS    — расчётный счёт
  AGENCY_BIK   — БИК
"""

import asyncio, io, os
from datetime import date as Date
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

BOT_TOKEN = os.environ["BOT_TOKEN"]
OWNER_ID  = int(os.environ.get("OWNER_ID", "0"))

# Реквизиты агентства — заполняются из переменных Railway
AGENCY_NAME = os.environ.get("AGENCY_NAME", "ИП Иванов Иван Иванович")
AGENCY_INN  = os.environ.get("AGENCY_INN",  "000000000000")
AGENCY_OGRN = os.environ.get("AGENCY_OGRN", "000000000000000")
AGENCY_ADDR = os.environ.get("AGENCY_ADDR", "г. Москва, ул. Примерная, д. 1")
AGENCY_BANK = os.environ.get("AGENCY_BANK", "Ваш банк")
AGENCY_RS   = os.environ.get("AGENCY_RS",   "40802810000000000000")
AGENCY_BIK  = os.environ.get("AGENCY_BIK",  "044525000")


# ══════════════════════════════════════════════════════════════
# ДОКУМЕНТЫ — добавляй свои типы сюда
#
# Формат каждого документа:
#   "Название кнопки": {
#       "fields": [("Подсказка пользователю", "ключ"), ...],
#       "template": функция(data, today) → список строк текста
#   }
#
# В template data["ключ"] — то, что ввёл пользователь
# Реквизиты агентства доступны через глобальные переменные выше
# ══════════════════════════════════════════════════════════════

DOCUMENTS = {
    "📄 Заявление на возврат": {
        "fields": [
            ("Номер заявки", "order_id"),
            ("ФИО клиента", "client_name"),
            ("Сумма возврата (руб.)", "amount"),
            ("Причина отказа от тура", "reason"),
        ],
        "template": lambda data, today: [
            "ЗАЯВЛЕНИЕ О ВОЗВРАТЕ ДЕНЕЖНЫХ СРЕДСТВ",
            "",
            f"Дата: {today}",
            "",
            f"Прошу произвести возврат денежных средств по заявке № {data['order_id']}",
            f"клиенту: {data['client_name']}.",
            "",
            f"Сумма к возврату: {data['amount']} руб.",
            f"Основание: {data['reason']}.",
            "",
            "Агентство: " + AGENCY_NAME,
            "ИНН: " + AGENCY_INN + "   ОГРНИП: " + AGENCY_OGRN,
            "Адрес: " + AGENCY_ADDR,
            "Банк: " + AGENCY_BANK,
            "Р/с: " + AGENCY_RS + "   БИК: " + AGENCY_BIK,
        ]
    },

    "💳 Счёт на оплату": {
        "fields": [
            ("Номер счёта", "invoice_num"),
            ("ФИО клиента (плательщик)", "client_name"),
            ("Описание услуги", "service"),
            ("Сумма (руб.)", "amount"),
        ],
        "template": lambda data, today: [
            f"СЧЁТ НА ОПЛАТУ № {data['invoice_num']}",
            "",
            f"Дата: {today}",
            "",
            "Исполнитель: " + AGENCY_NAME,
            "ИНН: " + AGENCY_INN + "   ОГРНИП: " + AGENCY_OGRN,
            "Банк: " + AGENCY_BANK,
            "Р/с: " + AGENCY_RS + "   БИК: " + AGENCY_BIK,
            "",
            f"Плательщик: {data['client_name']}",
            "",
            f"Услуга: {data['service']}",
            "",
            f"ИТОГО К ОПЛАТЕ: {data['amount']} руб.",
        ]
    },

    # TODO: добавь свои типы документов по образцу выше
    # Например: "📋 Акт выполненных работ", "✉️ Гарантийное письмо" и т.д.
}


# ── PDF-генератор ────────────────────────────────────────────

def make_pdf(title: str, lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c   = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    # Заголовок
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(w / 2, h - 70, title)

    # Текст
    c.setFont("Helvetica", 11)
    y = h - 110
    for line in lines:
        if y < 60:
            c.showPage()
            c.setFont("Helvetica", 11)
            y = h - 60
        if line == "":
            y -= 8
            continue
        c.drawString(50, y, line)
        y -= 18

    c.save()
    return buf.getvalue()


# ── FSM ──────────────────────────────────────────────────────

class DocFlow(StatesGroup):
    choosing  = State()
    filling   = State()


# ── Бот ─────────────────────────────────────────────────────

bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp  = Dispatcher()


def only_owner(msg: types.Message) -> bool:
    return OWNER_ID == 0 or msg.from_user.id == OWNER_ID


def doc_keyboard():
    buttons = [[types.KeyboardButton(text=name)] for name in DOCUMENTS]
    return types.ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)


@dp.message(CommandStart())
async def cmd_start(msg: types.Message, state: FSMContext):
    if not only_owner(msg): return
    await state.set_state(DocFlow.choosing)
    await msg.answer(
        "Выбери тип документа:",
        reply_markup=doc_keyboard()
    )


@dp.message(DocFlow.choosing)
async def on_choose(msg: types.Message, state: FSMContext):
    name = msg.text
    if name not in DOCUMENTS:
        await msg.answer("Выбери документ из меню.")
        return
    doc = DOCUMENTS[name]
    await state.update_data(doc_name=name, field_index=0, answers={})
    await state.set_state(DocFlow.filling)
    first_prompt, _ = doc["fields"][0]
    await msg.answer(
        f"Создаём: <b>{name}</b>\n\n{first_prompt}:",
        reply_markup=types.ReplyKeyboardRemove()
    )


@dp.message(DocFlow.filling)
async def on_fill(msg: types.Message, state: FSMContext):
    data   = await state.get_data()
    name   = data["doc_name"]
    idx    = data["field_index"]
    answers = data["answers"]
    doc    = DOCUMENTS[name]
    fields = doc["fields"]

    # Сохраняем ответ
    _, key = fields[idx]
    answers[key] = msg.text
    idx += 1

    if idx < len(fields):
        # Следующий вопрос
        await state.update_data(field_index=idx, answers=answers)
        prompt, _ = fields[idx]
        await msg.answer(f"{prompt}:")
    else:
        # Все поля собраны — генерируем PDF
        await state.clear()
        today  = Date.today().strftime("%d.%m.%Y")
        lines  = doc["template"](answers, today)
        pdf    = make_pdf(name.lstrip("📄💳📋✉️ "), lines)

        await msg.answer_document(
            document=types.BufferedInputFile(pdf, filename="document.pdf"),
            caption=f"✅ {name} готово"
        )
        await msg.answer("Выбери следующий документ:", reply_markup=doc_keyboard())
        await state.set_state(DocFlow.choosing)


async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
