"""Controleer dat alle startcommando's dezelfde samengevoegde app gebruiken."""

import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from app import app
from main import app as legacy_app


class MergedAppTest(unittest.TestCase):
    def test_routes_and_startup_are_combined(self):
        self.assertIs(legacy_app, app)
        database = Mock()
        with (
            patch("app.Database", return_value=database),
            patch("app.store.initialize") as store_init,
            patch("app.scheduler.run", new=AsyncMock()) as worker,
            TestClient(app) as client,
        ):
            response = client.get("/openapi.json")
            self.assertEqual(response.status_code, 200)
            paths = response.json()["paths"]
            for path in (
                "/auth/register",
                "/auth/login",
                "/auth/2fa/setup",
                "/api/portfolio",
                "/api/tasks",
                "/api/trainings",
            ):
                self.assertIn(path, paths)
            database.initialize.assert_called_once()
            database.initialize_mfa.assert_called_once()
            store_init.assert_called_once()
            self.assertIs(app.state.database, database)
        worker.assert_awaited_once()
