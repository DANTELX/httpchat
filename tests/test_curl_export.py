"""Unit tests for curl command export and secret masking."""

from httpchat.http_engine.curl_export import mask_header_value, to_curl
from httpchat.models import BodyMode, MultipartPart, RequestBody, RequestMessage


def test_mask_header_value() -> None:
    assert mask_header_value("Authorization", "Bearer super-secret-jwt") == "Bearer ••••••••"
    assert mask_header_value("Cookie", "sid=abc123; theme=dark") == "sid=••••••••; theme=••••••••"
    assert (
        mask_header_value("Set-Cookie", "sid=abc123; HttpOnly; Secure")
        == "sid=••••••••; HttpOnly; Secure"
    )
    assert mask_header_value("X-Api-Key", "secret") == "••••••••"
    assert mask_header_value("Content-Type", "application/json") == "application/json"


def test_to_curl_masks_secrets_by_default() -> None:
    req = RequestMessage(
        id="msg_01",
        method="POST",
        url="https://api.example.com/items",
        headers={
            "Authorization": "Bearer secret-token",
            "Content-Type": "application/json",
        },
        body=RequestBody(mode=BodyMode.JSON, content='{"name":"widget"}'),
    )

    masked = to_curl(req, mask_secrets=True)
    assert "secret-token" not in masked
    assert "Bearer ••••••••" in masked
    assert "-X POST" in masked
    assert "-d" in masked

    unmasked = to_curl(req, mask_secrets=False)
    assert "Bearer secret-token" in unmasked


def test_to_curl_multipart_and_binary() -> None:
    mp_req = RequestMessage(
        id="msg_02",
        method="POST",
        url="https://api.example.com/upload",
        headers={"Content-Type": "multipart/form-data; boundary=abc"},
        body=RequestBody(
            mode=BodyMode.MULTIPART,
            parts=[
                MultipartPart(field_name="note", value="hello"),
                MultipartPart(field_name="file", file_path="/tmp/doc.pdf"),
            ],
        ),
    )
    cmd = to_curl(mp_req)
    assert "-F" in cmd
    assert "file=@/tmp/doc.pdf" in cmd
    assert "boundary=abc" not in cmd

    bin_req = RequestMessage(
        id="msg_03",
        method="PUT",
        url="https://api.example.com/blob",
        body=RequestBody(mode=BodyMode.BINARY, file_path="/tmp/data.bin"),
    )
    bin_cmd = to_curl(bin_req)
    assert "--data-binary" in bin_cmd
    assert "@/tmp/data.bin" in bin_cmd
