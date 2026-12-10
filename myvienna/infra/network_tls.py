"""Load OS-exported public trust roots for a Windows Python without a CA bundle."""
from functools import lru_cache
import os
from pathlib import Path
import ssl

@lru_cache(maxsize=1)
def local_tls():
    ctx=ssl.create_default_context()
    if os.name=="nt" and not ctx.cert_store_stats()["x509_ca"]:
        p=Path(os.environ["LOCALAPPDATA"])/"MyViennaPg18"/"windows-trusted-roots.pem"
        ctx.load_verify_locations(cafile=str(p))
    return ctx
