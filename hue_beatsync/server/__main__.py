import sys

from fastapi_canon.cli import main

if __name__ == "__main__":
    sys.exit(
        main(
            [
                "serve",
                "--host",
                "127.0.0.1",
                "--port",
                "8765",
                *sys.argv[1:],
                "--app",
                "hue_beatsync.server.main:app",
            ]
        )
    )
