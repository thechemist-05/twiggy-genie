"""Make the key that opens a restaurant's order queue: python -m app.kitchen_key R001

The key is shown once. Running this again replaces it.
"""

import argparse
import sys

from app.db import transaction
from app.errors import DomainError
from app.services import kitchen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("restaurant_id", help="for example R001")
    try:
        with transaction() as session:
            key = kitchen.create_key(session, parser.parse_args().restaurant_id)
    except DomainError as exc:
        print(exc.message, file=sys.stderr)
        return 1
    print(key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
