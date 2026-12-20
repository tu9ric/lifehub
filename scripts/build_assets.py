"""Version offline shell by actual asset contents; no build service needed."""
import hashlib,re
from pathlib import Path
root=Path(__file__).resolve().parent.parent
files=sorted(p for p in (root/'static').rglob('*') if p.is_file() and p.name!='sw.js')
hash=hashlib.sha256()
for p in files:hash.update(str(p.relative_to(root)).encode());hash.update(p.read_bytes())
sw=root/'static/sw.js'
sw.write_text(re.sub(r"const CACHE='[^']+'",f"const CACHE='orbit-shell-{hash.hexdigest()[:16]}'",sw.read_text()))
