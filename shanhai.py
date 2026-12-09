"""Command-line entry point for ShanHai Library."""
import sys

from src.library import main

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(str(error))
