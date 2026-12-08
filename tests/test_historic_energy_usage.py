"""Tests for rate-limit handling in historical energy requests."""

import datetime as dt
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from mill import Mill, TooManyRequestsError


class TestHistoricEnergyUsage(IsolatedAsyncioTestCase):
    """Verify historical fetches stop when Mill rate-limits the client."""

    async def test_fetch_stats_keeps_default_empty_result_on_rate_limit(self) -> None:
        """Keep the existing non-raising behavior for other stats callers."""
        client = object.__new__(Mill)
        client.cached_request = AsyncMock(side_effect=TooManyRequestsError("rate limited"))

        result = await client.fetch_stats("heater", 2026, 12, 8, "hourly")

        self.assertEqual(result, {})

    async def test_fetch_stats_can_propagate_rate_limit(self) -> None:
        """Allow historical callers to stop their request batch on a 429."""
        client = object.__new__(Mill)
        client.cached_request = AsyncMock(side_effect=TooManyRequestsError("rate limited"))

        with self.assertRaises(TooManyRequestsError):
            await client.fetch_stats(
                "heater",
                2026,
                12,
                8,
                "hourly",
                raise_on_rate_limit=True,
            )

    async def test_historic_fetch_stops_after_first_rate_limit(self) -> None:
        """Return any data already fetched and make no later day requests."""
        fetched_stats = {
            "energyUsage": {
                "items": [
                    {
                        "startPeriod": "2026-12-07T00:00:00+00:00",
                        "value": 750,
                    }
                ]
            }
        }
        client = SimpleNamespace(
            fetch_stats=AsyncMock(side_effect=[fetched_stats, TooManyRequestsError("rate limited")])
        )

        result = await Mill.fetch_historic_energy_usage(client, "heater", n_days=4)

        self.assertEqual(len(client.fetch_stats.await_args_list), 2)
        self.assertTrue(client.fetch_stats.await_args_list[0].kwargs["raise_on_rate_limit"])
        self.assertTrue(client.fetch_stats.await_args_list[1].kwargs["raise_on_rate_limit"])
        timestamp = dt.datetime.fromisoformat("2026-12-07T00:00:00+00:00")
        self.assertEqual(result, {timestamp: 0.75})
