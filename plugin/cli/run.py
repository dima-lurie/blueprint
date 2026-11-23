# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2.12,<3"]
# ///
import sys

from blueprint.cli.main import main

sys.exit(main(sys.argv[1:]))
