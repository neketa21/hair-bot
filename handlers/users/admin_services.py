"""Admin panel for services and prices."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from data.config import settings
from database import (
    format_price,
    get_all_masters,
    get_all_services,
    get_masters_for_service,
    get_service_by_id,
    get_service_masters_keys,
    set_service_masters,
    toggle_service,
    update_service,
)
from keyboards.inline import (
    get_admin_cancel_keyboard,
    get_admin_masters_keyboard,
    get_admin_service_card_keyboard,
    get_admin_services_keyboard,
)
from states.admin_services import AdminServiceEdit

router = Router(name="users:admin_services")


class IsAdmin(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return event.from_user is not None and event.from_user.id in settings.admins


router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


def _card_text(service: dict, masters: list[dict]) -> str:
    status = "Активна" if service["is_active"] else "Скрыта"
    masters_str = ", ".join(escape(m["name"]) for m in masters) or "—"
    return (
        f"✂️ <b>{escape(service['name'])}</b>\n\n"
        f"💰 Стоимость: <b>{format_price(service['price'])}</b>\n"
        f"⏱ Длительность: <b>{service['duration']} мин</b>\n"
        f"📝 Описание: {escape(service['description'] or '—')}\n"
        f"📌 Статус: <b>{status}</b>\n"
        f"👤 Мастера: {masters_str}"
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    services = await get_all_services()
    if not services:
        await message.answer("Услуг пока нет.")
        return
    await message.answer(
        "⚙️ <b>Управление услугами</b>\n\nВыберите услугу:",
        reply_markup=get_admin_services_keyboard(services),
    )


@router.callback_query(F.data == "adm:list")
async def cb_list(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    services = await get_all_services()
    await callback.message.edit_text(
        "⚙️ <b>Управление услугами</b>\n\nВыберите услугу:",
        reply_markup=get_admin_services_keyboard(services),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:svc:"))
async def cb_svc(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    service_id = int(callback.data.split(":")[2])
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    masters = await get_masters_for_service(service_id)
    await callback.message.edit_text(
        _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:edit:"))
async def cb_edit(callback: CallbackQuery, state: FSMContext) -> None:
    _, _, sid, field = callback.data.split(":")
    service_id = int(sid)
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    await state.set_state(AdminServiceEdit.waiting_value)
    await state.update_data(service_id=service_id, field=field)
    prompts = {
        "name": "Введите новое название услуги:",
        "price": "Введите новую стоимость в рублях (целое число):",
        "duration": "Введите новую длительность в минутах (целое число):",
        "description": "Введите новое описание услуги:",
    }
    await callback.message.edit_text(
        prompts.get(field, "Введите новое значение:"),
        reply_markup=get_admin_cancel_keyboard(service_id),
    )
    await callback.answer()


@router.message(AdminServiceEdit.waiting_value, F.text)
async def msg_value(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    service_id = data["service_id"]
    field = data["field"]
    raw = (message.text or "").strip()

    if field == "price":
        try:
            value = int(raw)
        except ValueError:
            await message.answer("Цена должна быть целым числом. Попробуйте ещё раз:")
            return
        if value < 0:
            await message.answer("Цена не может быть отрицательной. Попробуйте ещё раз:")
            return
    elif field == "duration":
        try:
            value = int(raw)
        except ValueError:
            await message.answer("Длительность должна быть целым числом. Попробуйте ещё раз:")
            return
        if value <= 0:
            await message.answer("Длительность должна быть больше нуля. Попробуйте ещё раз:")
            return
    elif field == "name":
        if not raw or len(raw) > 100:
            await message.answer("Название должно быть от 1 до 100 символов. Попробуйте ещё раз:")
            return
        value = raw
    elif field == "description":
        if len(raw) > 300:
            await message.answer("Описание не должно превышать 300 символов. Попробуйте ещё раз:")
            return
        value = raw
    else:
        value = raw

    await update_service(service_id, field, value)
    await state.clear()
    service = await get_service_by_id(service_id)
    masters = await get_masters_for_service(service_id)
    await message.answer(
        "✅ Сохранено.\n\n" + _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )


@router.callback_query(F.data.startswith("adm:toggle:"))
async def cb_toggle(callback: CallbackQuery) -> None:
    service_id = int(callback.data.split(":")[2])
    await toggle_service(service_id)
    service = await get_service_by_id(service_id)
    masters = await get_masters_for_service(service_id)
    await callback.message.edit_text(
        _card_text(service, masters),
        reply_markup=get_admin_service_card_keyboard(service),
    )
    await callback.answer("Статус изменён")


@router.callback_query(F.data.startswith("adm:masters:"))
async def cb_masters(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    service_id = int(callback.data.split(":")[2])
    service = await get_service_by_id(service_id)
    if not service:
        await callback.answer("Услуга не найдена", show_alert=True)
        return
    masters = await get_all_masters()
    selected = set(await get_service_masters_keys(service_id))
    await callback.message.edit_text(
        f"👤 <b>Мастера для услуги «{escape(service['name'])}»</b>\n\nНажмите, чтобы включить или отключить мастера:",
        reply_markup=get_admin_masters_keyboard(service_id, masters, selected),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:mtoggle:"))
async def cb_mtoggle(callback: CallbackQuery) -> None:
    _, _, sid, mkey = callback.data.split(":")
    service_id = int(sid)
    selected = set(await get_service_masters_keys(service_id))
    if mkey in selected:
        if len(selected) == 1:
            await callback.answer("Должен быть хотя бы один мастер", show_alert=True)
            return
        selected.remove(mkey)
    else:
        selected.add(mkey)
    await set_service_masters(service_id, list(selected))
    masters = await get_all_masters()
    await callback.message.edit_reply_markup(
        reply_markup=get_admin_masters_keyboard(service_id, masters, selected)
    )
    await callback.answer("Обновлено")


@router.callback_query(F.data == "adm:close")
async def cb_close(callback: CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()
