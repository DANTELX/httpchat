"""Integration tests for the built-in local DemoServer."""

import json

from httpchat.demo import DemoServer
from httpchat.http_engine.client import HttpClient
from httpchat.models import BodyMode, RequestBody, SessionState
from httpchat.session.state import SessionStateManager, apply_carryover, detect_carryover


async def test_demo_server_end_to_end_workflow() -> None:
    with DemoServer(port=0) as server:
        state = SessionState()
        mgr = SessionStateManager(state)

        async with HttpClient() as client:
            # 1. Root index
            _req, idx_resp, _ = await client.send("GET", "/", base_url=server.base_url)
            assert idx_resp.status_code == 200
            assert "POST /login" in idx_resp.body

            # 2. Protected profile fails without auth
            _req, unauth_resp, _ = await client.send("GET", "/profile", base_url=server.base_url)
            assert unauth_resp.status_code == 401

            # 3. Login sets Set-Cookie + JWT token -> carry-over -> profile succeeds
            _req, login_resp, _ = await client.send(
                "POST",
                "/login",
                body=RequestBody(mode=BodyMode.JSON, content='{"user":"alice"}'),
                base_url=server.base_url,
            )
            assert login_resp.status_code == 200
            carryover = detect_carryover(login_resp, f"{server.base_url}/login")
            apply_carryover(mgr, carryover)

            _req, auth_resp, _ = await client.send(
                "GET",
                "/profile",
                base_url=server.base_url,
                state=state,
            )
            assert auth_resp.status_code == 200
            assert json.loads(auth_resp.body)["user"] == "alice"

            # 4. Large JSON response
            _req, large_resp, _ = await client.send("GET", "/large", base_url=server.base_url)
            assert large_resp.status_code == 200
            assert json.loads(large_resp.body)["count"] == 120

            # 5. Binary PDF download
            _req, pdf_resp, pdf_bytes = await client.send(
                "GET",
                "/report.pdf",
                base_url=server.base_url,
            )
            assert pdf_resp.status_code == 200
            assert pdf_resp.file_info is not None
            assert pdf_resp.file_info.filename == "quarterly-report.pdf"
            assert pdf_bytes is not None and pdf_bytes.startswith(b"%PDF-1.4")

            # 6. Upload & custom status & slow
            _req, up_resp, _ = await client.send(
                "POST",
                "/upload",
                body=RequestBody(mode=BodyMode.RAW, content="demo-payload"),
                base_url=server.base_url,
            )
            assert json.loads(up_resp.body)["uploaded_bytes"] == 12

            _req, status_resp, _ = await client.send(
                "GET",
                "/status/418",
                base_url=server.base_url,
            )
            assert status_resp.status_code == 418

            _req, slow_resp, _ = await client.send("GET", "/slow", base_url=server.base_url)
            assert slow_resp.status_code == 200
            assert slow_resp.latency_ms >= 300
