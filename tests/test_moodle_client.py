import httpx
import pytest

from watt_moodle_mcp.moodle_client import MoodleClient, MoodleError, NotAllowedError, flatten_params


def client(handler):
    return MoodleClient("https://m.example", "SECRET", transport=httpx.MockTransport(handler))


def test_flatten_params():
    assert flatten_params({"courses": [{"fullname": "X", "visible": False}], "n": 2}) == [
        ("courses[0][fullname]", "X"), ("courses[0][visible]", "0"), ("n", "2")]


def test_posts_function_and_token():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"sitename": "Demo"})

    assert client(handler).call("core_webservice_get_site_info") == {"sitename": "Demo"}
    assert seen["url"] == "https://m.example/webservice/rest/server.php"
    assert "wsfunction=core_webservice_get_site_info" in seen["body"]


def test_allowlist_refuses_without_network():
    def handler(request):
        raise AssertionError("must not be called")

    with pytest.raises(NotAllowedError):
        client(handler).call("core_course_delete_courses")


def test_moodle_exception_mapped_and_token_redacted():
    def handler(request):
        return httpx.Response(200, json={"exception": "x", "errorcode": "invalidtoken",
                                         "message": "bad token SECRET"})

    with pytest.raises(MoodleError) as e:
        client(handler).call("core_webservice_get_site_info")
    assert e.value.code == "invalidtoken"
    assert "config.toml" in str(e.value)
    assert "SECRET" not in str(e.value)


def test_reads_retry_writes_do_not():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ConnectError("down")

    with pytest.raises(MoodleError, match="reach"):
        client(handler).call("core_course_get_categories")
    assert calls["n"] == 3
    calls["n"] = 0
    with pytest.raises(MoodleError):
        client(handler).call("core_course_create_courses", {"courses": []})
    assert calls["n"] == 1
