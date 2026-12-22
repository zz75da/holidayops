"""Generate the RS256 key pair used by the back-office (sign) and the API (verify).

Usage: python -m holidayops_core.auth.keygen [output_dir]   (default: ./secrets)
Existing keys are never overwritten. Key material is never printed.
"""

import sys
from pathlib import Path

from holidayops_core.auth.tokens import generate_rsa_keypair

PRIVATE_NAME = "jwt_private.pem"
PUBLIC_NAME = "jwt_public.pem"


def ensure_keypair(out_dir: Path) -> bool:
    """Create the key pair if missing. Return True when new keys were written."""
    private_path, public_path = out_dir / PRIVATE_NAME, out_dir / PUBLIC_NAME
    if private_path.exists() and public_path.exists():
        return False
    if private_path.exists() != public_path.exists():
        raise SystemExit(f"Incomplete key pair in {out_dir}: remove both files and retry.")
    out_dir.mkdir(parents=True, exist_ok=True)
    private_pem, public_pem = generate_rsa_keypair()
    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)
    return True


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    out_dir = Path(args[0]) if args else Path("secrets")
    created = ensure_keypair(out_dir)
    state = "created" if created else "already present"
    print(f"JWT key pair {state} in {out_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
