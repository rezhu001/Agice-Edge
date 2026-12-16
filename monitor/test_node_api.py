"""Offline unit and ASGI checks. No server, model, or HTTP test client required."""
import json
from pathlib import Path
import tempfile
from unittest import IsolatedAsyncioTestCase, main, mock

import node_api as api


async def get(path, method="GET", host="127.0.0.1:8787"):
    path, _, query = path.partition("?")
    response = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        response.append(message)

    await api.app({"type": "http", "http_version": "1.1", "scheme": "http",
                   "headers": [(b"host", host.encode())], "path": path,
                   "query_string": query.encode(), "method": method,
                   "client": ("127.0.0.1", 1234), "server": ("127.0.0.1", 8787)},
                  receive, send)
    return response[0]["status"], b"".join(m.get("body", b"") for m in response)


class MonitorTests(IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.enterContext(mock.patch.object(api, "DB", Path(directory.name) / "metrics.sqlite3"))

    def test_cpu_delta(self):
        self.assertEqual(api.cpu_usage((20, 5), (40, 10)), 75)
        self.assertIsNone(api.cpu_usage((40, 12), (40, 12)))
        self.assertIsNone(api.cpu_usage(None, None))

    def test_retention(self):
        with mock.patch.object(api, "KEEP", 3):
            for i in range(7):
                api.save({"timestamp": i})
            self.assertEqual([row["timestamp"] for row in api.history(10)], [4, 5, 6])
            self.assertEqual(api.history(1), [{"timestamp": 6}])

    @mock.patch.object(api, "HTTPConnection")
    def test_model_probe(self, conn):
        client = conn.return_value
        response = client.getresponse.return_value.__enter__.return_value
        for code, expected in ((200, "ok"), (503, "unavailable"), (302, "unavailable")):
            response.status = code
            self.assertEqual(api.model_health(), expected)
            client.request.assert_called_with("GET", "/health")
            conn.assert_called_with("127.0.0.1", 8080, timeout=1.5)
        response.status = 200
        self.assertEqual(api.model_health(8084), "ok")
        conn.assert_called_with("127.0.0.1", 8084, timeout=1.5)
        client.request.side_effect = ConnectionRefusedError
        self.assertEqual(api.model_health(), "unavailable")
        self.assertEqual(client.close.call_count, 5)

    async def test_read_only(self):
        with mock.patch.object(api, "model_health", return_value="unavailable"):
            async with api.lifespan(api.app):
                code, body = await get("/healthz")
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body), {"status": "ok", "model": "unavailable", "model_4b": "unavailable"})
                self.assertIn("节点状态".encode(), (await get("/"))[1])
                sample = json.loads((await get("/v1/status"))[1])
                self.assertIn("root_free_gib", sample)
                self.assertEqual(json.loads((await get("/v1/history?limit=1"))[1])["samples"], [sample])
                for limit in ("0", "2881", "text"):
                    self.assertEqual((await get("/v1/history?limit=" + limit))[0], 422)
                self.assertEqual((await get("/v1/status", "POST"))[0], 405)
                self.assertEqual((await get("/v1/status", host="untrusted.local"))[0], 400)
                api.app.state.stored = False
                self.assertEqual((await get("/healthz"))[0], 503)
                self.assertEqual((await get("/v1/status"))[0], 200)


if __name__ == "__main__":
    main()
