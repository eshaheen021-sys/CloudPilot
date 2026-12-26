"""Local interactive launcher. Run from the repository root."""
import os
from getpass import getpass

import uvicorn

if __name__ == "__main__":
    os.environ["OS_AUTH_URL"] = input("Keystone URL [http://192.168.56.10/identity/v3]: ").strip() or "http://192.168.56.10/identity/v3"
    os.environ["OS_APPLICATION_CREDENTIAL_ID"] = input("Credential ID: ").strip()
    os.environ["OS_APPLICATION_CREDENTIAL_SECRET"] = getpass("Credential Secret: ").strip()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8080)
