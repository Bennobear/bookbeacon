"""Exercise the real aiohttp transport against an isolated loopback fixture."""

import unittest
from datetime import UTC, datetime, timedelta

import aiohttp
from aiohttp import web

from bookorbit_rpc.config import Settings
from bookorbit_rpc.providers.base import ProviderError
from bookorbit_rpc.providers.komga import KomgaProvider


class HTTPIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.calls: list[str] = []
        app = web.Application()

        async def identity(request: web.Request) -> web.Response:
            self.calls.append('identity')
            if request.headers.get('X-API-Key') != 'fixture-key':
                return web.Response(status=401)
            return web.json_response({'id': 'user'})

        async def books(request: web.Request) -> web.Response:
            self.calls.append('books')
            if request.headers.get('X-API-Key') != 'fixture-key':
                return web.Response(status=401)
            self.assertEqual(
                await request.json(),
                {'condition': {'readStatus': {'operator': 'is', 'value': 'IN_PROGRESS'}}},
            )
            self.assertEqual(request.query.get('sort'), 'readProgress.readDate,desc')
            return web.json_response(
                {
                    'content': [
                        {
                            'id': 'fixture-book',
                            'metadata': {'title': 'Fixture book'},
                            'media': {'mediaType': 'application/zip', 'pagesCount': 100},
                            'readProgress': {
                                'page': 42,
                                'readDate': (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
                            },
                        }
                    ]
                }
            )

        async def redirect(request: web.Request) -> web.Response:
            self.calls.append('redirect')
            raise web.HTTPFound('/api/v2/users/me')

        async def bad_json(request: web.Request) -> web.Response:
            return web.Response(text='not a JSON response')

        app.router.add_get('/api/v2/users/me', identity)
        app.router.add_post('/api/v1/books/list', books)
        app.router.add_get('/redirect', redirect)
        app.router.add_get('/bad-json', bad_json)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, '127.0.0.1', 0)
        try:
            await site.start()
        except OSError as exc:
            self.skipTest(f'Loopback sockets unavailable: {type(exc).__name__}')
        port = runner.addresses[0][1]
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3))
        self.addAsyncCleanup(self.session.close)
        self.provider = KomgaProvider(
            self.session, Settings(f'http://127.0.0.1:{port}', 'fixture-key', '123')
        )

    async def test_real_transport_and_normalization(self) -> None:
        await self.provider.authenticate()
        (activity,) = await self.provider.reading_activities()
        self.assertEqual(activity.percentage, 42)
        self.assertEqual(self.calls, ['identity', 'books'])

    async def test_real_transport_rejects_redirects(self) -> None:
        with self.assertRaises(ProviderError) as error:
            await self.provider.request('/redirect')
        self.assertEqual(error.exception.status, 302)
        self.assertEqual(self.calls, ['redirect'])

    async def test_real_transport_rejects_invalid_json(self) -> None:
        with self.assertRaises(ProviderError):
            await self.provider.request('/bad-json')
