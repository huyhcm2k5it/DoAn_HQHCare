"""Run AI locally with the service's private .env file."""

import argparse
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


def configure():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()
    configure()
    uvicorn.run("app.main:app", host=args.host, port=args.port, access_log=False)


if __name__ == "__main__":
    main()
