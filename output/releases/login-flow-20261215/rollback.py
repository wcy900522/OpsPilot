from hashlib import sha256
from pathlib import Path
import os, tempfile

live = Path(__file__).resolve().parents[3] / 'frontend/dist/index.html'
backup = Path('/work/my_cmdb/backups/login-flow-20261215')
previous = (backup / 'dist/index.html').read_bytes()
expected = next(row[:64] for row in (backup/'candidate.sha256').read_text().splitlines() if row[66:] == 'index.html')
if sha256(previous).hexdigest() != '58ccf64c69d4efb21aab405c50f539d68dd7c3b12795eeed24d45b84256db702':
    raise RuntimeError('backup changed')
with tempfile.NamedTemporaryFile(dir=live.parent, delete=False) as f:
    f.write(previous)
    f.flush()
    os.fchmod(f.fileno(), 0o644)
    os.fsync(f.fileno())
if sha256(live.read_bytes()).hexdigest() != expected:
    os.unlink(f.name)
    raise RuntimeError('live entry changed')
os.replace(f.name, live)
print(sha256(live.read_bytes()).hexdigest())
