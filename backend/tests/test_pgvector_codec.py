import asyncio
from typing import Any

from app.db.pool import configure_pgvector_codec


class FakeConnection:
    def __init__(self) -> None:
        self.codec: dict[str, Any] = {}

    async def set_type_codec(self, name: str, **kwargs: Any) -> None:
        self.codec = {"name": name, **kwargs}


def test_registers_pgvector_text_codec() -> None:
    connection = FakeConnection()
    asyncio.run(configure_pgvector_codec(connection))

    assert connection.codec["name"] == "vector"
    assert connection.codec["schema"] == "public"
    assert connection.codec["format"] == "text"
    assert connection.codec["encoder"] is str
    assert connection.codec["decoder"] is str
