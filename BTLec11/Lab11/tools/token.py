"""Print a short-lived token for a local demo shell."""

import argparse

from app.auth.jwt_auth import issue_token
from app.config import Settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", default="demo-user")
    parser.add_argument("--ttl", type=int, default=900)
    args = parser.parse_args()
    settings = Settings.from_env()
    print(issue_token(settings.secret, args.subject, args.ttl))


if __name__ == "__main__":
    main()

