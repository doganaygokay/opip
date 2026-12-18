import os

# The password is the only setting without a default; unit tests never connect.
os.environ.setdefault("OPIP_ENVIRONMENT", "test")
os.environ.setdefault("OPIP_DB_PASSWORD", "unused")
