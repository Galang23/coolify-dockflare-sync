import base64
import httpx

from coolify_dockflare_sync.coolify import CoolifyClient, parse_fqdn


def test_parse_fqdn_handles_urls_and_lists():
    assert parse_fqdn("https://app.example.com/api, http://two.example.com:8080") == {
        "app.example.com",
        "two.example.com",
    }
    assert parse_fqdn(["https://a.example.com", "b.example.com."]) == {
        "a.example.com",
        "b.example.com",
    }


def test_get_desired_routes_with_dynamic_target_labels():
    encoded_label = base64.b64encode(b"dockflare.service=http://10.0.0.5:3000\n").decode()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/applications":
            return httpx.Response(
                200,
                json=[
                    {"fqdn": "https://app1.example.com"},
                    {
                        "fqdn": "https://app2.example.com",
                        "custom_labels": encoded_label,
                    },
                ],
            )
        if request.url.path == "/api/v1/services":
            return httpx.Response(
                200,
                json=[
                    {
                        "custom_labels": "dockflare.service=http://svc-proxy:9000",
                        "applications": [{"fqdn": "https://svc.example.com"}],
                    }
                ],
            )
        return httpx.Response(404)

    client = CoolifyClient("https://coolify.example.com", "tok")
    client._client = httpx.Client(
        base_url="https://coolify.example.com",
        transport=httpx.MockTransport(handler),
    )

    routes = client.get_desired_routes("http://localhost:8180")
    assert routes == {
        "app1.example.com": "http://localhost:8180",
        "app2.example.com": "http://10.0.0.5:3000",
        "svc.example.com": "http://svc-proxy:9000",
    }
