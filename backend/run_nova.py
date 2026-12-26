"""Interactive Nova-only dashboard launcher."""
import os
from getpass import getpass

import uvicorn


def main():
    default = "http://192.168.56.10/identity/v3"
    if not os.getenv("OS_AUTH_URL"):
        os.environ["OS_AUTH_URL"] = input(f"Keystone URL [{default}]: ").strip() or default
    if not os.getenv("OS_APPLICATION_CREDENTIAL_ID"):
        os.environ["OS_APPLICATION_CREDENTIAL_ID"] = input("Credential ID: ").strip()
    if not os.getenv("OS_APPLICATION_CREDENTIAL_SECRET"):
        os.environ["OS_APPLICATION_CREDENTIAL_SECRET"] = getpass("Credential Secret: ").strip()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8080)


if __name__ == "__main__":
    main()
