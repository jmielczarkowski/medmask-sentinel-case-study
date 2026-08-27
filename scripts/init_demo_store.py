from __future__ import annotations

import argparse
import getpass
from pathlib import Path

from medmask.config import PROJECT_ROOT
from medmask.production_store import ProductionStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a local MedMask user without embedding credentials in source")
    parser.add_argument("email")
    parser.add_argument("display_name")
    parser.add_argument("--role", choices=("reviewer", "senior_reviewer", "admin"), default="reviewer")
    parser.add_argument("--database", type=Path, default=PROJECT_ROOT / "data" / "runtime" / "medmask.db")
    args = parser.parse_args()
    password = getpass.getpass("Password (minimum 12 characters): ")
    user_id = ProductionStore(args.database).create_user(args.email, args.display_name, args.role, password)
    print(f"Created {args.role} user {user_id}; password was not stored in plaintext.")


if __name__ == "__main__":
    main()
