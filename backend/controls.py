from pathlib import Path
from dotenv import dotenv_values
from backend.nova import connect


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def get_controller():
    settings = dotenv_values(
        ENV_FILE,
        encoding="utf-8-sig",
        interpolate=False
    )

    url = settings.get("OS_AUTH_URL")
    key = settings.get("CLOUDPILOT_CONTROL_ID")
    secret = settings.get("CLOUDPILOT_CONTROL_SECRET")

    if not all([url, key, secret]):
        raise RuntimeError(
            "Controller credentials are missing"
        )

    return connect(url, key, secret)


def start_server(conn, server_id):
    server = conn.compute.get_server(server_id)

    if server.status != "SHUTOFF":
        raise ValueError("Server must be SHUTOFF")

    conn.compute.start_server(server)


def stop_server(conn, server_id):
    server = conn.compute.get_server(server_id)

    if server.status != "ACTIVE":
        raise ValueError("Server must be ACTIVE")

    conn.compute.stop_server(server)


def reboot_server(conn, server_id):
    server = conn.compute.get_server(server_id)

    if server.status != "ACTIVE":
        raise ValueError("Server must be ACTIVE")

    conn.compute.reboot_server(
        server,
        reboot_type="SOFT"
    )


def test_connection():
    conn = get_controller()

    try:
        auth = conn.session.auth.get_access(conn.session)

        print("=" * 45)
        print("CloudPilot VM Controller")
        print("=" * 45)

        print("Username:", auth.username)
        print("Project:", auth.project_name)
        print("Roles:", auth.role_names)

        if "member" not in auth.role_names:
            raise PermissionError("Member role required")

        print("\nAvailable Servers:")

        for server in conn.compute.servers():
            print("-" * 45)
            print("Name:", server.name)
            print("ID:", server.id)
            print("Status:", server.status)

        print("\n[SUCCESS] Controller connected")

    finally:
        conn.close()


if __name__ == "__main__":
    test_connection()