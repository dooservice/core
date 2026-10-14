"""The certificate a server on a private network serves, and the key that stays here.

A server nobody can reach from the internet cannot answer an HTTP-01 challenge, so
its certificate is issued elsewhere: the orchestrator validates over DNS in the
platform's own zone. What it needs from this machine is a signing request, and what
comes back is the signed certificate. Both are public documents, so nothing secret
crosses the bus — the private key is made here, kept at 0600, and never sent.

Traefik picks the certificate up through its file provider, which watches the
directory, so a renewal takes effect without restarting the proxy or dropping a
single connection.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

KEY_FILE = "server.key"
CERTIFICATE_FILE = "server.crt"
DYNAMIC_FILE = "certificates.yml"
MOUNT = "/certs"
KEY_BITS = "2048"
OPENSSL_TIMEOUT_SECONDS = 30


class OpensslUnavailableError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("openssl is not installed on this server, so no signing request can be made")


class SigningFailedError(RuntimeError):
    def __init__(self, detail: str) -> None:
        super().__init__(f"could not build the signing request: {detail}")


class CertificateStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    @property
    def key_path(self) -> Path:
        return self.directory / KEY_FILE

    @property
    def certificate_path(self) -> Path:
        return self.directory / CERTIFICATE_FILE

    def installed(self) -> bool:
        return self.certificate_path.exists() and self.key_path.exists()

    async def signing_request(self, domains: list[str]) -> str:
        """A CSR for these names, over a key created here the first time and kept after.

        The key outlives the certificate on purpose: renewing reuses it, so a renewal
        that fails halfway leaves the proxy serving what it already had.
        """
        names = [domain.strip().lower().rstrip(".") for domain in domains if domain.strip()]
        if not names:
            raise SigningFailedError("no domain to ask a certificate for")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.directory.chmod(0o700)
        if not self.key_path.exists():
            await self.run(["openssl", "genrsa", "-out", str(self.key_path), KEY_BITS])
            self.key_path.chmod(0o600)
        alternatives = ",".join(f"DNS:{name}" for name in names)
        return await self.run(
            [
                "openssl",
                "req",
                "-new",
                "-key",
                str(self.key_path),
                "-subj",
                f"/CN={names[0]}",
                "-addext",
                f"subjectAltName={alternatives}",
            ]
        )

    def install(self, certificate: str) -> None:
        """Write the signed certificate and tell Traefik where both halves are."""
        if "BEGIN CERTIFICATE" not in certificate:
            raise SigningFailedError("what arrived is not a certificate")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.certificate_path.write_text(certificate if certificate.endswith("\n") else certificate + "\n")
        self.certificate_path.chmod(0o644)
        (self.directory / DYNAMIC_FILE).write_text(
            f"tls:\n  certificates:\n    - certFile: {MOUNT}/{CERTIFICATE_FILE}\n      keyFile: {MOUNT}/{KEY_FILE}\n",
        )

    @staticmethod
    async def run(command: list[str]) -> str:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as error:
            raise OpensslUnavailableError from error
        try:
            out, err = await asyncio.wait_for(process.communicate(), timeout=OPENSSL_TIMEOUT_SECONDS)
        except TimeoutError as error:
            process.kill()
            raise SigningFailedError("openssl did not finish") from error
        if process.returncode != 0:
            raise SigningFailedError(err.decode().strip().splitlines()[-1] if err else "openssl failed")
        return out.decode()
