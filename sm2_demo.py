"""Local SM2/SM3 integration checks on synthetic signed-receipt fixtures."""

import argparse
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from fault_sets import historical_bound


SIGNING_ID = "EI-CA2-LAB-SM2"
REGISTRY_VERSION = "lab-1"


@dataclass(frozen=True)
class SignedMessage:
    body: dict
    signature: bytes


@dataclass(frozen=True)
class Witness:
    public_key: Path
    dependencies: int
    clock_error_ms: int


def canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def receipt_digest(receipt: SignedMessage) -> str:
    signed = {"body": receipt.body, "signature": receipt.signature.hex()}
    return hashlib.new("sm3", canonical(signed)).hexdigest()


class OpenSSL:
    def __init__(self, cli: str, workdir: Path):
        self.cli = cli
        self.workdir = workdir

    def run(self, *args, data=None, check=True):
        return subprocess.run([self.cli, *map(str, args)], input=data, capture_output=True,
                              check=check, cwd=self.workdir, timeout=15)

    def make_key(self, name: str) -> tuple[Path, Path]:
        private = self.workdir / f"{name}.pem"
        public = self.workdir / f"{name}-pub.pem"
        self.run("genpkey", "-algorithm", "SM2", "-out", private)
        self.run("pkey", "-in", private, "-pubout", "-out", public)
        return private, public

    def sign(self, body: dict, private: Path) -> SignedMessage:
        result = self.run("dgst", "-sm3", "-sign", private, "-sigopt",
                          f"distid:{SIGNING_ID}", data=canonical(body))
        return SignedMessage(body, result.stdout)

    def verify(self, signed: SignedMessage, public: Path) -> bool:
        with TemporaryDirectory(dir=self.workdir) as folder:
            signature = Path(folder) / "signature.bin"
            signature.write_bytes(signed.signature)
            result = self.run("dgst", "-sm3", "-verify", public, "-signature", signature,
                              "-sigopt", f"distid:{SIGNING_ID}", data=canonical(signed.body),
                              check=False)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
        return result.returncode == 0


def evaluate(crypto, receipt, station_key, attestations, registry, faults, lower_bound):
    if (receipt.body.get("type") != "dispatch-receipt"
            or not crypto.verify(receipt, station_key)):
        return "invalid_receipt_signature"
    digest = receipt_digest(receipt)
    verified = []
    for attestation in attestations:
        body = attestation.body
        witness_name = body.get("witness")
        if not isinstance(witness_name, str):
            continue
        witness = registry.get(witness_name)
        seen = body.get("seen_at_ms")
        if (witness is None or body.get("type") != "existence-attestation"
                or body.get("record_sm3") != digest or body.get("registry") != REGISTRY_VERSION
                or type(seen) is not int or seen < 0):
            continue
        if crypto.verify(attestation, witness.public_key):
            verified.append((witness.dependencies, seen + witness.clock_error_ms))
    return "proved_before_cutoff" if historical_bound(verified, faults) < lower_bound else "defer"


def check(crypto: OpenSSL) -> dict:
    station_private, station_public = crypto.make_key("station")
    receipt = crypto.sign({"type": "dispatch-receipt", "order": "synthetic-001",
                           "station": "lab-s1", "sequence": 1}, station_private)
    other = crypto.sign({**receipt.body, "sequence": 2}, station_private)
    registry = {}
    attestations = []
    for name, deps, time in (("ab", 3, 420), ("bc", 6, 550), ("ac", 5, 620), ("tsa", 0, 490)):
        private, public = crypto.make_key(name)
        registry[name] = Witness(public, deps, 40)
        body = {"type": "existence-attestation", "registry": REGISTRY_VERSION, "witness": name,
                "record_sm3": receipt_digest(receipt), "seen_at_ms": time}
        attestations.append(crypto.sign(body, private))
    ab, bc, ac, tsa = attestations
    cases = (
        ("overlapping_triangle", receipt, (ab, bc, ac), 700, "proved_before_cutoff"),
        ("two_overlapping_sources", receipt, (ab, bc), 700, "defer"),
        ("duplicate_witness", receipt, (ab, ab), 700, "defer"),
        ("other_signed_receipt", other, (ab, bc, ac), 700, "defer"),
        ("modified_attestation", receipt, (ab, bc, replace(ac, body={**ac.body, "seen_at_ms": 320})),
         700, "defer"),
        ("cutoff_equality", receipt, (ab, bc, ac), 660, "defer"),
        ("trusted_tsa_alone", receipt, (tsa,), 700, "proved_before_cutoff"),
        ("modified_receipt", replace(receipt, body={**receipt.body, "sequence": 3}),
         (ab, bc, ac), 700, "invalid_receipt_signature"),
    )
    outputs = {}
    for name, record, proofs, cutoff, expected in cases:
        decision = evaluate(crypto, record, station_public, proofs, registry, (1, 2, 4), cutoff)
        if decision != expected:
            raise AssertionError(f"{name}: expected {expected}, got {decision}")
        outputs[name] = decision
    return {"openssl": crypto.run("version").stdout.decode().strip(), "cases": outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("sm2_results.json"))
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ei-ca2-sm2-") as folder:
        results = check(OpenSSL(args.openssl, Path(folder).resolve()))
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"{len(results['cases'])} SM2/SM3 integration checks passed")


if __name__ == "__main__":
    main()
