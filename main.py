import asyncio
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton, 
    InlineKeyboardMarkup, 
    KeyboardButton, 
    ReplyKeyboardMarkup, 
    ReplyKeyboardRemove
)

BOT_TOKEN = "8399861142:AAG1y76CXgPYx7JxuP6oCZgnERHITKBy_bc"
ADMIN_ID = 7327602083  

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Ma'lumotlar saqlanadigan xotira
users_db = set()
orders_db = []
products_db = []  
required_channels = []  # Majburiy obuna kanallari ro'yxati (masalan: [{"id": "@kanal_username", "title": "ARA Rasmiy"}])
subscription_guard = False  # Majburiy obuna holati (True - yoqilgan, False - o'chirilgan)

settings = {
    "card_number": "8600 0000 0000 0000 (Karta raqam kiritilmagan)"
}

# FSM Holatlari
class OrderState(StatesGroup):
    waiting_for_quantity = State()
    waiting_for_delivery_type = State()
    waiting_for_address = State()
    waiting_for_receipt = State()

class AdminState(StatesGroup):
    waiting_for_card = State()
    add_product_photo = State()
    add_product_name = State()
    add_product_price = State()
    add_channel = State()

# --- OBUNANI TEKSHIRISH FUNKSIYASI ---
async def check_user_subscriptions(user_id: int) -> list:
    """Foydalanuvchi obuna bo'lmagan kanallar ro'yxatini qaytaradi"""
    unsubscribed = []
    if not subscription_guard or not required_channels:
        return unsubscribed

    for ch in required_channels:
        try:
            member = await bot.get_chat_member(chat_id=ch["id"], user_id=user_id)
            if member.status in ["left", "kicked"]:
                unsubscribed.append(ch)
        except Exception as e:
            logging.error(f"Kanalni tekshirishda xatolik ({ch['id']}): {e}")
            # Agar bot kanalda admin bo'lmasa yoki kanal xato kiritilgan bo'lsa
            pass
    return unsubscribed

async def get_sub_keyboard(unsubscribed: list) -> InlineKeyboardMarkup:
    keyboard = []
    for ch in unsubscribed:
        # Telegram kanal havolasi
        ch_link = f"https://t.me/{ch['id'].replace('@', '')}"
        keyboard.append([InlineKeyboardButton(text=f"📢 {ch['title']}", url=ch_link)])
    
    keyboard.append([InlineKeyboardButton(text="✅ Obuna bo'ldim", callback_data="check_subscriptions")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ----------------- FOYDALANUVCHI /START -----------------
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    users_db.add(message.from_user.id)
    
    # Obunani tekshirish
    unsubscribed = await check_user_subscriptions(message.from_user.id)
    if unsubscribed:
        kb = await get_sub_keyboard(unsubscribed)
        await message.answer(
            "⚠️ **Botdan foydalanish uchun quyidagi kanallarga obuna bo'ling:**",
            parse_mode="Markdown",
            reply_markup=kb
        )
        return

    main_keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛍 Mahsulotlarni ko'rish")],
            [KeyboardButton(text="📞 Biz bilan aloqa")]
        ],
        resize_keyboard=True
    )
    
    await message.answer(
        f"Assalomu alaykum, {message.from_user.full_name}!\n"
        "ARA do'konimizga xush kelibsiz! Buyurtma berish uchun quyidagi **'🛍 Mahsulotlarni ko'rish'** tugmasini bosing.",
        parse_mode="Markdown",
        reply_markup=main_keyboard
    )

@dp.callback_query(F.data == "check_subscriptions")
async def check_sub_callback(callback: types.CallbackQuery):
    await callback.answer()
    unsubscribed = await check_user_subscriptions(callback.from_user.id)
    
    if unsubscribed:
        await callback.message.answer("❌ Siz hali barcha kanallarga obuna bo'lmadingiz! Iltimos, obuna bo'ling va qayta bosing.")
    else:
        await callback.message.delete()
        main_keyboard = ReplyKeyboardMarkup(
            keyboard=[
                [KeyboardButton(text="🛍 Mahsulotlarni ko'rish")],
                [KeyboardButton(text="📞 Biz bilan aloqa")]
            ],
            resize_keyboard=True
        )
        await callback.message.answer(
            "✅ Obuna tasdiqlandi! ARA do'konimizga xush kelibsiz!",
            reply_markup=main_keyboard
        )

# Foydalanuvchi "🛍 Mahsulotlarni ko'rish" tugmasini bossa
@dp.message(F.text == "🛍 Mahsulotlarni ko'rish")
async def show_all_products(message: types.Message):
    unsubscribed = await check_user_subscriptions(message.from_user.id)
    if unsubscribed:
        kb = await get_sub_keyboard(unsubscribed)
        await message.answer("⚠️ **Davom etish uchun kanallarga obuna bo'ling:**", reply_markup=kb)
        return

    if not products_db:
        await message.answer("Hozircha do'konda mahsulotlar mavjud emas.")
        return

    for prod in products_db:
        buy_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🛒 Xarid qilish", callback_data=f"buyprod_{prod['id']}")]
            ]
        )
        caption_text = (
            f"📌 **{prod['name']}**\n\n"
            f"💰 **Narxi:** {prod['price']:,} so'm"
        )
        await message.answer_photo(
            photo=prod['photo_id'],
            caption=caption_text,
            parse_mode="Markdown",
            reply_markup=buy_keyboard
        )

@dp.message(F.text == "📞 Biz bilan aloqa")
async def contact_info(message: types.Message):
    await message.answer("Savollar bo'yicha admin bilan bog'laning: @admin_username")


# ----------------- ADMIN PANEL (/admin) -----------------
@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("Siz admin emassiz!")
        return

    admin_keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Mahsulot qo'shish"), KeyboardButton(text="📢 Majburiy Obuna")],
            [KeyboardButton(text="📊 Statistika"), KeyboardButton(text="💳 Karta Raqam")],
            [KeyboardButton(text="📦 Barcha Buyurtmalar")]
        ],
        resize_keyboard=True
    )
    await message.answer("🛠 **Admin Panelga xush kelibsiz!**", parse_mode="Markdown", reply_markup=admin_keyboard)

# --- ADMIN: MAJBURIY OBUNA BOSHQARUVI ---
@dp.message(F.text == "📢 Majburiy Obuna")
async def manage_subscriptions(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    
    status = "🔴 O'chirilgan" if not subscription_guard else "🟢 Yoqilgan"
    channels_text = ""
    for ch in required_channels:
        channels_text += f"• {ch['title']} ({ch['id']})\n"
    if not channels_text:
        channels_text = "Hozircha kanallar yo'q."

    sub_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔴 O'chirish" if subscription_guard else "🟢 Yoqish", 
                    callback_data="toggle_guard"
                )
            ],
            [InlineKeyboardButton(text="➕ Kanal Qo'shish", callback_data="add_channel_gate")],
            [InlineKeyboardButton(text="🗑 Kanallarni Tozalash", callback_data="clear_channels")]
        ]
    )

    text = (
        f"📢 **MAJBURIY OBUNA SOZLAMALARI**\n\n"
        f"<b>Holati:</b> {status}\n\n"
        f"<b>Ulangan kanallar:</b>\n{channels_text}\n"
        f"📌 *Eslatma: Bot kanallarda ADMIN bo'lishi shart!*"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=sub_keyboard)

# Obunani Yoqish/O'chirish tugmasi
@dp.callback_query(F.data == "toggle_guard")
async def toggle_guard_callback(callback: types.CallbackQuery):
    global subscription_guard
    if callback.from_user.id != ADMIN_ID: return
    
    subscription_guard = not subscription_guard
    status_msg = "yoqildi 🟢" if subscription_guard else "o'chirildi 🔴"
    await callback.answer(f"Majburiy obuna {status_msg}")
    
    # Menyuni yangilash
    await callback.message.delete()
    await manage_subscriptions(callback.message)

# Kanallarni tozalash
@dp.callback_query(F.data == "clear_channels")
async def clear_channels_callback(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID: return
    required_channels.clear()
    await callback.answer("Barcha kanallar o'chirildi!")
    await callback.message.delete()
    await manage_subscriptions(callback.message)

# Kanal qo'shish jarayoni
@dp.callback_query(F.data == "add_channel_gate")
async def add_channel_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID: return
    await callback.answer()
    await callback.message.answer(
        "Kanal username'ini va nomini quyidagi formatda yuboring:\n\n"
        "`@kanal_username - Kanal Nomi`\n"
        "*(Masalan: @ara_rasmiy - ARA Rasmiy Kanal)*\n\n"
        "⚠️ Bot ushbu kanalda **ADMIN** qilinganiga ishonch hosil qiling!",
        parse_mode="Markdown"
    )
    await state.set_state(AdminState.add_channel)

@dp.message(AdminState.add_channel)
async def process_add_channel(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    try:
        parts = message.text.split("-")
        ch_id = parts[0].strip()
        ch_title = parts[1].strip() if len(parts) > 1 else ch_id

        if not ch_id.startswith("@"):
            await message.answer("⚠️ Kanal username `@` belgisi bilan boshlanishi kerak (masalan: `@ara_rasmiy`). Qayta kiriting:")
            return

        required_channels.append({"id": ch_id, "title": ch_title})
        await message.answer(f"✅ **{ch_title}** ({ch_id}) muvaffaqiyatli qo'shildi!")
        await state.clear()
    except Exception:
        await message.answer("⚠️ Xato format! Qayta kiriting:\nMasalan: `@ara_rasmiy - ARA Rasmiy`", parse_mode="Markdown")

# --- ADMIN: MAHSULOT QO'SHISH (FSM) ---
@dp.message(F.text == "➕ Mahsulot qo'shish")
async def start_add_product(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("📸 Mahsulotning **rasmini** yuboring:", parse_mode="Markdown")
    await state.set_state(AdminState.add_product_photo)

@dp.message(AdminState.add_product_photo, F.photo)
async def process_prod_photo(message: types.Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(prod_photo=photo_id)
    await message.answer("📝 Mahsulot **nomi**ni kiriting:")
    await state.set_state(AdminState.add_product_name)

@dp.message(AdminState.add_product_name)
async def process_prod_name(message: types.Message, state: FSMContext):
    await state.update_data(prod_name=message.text)
    await message.answer("💰 Mahsulot **narxi**ni faqat raqamlarda kiriting (masalan: 150000):")
    await state.set_state(AdminState.add_product_price)

@dp.message(AdminState.add_product_price)
async def process_prod_price(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("⚠️ Iltimos, narxni faqat raqam ko'rinishida yozing (masalan: 150000):")
        return

    price = int(message.text)
    data = await state.get_data()
    
    new_product = {
        "id": len(products_db) + 1,
        "photo_id": data["prod_photo"],
        "name": data["prod_name"],
        "price": price
    }
    products_db.append(new_product)

    await message.answer(
        f"✅ **Mahsulot muvaffaqiyatli qo'shildi!**\n\n"
        f"📌 **Nomi:** {new_product['name']}\n"
        f"💰 **Narxi:** {new_product['price']:,} so'm",
        parse_mode="Markdown"
    )
    await state.clear()

# --- ADMIN: BOSHQALAR ---
@dp.message(F.text == "📊 Statistika")
async def show_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    await message.answer(
        f"📈 **Bot statistikasi:**\n\n"
        f"👥 **Jami foydalanuvchilar:** {len(users_db)} kishi\n"
        f"🛍 **Mavjud mahsulotlar:** {len(products_db)} ta\n"
        f"🛒 **Jami buyurtmalar:** {len(orders_db)} ta\n"
        f"📢 **Obuna kanallari:** {len(required_channels)} ta\n"
        f"💳 **Hozirgi Karta:** `{settings['card_number']}`",
        parse_mode="Markdown"
    )

@dp.message(F.text == "💳 Karta Raqam")
async def change_card_start(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    await message.answer("Yangi karta raqami va ism-sharifni kiriting:\n*(Masalan: 8600 1234 5678 9012 - ESHMATOV T.)*", parse_mode="Markdown")
    await state.set_state(AdminState.waiting_for_card)

@dp.message(AdminState.waiting_for_card)
async def process_new_card(message: types.Message, state: FSMContext):
    settings["card_number"] = message.text
    await message.answer(f"✅ Karta raqami saqlandi:\n`{message.text}`", parse_mode="Markdown")
    await state.clear()

@dp.message(F.text == "📦 Barcha Buyurtmalar")
async def show_orders(message: types.Message):
    if message.from_user.id != ADMIN_ID: return
    if not orders_db:
        await message.answer("Hali buyurtmalar mavjud emas.")
        return

    text = "📋 **Buyurtmalar ro'yxati:**\n\n"
    for idx, order in enumerate(orders_db, 1):
        text += (
            f"**#{idx}-buyurtma:**\n"
            f"👤 Xaridor: {order['user_name']} (@{order['username']})\n"
            f"📦 Mahsulot: {order['product_name']}\n"
            f"🔢 Miqdori: {order['quantity']} dona\n"
            f"💰 Jami summa: {order['total_price']:,} so'm\n"
            f"🚚 Pochta: {order['delivery']}\n"
            f"📍 Manzil: {order['address']}\n"
            f"---------------------------\n"
        )
    await message.answer(text, parse_mode="Markdown")

# ----------------- XARID QILISH JARAYONI -----------------

# 1. "🛒 Xarid qilish" bosilganda -> Son so'raladi
@dp.callback_query(F.data.startswith("buyprod_"))
async def ask_quantity(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    prod_id = int(callback.data.split("_")[1])
    
    product = next((p for p in products_db if p["id"] == prod_id), None)
    if not product:
        await callback.message.answer("Ushbu mahsulot topilmadi.")
        return

    await state.update_data(product_name=product["name"], product_price=product["price"])
    
    await callback.message.answer(
        f"📦 **{product['name']}**\n\n"
        f"Iltimos, nechta xarid qilmoqchiligingizni **son ko'rinishida yozib jo'nating** (masalan: 1, 2, 5):",
        parse_mode="Markdown"
    )
    await state.set_state(OrderState.waiting_for_quantity)

# 2. Foydalanuvchi sonni yozib yuborganda -> BTS / UZpost
@dp.message(OrderState.waiting_for_quantity)
async def process_quantity(message: types.Message, state: FSMContext):
    if not message.text.isdigit() or int(message.text) <= 0:
        await message.answer("⚠️ Iltimos, faqat noldan katta **raqam** yozing (masalan: 1, 2, 5):")
        return

    quantity = int(message.text)
    data = await state.get_data()
    
    unit_price = data.get("product_price", 0)
    total_price = unit_price * quantity
    
    await state.update_data(quantity=quantity, total_price=total_price)

    delivery_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚚 BTS Express", callback_data="delivery_BTS Express"),
                InlineKeyboardButton(text="📬 UZpost", callback_data="delivery_UZpost")
            ]
        ]
    )
    
    await message.answer(
        f"Siz **{quantity} dona** kiritdingiz (Jami: **{total_price:,} so'm**).\n\n"
        f"Endi yetkazib berish xizmatini tanlang:",
        parse_mode="Markdown",
        reply_markup=delivery_keyboard
    )
    await state.set_state(OrderState.waiting_for_delivery_type)

# 3. Pochta turi -> Manzil
@dp.callback_query(OrderState.waiting_for_delivery_type, F.data.startswith("delivery_"))
async def process_delivery(callback: types.CallbackQuery, state: FSMContext):
    delivery_type = callback.data.split("_")[1]
    await state.update_data(delivery_type=delivery_type)
    await callback.answer()

    await callback.message.answer(
        f"**{delivery_type}** tanlandi.\n\n"
        f"📍 Yetkazib berish **manzilingiz va telefon raqamingizni** matn ko'rinishida yozib jo'nating:\n"
        f"*(Masalan: Toshkent sh., Chilonzor 9-daha, 12-uy. Tel: +998901234567)*",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.set_state(OrderState.waiting_for_address)

# 4. Manzil olinganda -> To'lov bosqichi
@dp.message(OrderState.waiting_for_address)
async def process_address(message: types.Message, state: FSMContext):
    address_info = message.text

    await state.update_data(address=address_info)
    user_data = await state.get_data()
    
    total_price = user_data.get("total_price", 0)
    card_number = settings.get("card_number")
    
    pay_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ To'lov qildim (Chek rasmini yuborish)", callback_data="send_receipt_gate")]
        ]
    )

    pay_text = (
        f"💳 **TO'LOV BOSQICHI**\n\n"
        f"📦 **Mahsulot:** {user_data.get('product_name')}\n"
        f"🔢 **Miqdori:** {user_data.get('quantity')} dona\n"
        f"💰 **To'lanishi kerak bo'lgan summa:** {total_price:,} so'm\n\n"
        f"💳 **Karta raqami:** `{card_number}`\n\n"
        f"To'lovni amalga oshirgach, pastdagi **'✅ To'lov qildim'** tugmasini bosing."
    )

    await message.answer("✅ Manzilingiz qabul qilindi.")
    await message.answer(pay_text, parse_mode="Markdown", reply_markup=pay_keyboard)

# 5. Chek so'rash va qabul qilish
@dp.callback_query(F.data == "send_receipt_gate")
async def ask_receipt(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await callback.message.answer("📸 Iltimos, to'lov chekining **rasmini (skrinshot)** yuboring:")
    await state.set_state(OrderState.waiting_for_receipt)

@dp.message(OrderState.waiting_for_receipt, F.photo)
async def process_receipt(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    user = message.from_user
    receipt_photo_id = message.photo[-1].file_id

    total_price = user_data.get("total_price", 0)
    quantity = user_data.get("quantity")
    product_name = user_data.get("product_name")

    order_info = {
        "user_id": user.id,
        "user_name": user.full_name,
        "username": user.username if user.username else "Mavjud emas",
        "product_name": product_name,
        "quantity": quantity,
        "total_price": total_price,
        "delivery": user_data.get("delivery_type"),
        "address": user_data.get("address")
    }
    orders_db.append(order_info)

    # Xaridorga javob
    await message.answer(
        "🎉 **Buyurtmangiz va to'lov chekingiz qabul qilindi!**\n\n"
        "🚚 Buyurtmangiz **2 kunda** yetib boradi. Xaridingiz uchun rahmat!",
        parse_mode="Markdown"
    )

    # Adminga boradigan to'liq xabar
    admin_notification = (
        f"🔔 **YANGI BUYURTMA VA TO'LOV CHEKI!**\n\n"
        f"👤 **Xaridor:** {user.full_name} (@{user.username})\n"
        f"🆔 **User ID:** `{user.id}`\n"
        f"📦 **Mahsulot:** {product_name}\n"
        f"🔢 **Miqdori:** {quantity} dona\n"
        f"💰 **Jami summa:** {total_price:,} so'm\n"
        f"🚚 **Pochta:** {user_data.get('delivery_type')}\n"
        f"📍 **Manzil/Aloqa:** {user_data.get('address')}"
    )

    try:
        await bot.send_photo(
            chat_id=ADMIN_ID, 
            photo=receipt_photo_id, 
            caption=admin_notification, 
            parse_mode="Markdown"
        )
    except Exception as e:
        logging.error(f"Adminga xabar yuborishda xatolik: {e}")

    await state.clear()

@dp.message(OrderState.waiting_for_receipt)
async def invalid_receipt(message: types.Message):
    await message.answer("⚠️ Iltimos, faqat to'lov chekining **rasmini (skrinshotini)** yuboring!")

# ----------------- ISHGA TUSHIRISH -----------------
async def main():
    logging.basicConfig(level=logging.INFO)
    print("Bot muvaffaqiyatli ishga tushdi!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())