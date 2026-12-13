"""Prueba los plazos de HTTP con relojes y conexiones simulados."""

import asyncio
import unittest
from contextvars import copy_context
from threading import Event
from unittest.mock import MagicMock, patch

from cines import avisos, cartelera, oauth, salas
from cines.plazo import budget, remaining


class Deadlines(unittest.TestCase):
    def test_expired_alert_never_installs(self):
        self.enterContext(patch("cines.perfil.config", return_value={"ubicacion": {"ciudad": "Béjar"}}))
        self.enterContext(patch("cines.perfil.load", return_value={}))
        manager = self.enterContext(patch("cines.avisos.Manager.local"))
        with budget(0), self.assertRaises(TimeoutError):
            avisos.create_alert({"hora": "10:00", "confirmar": True}, False)
        manager.assert_not_called()

    def setUp(self):
        self.clock = self.enterContext(patch("cines.plazo.monotonic", return_value=100.0))

    def test_scopes_restore_parent_and_cannot_extend_it(self):
        self.assertEqual(remaining(120), 120)
        with budget(70):
            self.clock.return_value += 6
            with budget(100):
                self.assertEqual(remaining(), 64)
                self.assertEqual(remaining(15), 15)
            with budget(5):
                self.assertEqual(remaining(15), 5)
                self.clock.return_value += 5
                with self.assertRaises(TimeoutError):
                    remaining()
            self.assertEqual(remaining(120), 59)
        self.assertEqual(remaining(120), 120)

    def test_copied_context_closes_even_on_error(self):
        with budget(10):
            with self.assertRaises(ValueError), budget(7):
                child = copy_context()
                raise ValueError
            with self.assertRaisesRegex(TimeoutError, "cancelada"):
                child.run(remaining)
            self.assertEqual(remaining(), 10)

    def test_expired_request_never_opens_connection(self):
        with (
            budget(0),
            patch.object(cartelera, "open_request") as listings,
            patch.object(salas, "open_request") as pages,
            patch.object(oauth, "HTTPSConnection") as google,
        ):
            with self.assertRaises(TimeoutError):
                cartelera.Client().nearby({"ciudad": "Madrid"})
            with self.assertRaises(TimeoutError):
                salas.fetch_page("https://example.org/", timeout=5, limit=100)
            with self.assertRaises(TimeoutError):
                oauth.post("example.org", "/", b"", {})
            for request in (listings, pages, google):
                request.assert_not_called()

    def test_slow_stream_stops_before_next_read(self):
        def read(size):
            self.clock.return_value += 1
            return b"x"

        response = MagicMock(status=200)
        response.read1.side_effect = read
        with budget(2), patch.object(oauth, "HTTPSConnection") as connection:
            client = connection.return_value
            client.getresponse.return_value.__enter__.return_value = response
            with self.assertRaises(TimeoutError):
                oauth.post("example.org", "/", b"", {})
            connection.assert_called_once_with("example.org", timeout=2)
            self.assertEqual(response.read1.call_count, 2)
            client.close.assert_called_once()

    def test_subsequent_requests_use_remaining_time(self):
        with (
            budget(4),
            patch.object(cartelera, "open_request") as listings,
            patch.object(salas, "open_request") as pages,
        ):
            listings.return_value.__enter__.return_value.status = 503
            with self.assertRaises(cartelera.UpstreamError):
                cartelera.Client().nearby({"ciudad": "Madrid"})
            self.assertEqual(listings.call_args.kwargs["timeout"], 4)
            self.clock.return_value += 3
            pages.return_value.__enter__.return_value.status = 503
            self.assertEqual(salas.fetch_page("https://example.org/", timeout=5, limit=100), "")
            self.assertEqual(pages.call_args.kwargs["timeout"], 1)
            self.clock.return_value += 1
            with self.assertRaises(TimeoutError):
                cartelera.Client().nearby({"ciudad": "Madrid"})
            listings.assert_called_once()


class Cancellation(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_async_caller_stops_followup_in_nested_worker(self):
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        resume = Event()
        outcome = loop.create_future()

        def worker():
            with budget(70):
                loop.call_soon_threadsafe(started.set)
                resume.wait(5)
                try:
                    oauth.post("example.org", "/", b"", {})
                except Exception as exc:
                    loop.call_soon_threadsafe(outcome.set_result, exc)
                else:
                    loop.call_soon_threadsafe(outcome.set_result, None)

        async def caller():
            with budget(30):
                await asyncio.to_thread(worker)

        with patch.object(oauth, "HTTPSConnection", side_effect=AssertionError) as connection:
            task = asyncio.create_task(caller())
            try:
                await asyncio.wait_for(started.wait(), 5)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            finally:
                resume.set()
            result = await asyncio.wait_for(outcome, 5)
            self.assertIsInstance(result, TimeoutError)
            self.assertIn("cancelada", str(result))
            connection.assert_not_called()
            self.assertEqual(remaining(15), 15)
