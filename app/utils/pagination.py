from collections.abc import Iterable


def limit_items[T](items: Iterable[T], limit: int) -> list[T]:
    return list(items)[: max(0, limit)]
