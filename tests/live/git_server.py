"""A private git repo on this Mac, served over HTTPS to whoever signs in. kitroll doesn't take a repo that is only a
folder: it wants an HTTPS or SSH URL, and asks the server without a sign-in whether the repo is private."""

import base64
import os
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

USER, PASSWORD = "tester", "made-up-passw0rd"


class GitServer:
    """Serves the bare repo my-macs.git in a new folder, until close."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir()
        self.repo = folder / "my-macs.git"
        subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(self.repo)], check=True)
        # What a client has to trust, and send
        self.certificate = folder / "certificate.pem"
        self.sign_in = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        key = folder / "key.pem"
        make = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost"]
        make += ["-addext", "subjectAltName=DNS:localhost", "-keyout", str(key), "-out", str(self.certificate)]
        subprocess.run(make, check=True, capture_output=True)

        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(self.certificate, key)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(folder, self.sign_in))
        self._server.socket = tls.wrap_socket(self._server.socket, server_side=True)
        self.url = f"https://localhost:{self._server.server_port}/{self.repo.name}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def _handler(folder: Path, sign_in: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        """Hands each request to git's own program for this, git http-backend, once it is signed in."""

        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            body = self._body()
            if self.headers.get("Authorization") != sign_in:
                self._answer(401, [("WWW-Authenticate", 'Basic realm="git"')], b"")
                return
            path, _, query = self.path.partition("?")
            asked = {
                "GIT_PROJECT_ROOT": str(folder),
                "GIT_HTTP_EXPORT_ALL": "1",
                "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
                "REMOTE_USER": USER,
                "REQUEST_METHOD": self.command,
                "PATH_INFO": path,
                "QUERY_STRING": query,
                "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                "CONTENT_LENGTH": str(len(body)),
                "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", ""),
            }
            said = subprocess.run(["git", "http-backend"], input=body, env=os.environ | asked, stdout=subprocess.PIPE)
            head, _, text = said.stdout.partition(b"\r\n\r\n")
            headers = [
                (name, value) for name, _, value in (line.partition(": ") for line in head.decode().split("\r\n"))
            ]
            status = next((int(value.split()[0]) for name, value in headers if name == "Status"), 200)
            self._answer(status, [header for header in headers if header[0] != "Status"], text)

        do_POST = do_GET

        def _body(self) -> bytes:
            if self.headers.get("Transfer-Encoding", "").lower() != "chunked":
                return self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = b""
            while size := int(self.rfile.readline(), 16):
                body += self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
            return body

        def _answer(self, status: int, headers: list[tuple[str, str]], text: bytes) -> None:
            self.send_response(status)
            for name, value in [*headers, ("Content-Length", str(len(text)))]:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, format: str, *args: object) -> None:
            """Not on the screen, between the lines of the test."""

    return Handler
