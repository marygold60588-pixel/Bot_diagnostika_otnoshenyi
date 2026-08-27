from aiogram.fsm.state import State, StatesGroup


class OtherStates(StatesGroup):
    waiting_text = State()


class FeedbackStates(StatesGroup):
    waiting_useful = State()
    waiting_improve = State()
    waiting_contact = State()
    waiting_phone = State()
