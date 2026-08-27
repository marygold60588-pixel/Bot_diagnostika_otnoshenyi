from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from app.config import Settings
from app.texts.test import SCALE_LABELS, TEST_QUESTIONS


def kb_f00(settings: Settings) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Согласна, начать", callback_data="free:consent")],
            [InlineKeyboardButton(text="Политика конфиденциальности", callback_data="free:privacy")],
        ]
    )


def kb_privacy() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Назад", callback_data="free:f00")]]
    )


def kb_f00b() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Понятно, дальше", callback_data="free:f01")]]
    )


def kb_f01() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Продолжить", callback_data="free:f02")],
            [InlineKeyboardButton(text="Назад", callback_data="free:f00")],
        ]
    )


def kb_f02(settings: Settings, *, show_home: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="Согласна, начать", callback_data="free:consent")],
    ]
    if show_home:
        rows.append([InlineKeyboardButton(text="🏠 На главную", callback_data="home:show")])
    rows.extend(
        [
            [InlineKeyboardButton(text="Политика конфиденциальности", callback_data="free:privacy")],
            [InlineKeyboardButton(text="Назад", callback_data="free:f01")],
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_scale(question_id: str, *, show_back: bool, show_home: bool) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{key} — {SCALE_LABELS[key]}",
                callback_data=f"test:answer:{question_id}:{key}",
            )
        ]
        for key in ("A", "B", "C", "D")
    ]
    nav = []
    if show_back:
        nav.append(InlineKeyboardButton(text="Назад", callback_data=f"test:back:{question_id}"))
    if show_home:
        nav.append(InlineKeyboardButton(text="🏠 Главная", callback_data="home:show"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_t08(*, show_home: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="Пропустить", callback_data="test:skip:T08")]]
    nav = [InlineKeyboardButton(text="Назад", callback_data="test:back:T08")]
    if show_home:
        nav.append(InlineKeyboardButton(text="🏠 Главная", callback_data="home:show"))
    rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_choice(question_id: str, options: dict[str, str], *, show_home: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{key} — {label}", callback_data=f"test:answer:{question_id}:{key}")]
        for key, label in options.items()
    ]
    nav = [InlineKeyboardButton(text="Назад", callback_data=f"test:back:{question_id}")]
    if show_home:
        nav.append(InlineKeyboardButton(text="🏠 Главная", callback_data="home:show"))
    rows.append(nav)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_r00_bridge(*, show_home: bool = True) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🌿 Начать 7 встреч", callback_data="quest:offer")],
        [InlineKeyboardButton(text="📖 Получить материалы", callback_data="s2:guide")],
        [InlineKeyboardButton(text="🏠 Главная", callback_data="home:show")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_home(*, show_continue_test: bool, show_quest: bool) -> InlineKeyboardMarkup:
    rows = []
    if show_continue_test:
        rows.append([InlineKeyboardButton(text="▶ Продолжить диагностику", callback_data="test:continue")])
    rows.extend(
        [
            [InlineKeyboardButton(text="Моё наблюдение", callback_data="daily:obs")],
            [InlineKeyboardButton(text="Моя встреча", callback_data="s2:meeting")],
            [InlineKeyboardButton(text="Моя карта", callback_data="map:view")],
            [InlineKeyboardButton(text="Мои записи", callback_data="s2:notes")],
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_quest_stub() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Начать", callback_data="s2:guide")],
            [InlineKeyboardButton(text="Не сейчас", callback_data="home:show")],
        ]
    )


def kb_map_back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Главная", callback_data="home:show")]]
    )


def kb_map(*, fragment_7_open: bool = False) -> InlineKeyboardMarkup:
    rows = []
    if not fragment_7_open:
        rows.append([InlineKeyboardButton(text="🦪 ⑦", callback_data="map:paid_preview")])
    rows.append([InlineKeyboardButton(text="Главная", callback_data="home:show")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_f20() -> InlineKeyboardMarkup:
    from app.texts.s25 import F20_CONTINUE_BUTTON, F20_STAY_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=F20_STAY_BUTTON, callback_data="home:show")],
            [InlineKeyboardButton(text=F20_CONTINUE_BUTTON, callback_data="f20:continue")],
        ]
    )


def kb_feedback() -> InlineKeyboardMarkup:
    from app.texts.s25 import FB_START_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=FB_START_BUTTON, callback_data="fb:start")],
        ]
    )


def kb_feedback_continue() -> InlineKeyboardMarkup:
    from app.texts.s25 import FB_CONTINUE_NO, FB_CONTINUE_THINK, FB_CONTINUE_YES

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=FB_CONTINUE_YES, callback_data="fb:cont:yes")],
            [InlineKeyboardButton(text=FB_CONTINUE_THINK, callback_data="fb:cont:think")],
            [InlineKeyboardButton(text=FB_CONTINUE_NO, callback_data="fb:cont:no")],
        ]
    )


def kb_feedback_rating() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=str(n), callback_data=f"fb:rate:{n}")
                for n in range(1, 6)
            ]
        ]
    )


def kb_feedback_contact() -> InlineKeyboardMarkup:
    from app.texts.s25 import FB_CONTACT_ASK, FB_CONTACT_SKIP

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=FB_CONTACT_ASK, callback_data="fb:phone:ask")],
            [InlineKeyboardButton(text=FB_CONTACT_SKIP, callback_data="fb:phone:skip")],
        ]
    )


def kb_feedback_phone_share() -> ReplyKeyboardMarkup:
    from app.texts.s25 import FB_CONTACT_ASK, FB_CONTACT_SKIP

    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=FB_CONTACT_ASK, request_contact=True)],
            [KeyboardButton(text=FB_CONTACT_SKIP)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def kb_feedback_go_f40() -> InlineKeyboardMarkup:
    from app.texts.s25 import FB_GO_F40

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=FB_GO_F40, callback_data="fb:go_f40")],
        ]
    )


def kb_contact_request() -> ReplyKeyboardMarkup:
    from app.texts.s25 import CONTACT_BUTTON, CONTACT_LATER

    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=CONTACT_BUTTON, request_contact=True)],
            [KeyboardButton(text=CONTACT_LATER)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def kb_contact_remove() -> ReplyKeyboardRemove:
    return ReplyKeyboardRemove()


def kb_f40(price: int) -> InlineKeyboardMarkup:
    from app.texts.s25 import F40_CONTINUE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=F40_CONTINUE_BUTTON, callback_data="f40:pay")],
            [InlineKeyboardButton(text="Пока достаточно", callback_data="home:show")],
        ]
    )


def kb_p00() -> InlineKeyboardMarkup:
    from app.texts.s25 import P00_START_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=P00_START_BUTTON, callback_data="p00:continue")],
        ]
    )


def kb_p01_notice() -> InlineKeyboardMarkup:
    from app.texts.s25 import P01_NOTICE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=P01_NOTICE_BUTTON, callback_data="p01:notice")],
        ]
    )


def kb_p01_choice() -> InlineKeyboardMarkup:
    from app.texts.s25 import P01_CHOICE_OPTIONS

    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"p01:pick:{key}")]
        for key, label in P01_CHOICE_OPTIONS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_p01() -> InlineKeyboardMarkup:
    from app.texts.s25 import P01_OBSERVE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=P01_OBSERVE_BUTTON, callback_data="p01:observe")],
        ]
    )


def kb_p01_continue() -> InlineKeyboardMarkup:
    from app.texts.s25 import P01_CONTINUE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=P01_CONTINUE_BUTTON, callback_data="p01:continue")],
        ]
    )


def kb_paid_preview() -> InlineKeyboardMarkup:
    from app.texts.s25 import PAID_CONTINUE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=PAID_CONTINUE_BUTTON, callback_data="paid:continue")],
            [InlineKeyboardButton(text="Карта", callback_data="map:view")],
            [InlineKeyboardButton(text="Главная", callback_data="home:show")],
        ]
    )


def kb_s2_guide() -> InlineKeyboardMarkup:
    from app.texts.s2 import GUIDE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=GUIDE_BUTTON, callback_data="s2:ex_intro")]]
    )


def kb_s2_exercise_intro() -> InlineKeyboardMarkup:
    from app.texts.s2 import EXERCISE_RECALL_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=EXERCISE_RECALL_BUTTON, callback_data="s2:ex_start")]
        ]
    )


def kb_s2_exercise_question(
    question_n: int,
    options: dict[str, str],
    selected: list[str] | None = None,
) -> InlineKeyboardMarkup:
    from app.services.s2 import S2Service
    from app.texts.s2 import EXERCISE_DONE_BUTTON

    chosen = set(selected or [])
    rows = []
    for key, label in options.items():
        mark = "✓ " if key in chosen else ""
        rows.append(
            [InlineKeyboardButton(text=f"{mark}{label}", callback_data=f"s2:ex:{question_n}:{key}")]
        )
    if S2Service.is_multi_question(question_n):
        rows.append(
            [InlineKeyboardButton(text=EXERCISE_DONE_BUTTON, callback_data=f"s2:ex:done:{question_n}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_s2_lesson() -> InlineKeyboardMarkup:
    from app.texts.s2 import LESSON_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=LESSON_BUTTON, callback_data="s2:meeting")]]
    )


def kb_s2_meeting() -> InlineKeyboardMarkup:
    from app.texts.s2 import MEETING_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=MEETING_BUTTON, callback_data="s2:noticed")]]
    )


def kb_f13_insight() -> InlineKeyboardMarkup:
    from app.texts.s25 import F13_SKIP_BUTTON, F13_UNKNOWN_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=F13_UNKNOWN_BUTTON, callback_data="daily:skip")],
            [InlineKeyboardButton(text=F13_SKIP_BUTTON, callback_data="daily:skip")],
        ]
    )


def kb_daily_obs() -> InlineKeyboardMarkup:
    from app.texts.s2 import DAILY_SKIP_BUTTON, DAILY_WRITE_BUTTON

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=DAILY_WRITE_BUTTON, callback_data="daily:write")],
            [InlineKeyboardButton(text=DAILY_SKIP_BUTTON, callback_data="daily:skip")],
            [InlineKeyboardButton(text="🏠 Главная", callback_data="home:show")],
        ]
    )
