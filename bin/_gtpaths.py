"""Agent-neutral user state. Project artifacts remain local to the project."""
import os
from pathlib import Path


def home():
    return Path(os.environ.get("GOLDENTOKENS_HOME") or Path.home() / ".goldentokens").expanduser().resolve()


def state_path(name):
    return str(home() / name)
