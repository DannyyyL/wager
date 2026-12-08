import asyncio
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from fastapi.testclient import TestClient
from wager.ui.app import app
from wager.server import initialize


async def test_stdio_and_cli(offline):
    exe = shutil.which("wager")
    for args,needle in [(["--help"],"warmup"),(["init"],"Ollama"),(["roster"],"historian-g1")]:
        p = subprocess.run([exe,*args],capture_output=True,timeout=30)
        assert p.returncode==0 and needle.encode() in p.stdout
    async with stdio_client(StdioServerParameters(command=exe,args=["serve"],env=dict(os.environ))) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            assert len((await client.list_tools()).tools)==4
            assert "historian-g1" in (await client.read_resource("wager://roster")).contents[0].text


def test_dashboard(offline):
    initialize()
    with TestClient(app) as client,client.websocket_connect("/ws") as ws:
        assert len(ws.receive_json()["bettors"])==5
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([shutil.which("wager"),"ui","--port",str(port)])
    try:
        deadline = time.monotonic()+30
        while time.monotonic()<deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}",timeout=1) as response:
                    assert b"Wager Trading Floor" in response.read()
                break
            except OSError:
                assert proc.poll() is None
        else:
            raise AssertionError("Dashboard did not start")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
