from aiogram.fsm.state import State, StatesGroup


class DailyStates(StatesGroup):
    waiting_note = State()
    waiting_p01_note = State()
