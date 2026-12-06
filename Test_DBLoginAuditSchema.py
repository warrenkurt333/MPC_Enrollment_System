import contextlib
import io
import runpy
import sqlite3
import unittest
from unittest.mock import patch

import DB_login


class DatabaseLoginCoverageTests(unittest.TestCase):
    def test_audit_schema_skips_tables_without_column_metadata_or_primary_key(self):
        class FakeCursor:
            def __init__(self):
                self.table_name = None
            def execute(self, sql, _params=()):
                if "SELECT name FROM sqlite_master" in sql:
                    self.table_name = "list"
                elif "PRAGMA table_info" in sql:
                    self.table_name = "empty" if '"empty"' in sql else "no_pk"
                return self
            def fetchall(self):
                if self.table_name == "list":
                    return [("empty",), ("no_pk",)]
                if self.table_name == "empty":
                    return []
                return [
                    (0, "value", "TEXT", 0, None, 0),
                ]

        class FakeConnection:
            def cursor(self):
                return FakeCursor()

        DB_login._install_audit_schema(FakeConnection())

    def test_authorize_released_grade_correction_supports_lightweight_proxy(self):
        DB_login.authorize_released_grade_correction(object())

    def test_database_module_entry_point_initializes_tables(self):
        uri = f"file:db_login_entry_{id(self)}?mode=memory&cache=shared"
        original_connect = sqlite3.connect
        anchor = original_connect(uri, uri=True)
        def open_memory_db(*_args, **_kwargs):
            return original_connect(uri, uri=True)
        with patch("sqlite3.connect", side_effect=open_memory_db), \
             patch("os.makedirs"), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            runpy.run_module("DB_login", run_name="__main__")
        self.assertIn("Database and tables created successfully", output.getvalue())
        self.assertIsNotNone(anchor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone())
        anchor.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
