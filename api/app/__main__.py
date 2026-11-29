"""Entry point: validate configuration, then start the API server."""

import sys

from app.config import ConfigError, load_settings


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"AgriWise API startup error: {exc}", file=sys.stderr, flush=True)
        return 2

    import uvicorn

    from app.main import create_app

    print(f"AgriWise API starting in {settings.data_mode} mode", flush=True)
    uvicorn.run(create_app(settings), host="0.0.0.0", port=8000, access_log=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
