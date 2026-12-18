import base64
import httpx

from coolify_dockflare_sync.config import ServerTarget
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


def test_get_desired_routes_auto_scheme_and_server_targets():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/applications":
            return httpx.Response(
                200,
                json=[
                    {
                        "fqdn": "https://idp.example.com,http://pdf.example.com",
                        "destination": {"server": {"name": "localhost", "uuid": "s1"}},
                    },
                    {
                        "fqdn": "http://arm-app.example.com,https://arm-ssl.example.com",
                        "destination": {"server": {"name": "armple", "uuid": "s2"}},
                    },
                    {
                        "fqdn": "https://override.example.com",
                        "destination": {"server": {"name": "armple", "uuid": "s2"}},
                        "custom_labels": "dockflare.service=http://100.83.190.67:9999",
                    },
                ],
            )
        if request.url.path == "/api/v1/services":
            return httpx.Response(
                200,
                json=[
                    {
                        "destination": {"server": {"name": "armple", "uuid": "s2"}},
                        "applications": [
                            {"fqdn": "http://arm-svc.example.com"},
                            {"fqdn": "https://arm-svc-ssl.example.com"},
                        ],
                    }
                ],
            )
        return httpx.Response(404)

    client = CoolifyClient("https://coolify.example.com", "tok")
    client._client = httpx.Client(
        base_url="https://coolify.example.com",
        transport=httpx.MockTransport(handler),
    )

    routes = client.get_desired_routes(
        "http://coolify-proxy:80",
        server_targets={
            "armple": ServerTarget(
                http_service="http://100.83.190.67:8180",
                https_service="https://100.83.190.67:8443",
            )
        },
        auto_scheme=True,
    )
    assert routes == {
        "idp.example.com": "https://coolify-proxy:443",
        "pdf.example.com": "http://coolify-proxy:80",
        "arm-app.example.com": "http://100.83.190.67:8180",
        "arm-ssl.example.com": "https://100.83.190.67:8443",
        "override.example.com": "http://100.83.190.67:9999",
        "arm-svc.example.com": "http://100.83.190.67:8180",
        "arm-svc-ssl.example.com": "https://100.83.190.67:8443",
    }

    routes_no_auto = client.get_desired_routes(
        "http://coolify-proxy:80",
        auto_scheme=False,
    )
    assert routes_no_auto["idp.example.com"] == "http://coolify-proxy:80"
