import httpx

from coolify_dockflare_sync.dockflare import DockFlareClient


def test_upsert_retries_on_429():
    attempts = 0
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "rate_limited"})
        return httpx.Response(201, json={"status": "ok"})

    client = DockFlareClient(
        "https://df.example.com",
        "key",
        sleep_fn=lambda sec: slept.append(sec),
    )
    client._client = httpx.Client(
        base_url="https://df.example.com",
        transport=httpx.MockTransport(handler),
    )

    res = client.upsert_manual_rule(
        hostname="app.example.com",
        service="http://localhost:8180",
        tunnel_id="tun-1",
    )
    assert res == {"status": "ok"}
    assert attempts == 2
    assert slept == [2.0]


def test_delete_manual_rule_handles_404():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"status": "error"})

    client = DockFlareClient("https://df.example.com", "key")
    client._client = httpx.Client(
        base_url="https://df.example.com",
        transport=httpx.MockTransport(handler),
    )
    assert client.delete_manual_rule("missing.example.com") is False
