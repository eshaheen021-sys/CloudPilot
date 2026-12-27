"""Local dashboard. The lab gateway accepts only the Windows host."""
import json
import os
from pathlib import Path

import uvicorn

key = json.loads((Path(os.environ["CREDENTIALS_DIRECTORY"]) / "reader").read_text())
os.environ.update(OS_APPLICATION_CREDENTIAL_ID=key["id"], OS_APPLICATION_CREDENTIAL_SECRET=key["secret"],
                  CLOUDPILOT_LAB="1")
uvicorn.run("backend.main:app", host="127.0.0.1", port=18080, proxy_headers=False, access_log=False)
