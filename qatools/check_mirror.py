"""Prevent drift between Render and GitHub Pages public preview assets."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for path in ('index.html', 'qatools/actions.js', 'qatools/interactions.html'):
    source = root / path
    target = root / 'server' / 'preview' / source.name
    if source.read_bytes() != target.read_bytes():
        raise SystemExit(f'Mirror mismatch: {path}')
print('3 shared preview assets match')
