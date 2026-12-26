"""Verify the actual gateway rules without launching dependencies."""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
CONFIG = Path(__file__).resolve().parents[3] / "envoy/envoy.yaml"


def matches(rule, path, method):
    for header in rule.get("headers", []):
        if header["name"] == ":method" and header["string_match"]["exact"] != method:
            return False
    if "path" in rule:
        return rule["path"] == path
    if "prefix" in rule:
        return path.startswith(rule["prefix"])
    return bool(re.fullmatch(rule["safe_regex"]["regex"], path))


def test_only_three_private_post_routes_to_ai():
    if not CONFIG.exists():
        pytest.skip("Requires the gateway in the repository checkout")
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["static_resources"]
    listener = config["listeners"][0]["filter_chains"][0]["filters"][0]["typed_config"]
    routes = listener["route_config"]["virtual_hosts"][0]["routes"]
    (cluster,) = [c for c in config["clusters"] if c["name"] == "ai_service"]
    endpoint = cluster["load_assignment"]["endpoints"][0]["lb_endpoints"][0]["endpoint"]
    assert endpoint["address"]["socket_address"] == {
        "address": "ai",
        "port_value": 8010,
    }
    ai = [r for r in routes if r.get("route", {}).get("cluster") == "ai_service"]
    assert len(ai) == 3
    jwt = next(
        f["typed_config"]
        for f in listener["http_filters"]
        if f["name"] == "envoy.filters.http.jwt_authn"
    )
    assert jwt["providers"]["umc_identity"]["forward"] is True
    for suffix in (
        "sessions",
        "sessions/00000000-0000-0000-0000-000000000001/messages",
        "feedback",
    ):
        path = "/api/v1/chat/" + suffix
        target = next(r for r in routes if matches(r["match"], path, "POST"))
        assert target in ai
        rule = next(r for r in jwt["rules"] if matches(r["match"], path, "POST"))
        assert rule["requires"] == {"provider_name": "umc_identity"}
        route = target["route"]
        if "regex_rewrite" in route:
            rewrite = route["regex_rewrite"]
            internal = re.sub(
                rewrite["pattern"]["regex"], rewrite["substitution"], path
            )
        else:
            internal = route["prefix_rewrite"]
        assert internal == "/chat/" + suffix
        for method in ("GET", "PUT", "PATCH", "DELETE"):
            fallback = next(r for r in routes if matches(r["match"], path, method))
            assert fallback["direct_response"]["status"] == 404
    for path in (
        "/ai/health",
        "/admin/models",
        "/api/v1/chat/admin/models",
        "/api/v1/chat/sessions/a/b/messages",
    ):
        assert not any(matches(r["match"], path, "POST") for r in ai)
