import subprocess
import sys
from pathlib import Path

# Find the data folder containing this script.
DATA_DIR = Path(__file__).resolve().parent


def rebuild_database():
    # Run these scripts in order:
    # 1. Regenerate the combined CSV using our teammate's script.
    # 2. Import that CSV into SQLite.
    for script in ("combine_data.py", "import_matches.py"):
        subprocess.run(
            # Use the same Python environment running this rebuild script.
            [sys.executable, str(DATA_DIR / script)],

            # Stop if a script fails; do not continue to the next step.
            check=True,
        )


# Run the rebuild only when this file is executed directly.
if __name__ == "__main__":
    rebuild_database()