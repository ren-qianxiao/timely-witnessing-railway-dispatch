"""Check signed prefix commitments with real SM2/SM3 on an offline fixture."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fault_sets import historical_bound
from sm2_demo import OpenSSL, Witness, canonical, receipt_digest


STREAM = "lab-s1:epoch-1"
REGISTRY = "lab-prefix-1"
FAULTS = (1, 2, 4)


def prefix_roots(log):
    root = hashlib.new("sm3", b"EI-CA2:genesis:" + STREAM.encode()).digest()
    roots = [root.hex()]
    for receipt in log:
        root = hashlib.new("sm3", b"EI-CA2:entry:" + root
                           + bytes.fromhex(receipt_digest(receipt))).digest()
        roots.append(root.hex())
    return roots


def audit(crypto, log, signer, witnesses, attestations, cutoff):
    for i, receipt in enumerate(log, 1):
        if (receipt.body.get("stream") != STREAM or receipt.body.get("sequence") != i
                or not crypto.verify(receipt, signer)):
            raise ValueError("invalid station transcript")
    roots = prefix_roots(log)
    usable = []
    for proof in attestations:
        body = proof.body
        identity = body.get("witness")
        witness = witnesses.get(identity) if isinstance(identity, str) else None
        count, time = body.get("count"), body.get("seen_ms")
        if (witness is None or body.get("type") != "prefix-checkpoint" or
                body.get("stream") != STREAM or body.get("registry") != REGISTRY or
                type(count) is not int or not 0 < count < len(roots) or
                type(time) is not int or time < 0 or body.get("root") != roots[count]):
            continue
        if crypto.verify(proof, witness.public_key):
            usable.append((count, time + witness.clock_error_ms, witness.dependencies))
    frontier = min(max((count for count, upper, deps in usable
                        if upper < cutoff and not deps & fault), default=0) for fault in FAULTS)
    per_record = sum(historical_bound(((deps, upper) for count, upper, deps in usable
                                      if index <= count), FAULTS) < cutoff
                     for index in range(1, len(log) + 1))
    if frontier != per_record:
        raise AssertionError("prefix frontier disagrees with per-record audit")
    return frontier


def check(crypto):
    station_key, signer = crypto.make_key("station")
    log = [crypto.sign({"stream": STREAM, "sequence": i, "order": f"lab-{i}"}, station_key)
           for i in range(1, 7)]
    roots = prefix_roots(log)
    keys, witnesses = {}, {}
    for name, deps in (("ab", 3), ("bc", 6), ("ac", 5), ("tsa", 0)):
        private, public = crypto.make_key(name)
        keys[name] = private
        witnesses[name] = Witness(public, deps, 20)

    def stamp(name, count, seen_ms, **fields):
        body = {"type": "prefix-checkpoint", "stream": STREAM, "registry": REGISTRY,
                "witness": name, "count": count, "seen_ms": seen_ms, "root": roots[count], **fields}
        return crypto.sign(body, keys[name])

    abc = (stamp("ab", 6, 100), stamp("bc", 5, 130), stamp("ac", 3, 150))
    alternate = list(log)
    alternate[1] = crypto.sign({**log[1].body, "order": "other-valid-order"}, station_key)
    cases = (
        ("overlapping_prefix_lengths", log, abc, 171, 3),
        ("strict_cutoff", log, abc, 170, 0),
        ("duplicate_observation", log, (abc[0], abc[0], abc[1]), 171, 0),
        ("alternate_valid_transcript", alternate, abc, 171, 0),
        ("unavailable_transcript_tail", log[:5], abc, 171, 0),
        ("mixed_streams", log, (*abc[:2], stamp("ac", 3, 150, stream="lab-s2:epoch-1")), 171, 0),
        ("trusted_anchor_and_late_suffix", log, (*abc, stamp("tsa", 4, 125)), 171, 4),
    )
    decisions = {}
    for name, archive, proofs, cutoff, expected in cases:
        result = audit(crypto, archive, signer, witnesses, proofs, cutoff)
        if result != expected:
            raise AssertionError(f"{name}: expected {expected}, got {result}")
        decisions[name] = result
    data = abc[0]
    return {"openssl": crypto.run("version").stdout.decode().strip(),
            "cases": decisions, "example_checkpoint_body_bytes": len(canonical(data.body)),
            "checkpoint_signature_encoding": "SM2 ASN.1 DER, length varies"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openssl", default="openssl")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("checkpoint_demo_results.json"))
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ei-ca2-checkpoint-") as folder:
        results = check(OpenSSL(args.openssl, Path(folder).resolve()))
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"{len(results['cases'])} signed-prefix integration checks passed")


if __name__ == "__main__":
    main()
