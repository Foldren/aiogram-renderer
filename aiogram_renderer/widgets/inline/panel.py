from typing import Any, Literal
from aiogram.types import InlineKeyboardButton
from aiogram_renderer.widgets.inline.button import Button
from aiogram_renderer.widgets.widget import Widget
import math
from itertools import batched


class Panel(Widget):
    __slots__ = ("buttons", "width", "height", "controls", "name", "left_btn", "right_btn")

    def __init__(
            self, *buttons: Button, width: int = 1, height: int = 1, name: str = "",
            controls: Literal["top", "bottom", "insert_bottom", "insert_top", "hidden"] = "hidden",
            left_btn: str = "←", right_btn: str = "→",
            show_on: str = None
    ):
        if not (1 <= width <= 8): raise ValueError("Ширина группы должна быть от 1 до 8 кнопок (ограничение Telegram)")
        if height < 1: raise ValueError("Высота группы должна быть не меньше 1")
        if len(buttons) / width > 100: raise ValueError("У Telegram ограничение на высоту InlineKeyboard - 100 кнопок")
        if controls != "hidden" and not name: raise ValueError("Укажите name, чтобы отобразились кнопки переключения")
        if controls != "hidden" and width * height < 2: raise ValueError("Для кнопок ← → размер сетки должен быть >= 2")

        self.buttons = list(buttons)
        self.name = name
        self.width = width
        self.height = height
        self.controls = controls
        self.left_btn = left_btn
        self.right_btn = right_btn
        super().__init__(show_on=show_on)

    async def assemble(self, data: dict[str, Any], **kwargs) -> list[list[InlineKeyboardButton]]:
        # 1. Проверяем видимость самой панели (возвращаем пустой список, а не [[]])
        if not (await self.is_show_on(data)):
            return []

        # 2. Собираем только видимые кнопки
        show_buttons = [
            await button.assemble(data=data, **kwargs)
            for button in self.buttons
            if data.get(button.show_on, True)
        ]

        if not show_buttons:
            return []

        # 3. Определяем вместимость контента на одной странице
        numb_buttons = self.width * self.height
        is_insert = self.controls in ("insert_top", "insert_bottom")
        page = data.get(self.name) or 1
        last_page = math.ceil(len(show_buttons) / numb_buttons)
        nav_buttons = []

        if is_insert:
            with_controls = 0
            for i in range(len(show_buttons)):
                with_controls += 1  # + кнопка
                if i % numb_buttons == 0 and i <= numb_buttons or i >= (len(show_buttons) - numb_buttons):
                    with_controls += 1 # + кнопка управления на 1 и последней
                else:
                    with_controls += 2 # + кнопки управления на промежуточных

            last_page = math.ceil(with_controls / numb_buttons) # число страниц с кнопками управления

            if page == 1:
                start = (page - 1) * numb_buttons
                end = start + numb_buttons - 1
            elif page == last_page:
                start = (page - 1) * numb_buttons - ((page - 2) * 2 + 1)
                end = start + numb_buttons - 1
            else:
                start = (page - 1) * numb_buttons - ((page - 2) * 2 + 1)
                end = start + numb_buttons - 2

            page_buttons = show_buttons[start:end]

        else:
            start = (page - 1) * numb_buttons
            end = start + numb_buttons
            page_buttons = show_buttons[start:end]

        # 6. Формируем кнопки навигации (если страниц больше 1 и controls не hidden)
        if self.controls != "hidden":
            if page > 1:
                nav_buttons.append(
                    InlineKeyboardButton(text=self.left_btn, callback_data=f"__panel__:{page - 1}:{self.name}")
                )
            if page < last_page:
                nav_buttons.append(
                    InlineKeyboardButton(text=self.right_btn, callback_data=f"__panel__:{page + 1}:{self.name}")
                )

        # 7. Собираем итоговую клавиатуру в зависимости от режима controls
        if not nav_buttons:
            return [list(row) for row in batched(page_buttons, self.width)]

        elif self.controls == "top":
            return [nav_buttons] + [list(row) for row in batched(page_buttons, self.width)]

        elif self.controls == "bottom":
            return [list(row) for row in batched(page_buttons, self.width)] + [nav_buttons]

        elif self.controls == "insert_top":
            return [list(row) for row in batched(nav_buttons + page_buttons, self.width)]

        elif self.controls == "insert_bottom":
            return [list(row) for row in batched(page_buttons + nav_buttons, self.width)]

        return []


class Row(Panel):
    __slots__ = ()

    def __init__(self, *buttons: Button, show_on: str = None):
        super().__init__(*buttons, width=len(buttons), show_on=show_on, controls="hidden")


class Column(Panel):
    __slots__ = ()

    def __init__(self, *buttons: Button, show_on: str = None):
        super().__init__(*buttons, width=1, show_on=show_on, controls="hidden")


class DynamicPanel(Widget):
    __slots__ = ("name", "width", "height", "hide_control_buttons", "hide_number_pages", "lift_control_buttons")

    # Формат в fsm_data "name": {"page": 1, "text": ["text1", ...], "data": ["data1", ...]}
    def __init__(self, name: str, width: int = 1, height: int = 1,
                 hide_control_buttons: bool = False, hide_number_pages: bool = False,
                 lift_control_buttons: bool = False, show_on: str = None):
        # Минимальная ширина и высота = 1
        assert width >= 1, ValueError("Ширина группы должна быть не меньше 1")
        assert height >= 1, ValueError("Высота группы должна быть не меньше 1")
        # Максимальная ширина inlineKeyboard строки 8 (ограничение Telegram)
        assert width <= 8, ValueError("У Telegram ограничение на длину InlineKeyboard - 8 кнопок")
        assert height <= 99, ValueError("У Telegram ограничение на высоту InlineKeyboard - 100 кнопок")

        super().__init__(show_on=show_on)

        self.lift_control_buttons = lift_control_buttons
        self.name = name
        self.width = width
        self.height = height
        self.hide_control_buttons = hide_control_buttons
        self.hide_number_pages = hide_number_pages

    async def assemble(self, data: dict[str, Any], **kwargs) -> list[list[Any]]:
        if not (await self.is_show_on(data)):
            return [[]]

        fsm_group: dict[str, Any] = kwargs["dpanels"][self.name]
        page = fsm_group["page"]

        if len(fsm_group["text"]) != len(fsm_group["data"]):
            raise ValueError("В группе должно быть одинаковое количество text и data")

        count_buttons = len(fsm_group["text"])

        # Добавляем дополнительную страницу если при делении на число кнопок есть остатки
        last_page = count_buttons // (self.width * self.height)
        last_page = last_page + 1 if (count_buttons % (self.width * self.height)) > 0 else last_page

        # Проверяем не задали ли страницу больше чем есть
        if last_page < page:
            raise ValueError(f"У группы нет столько страниц, максимальная: {last_page}")

        # Формируем набор кнопок, начиная с заданной страницы и заканчивая срезом по width, height
        start = self.width * self.height * (page - 1)
        trimmed_b_text = fsm_group["text"][start:start + (self.width * self.height)]
        trimmed_b_data = fsm_group["data"][start:start + (self.width * self.height)]

        buttons = [[]]
        row = 0
        for col, text, data in zip(range(count_buttons), trimmed_b_text, trimmed_b_data):
            button = InlineKeyboardButton(text=text, callback_data=data)

            if col % self.width == 0 and col != 0:
                buttons.append([button])
                row += 1
            else:
                buttons[row].append(button)

        # Формируем кнопки управления
        if (count_buttons > (self.width * self.height)) and (not self.hide_control_buttons):
            if self.hide_number_pages:
                if page == 1:
                    controls = [
                        InlineKeyboardButton(text="→", callback_data=f"__dpanel__:{page + 1}:{self.name}"),
                    ]
                elif page == last_page:
                    controls = [
                        InlineKeyboardButton(text="←", callback_data=f"__dpanel__:{page - 1}:{self.name}"),
                    ]
                else:
                    controls = [
                        InlineKeyboardButton(text="←", callback_data=f"__dpanel__:{page - 1}:{self.name}"),
                        InlineKeyboardButton(text="→", callback_data=f"__dpanel__:{page + 1}:{self.name}"),
                    ]
            else:
                if page == 1:
                    controls = [
                        InlineKeyboardButton(text="[ 1 ]", callback_data=f"__disable__"),
                        InlineKeyboardButton(text="→", callback_data=f"__dpanel__:{page + 1}:{self.name}"),
                        InlineKeyboardButton(text=str(last_page), callback_data=f"__dpanel__:{last_page}:{self.name}")
                    ]
                elif page == last_page:
                    controls = [
                        InlineKeyboardButton(text="1", callback_data=f"__dpanel__:1:{self.name}"),
                        InlineKeyboardButton(text="←", callback_data=f"__dpanel__:{page - 1}:{self.name}"),
                        InlineKeyboardButton(text=f"[ {last_page} ]", callback_data="__disable__"),
                    ]
                else:
                    controls = [
                        InlineKeyboardButton(text="1", callback_data=f"__dpanel__:1:{self.name}"),
                        InlineKeyboardButton(text="←", callback_data=f"__dpanel__:{page - 1}:{self.name}"),
                        InlineKeyboardButton(text=f"[ {page} ]", callback_data="__disable__"),
                        InlineKeyboardButton(text="→", callback_data=f"__dpanel__:{page + 1}:{self.name}"),
                        InlineKeyboardButton(text=str(last_page), callback_data=f"__dpanel__:{last_page}:{self.name}")
                    ]

            if self.lift_control_buttons:
                buttons.insert(0, controls)
            else:
                buttons.append(controls)

        return buttons
