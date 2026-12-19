from aiogram.fsm.state import State, StatesGroup


class ShopStates(StatesGroup):
    qty = State()
    discount = State()
    receipt = State()
    customer_info = State()
    comment = State()


class WalletStates(StatesGroup):
    amount = State()
    receipt = State()


class AdminStates(StatesGroup):
    reject_reason = State()
    revision_reason = State()
    fail_reason = State()
    cat_add = State()
    cat_edit = State()
    prod_add = State()
    prod_edit = State()
    faq_add = State()
    setting_edit = State()
    rate_edit = State()
    disc_add = State()
    user_search = State()
    user_balance = State()
    broadcast = State()
    broadcast_confirm = State()
