"""DNS verification helpers."""

from __future__ import annotations

import dns.asyncresolver
from dns.exception import DNSException
from dns.resolver import NXDOMAIN, NoAnswer

from dooservice_models import DomainVerificationResult

from .errors import DnsResolutionError


class CnameResolver:
    """What public DNS answers for a name."""

    @staticmethod
    async def verify_cname_record(domain: str, expected_target: str) -> DomainVerificationResult:
        expected = expected_target.rstrip(".")
        try:
            answers = await dns.asyncresolver.resolve(domain, "CNAME")
        except (NXDOMAIN, NoAnswer):
            return DomainVerificationResult(
                domain=domain,
                expected_target=expected,
                verified=False,
                reason="record not found",
            )
        except DNSException as error:
            raise DnsResolutionError(domain, str(error)) from error

        resolved = [str(answer.target).rstrip(".") for answer in answers]
        if expected in resolved:
            return DomainVerificationResult(
                domain=domain,
                expected_target=expected,
                verified=True,
                resolved_target=expected,
            )
        return DomainVerificationResult(
            domain=domain,
            expected_target=expected,
            verified=False,
            resolved_target=resolved[0] if resolved else None,
            reason="target mismatch",
        )
