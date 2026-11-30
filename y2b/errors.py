"""Ошибки инструмента. Текст исключения не должен содержать секретов."""

from __future__ import annotations


class TransferError(Exception):
    """Ожидаемая ошибка переноса. Сообщение показывается пользователю."""


class ProfileError(TransferError):
    """Профиль не найден или путь указан неверно."""


class BrowserBusyError(TransferError):
    """Браузер, похоже, запущен. Процессы не завершаются принудительно."""


class UnverifiedHistoryError(TransferError):
    """Запись истории запрещена: нет проверенной пары схем."""


class CancelledError(TransferError):
    """Операцию прервали до или во время записи. При необходимости выполнен откат."""
