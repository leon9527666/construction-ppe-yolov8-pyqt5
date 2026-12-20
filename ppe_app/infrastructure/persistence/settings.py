from __future__ import annotations

import json

from .database import SqliteDatabase


class SqliteSettingsRepository:
    def __init__(self, database: SqliteDatabase):
        self._database = database

    def load_settings(self) -> dict:
        with self._database.connection() as connection:
            row = connection.execute(
                "SELECT settings FROM app_settings WHERE id = 1"
            ).fetchone()
        return json.loads(row["settings"]) if row else {}

    def save_settings(self, settings: dict) -> None:
        payload = json.dumps(settings, ensure_ascii=False, allow_nan=False)
        with self._database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO app_settings (id, settings) VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET settings = excluded.settings
                """,
                (payload,),
            )
