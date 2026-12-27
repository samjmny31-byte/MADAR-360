"""Offline trial backups. Stop the server and use a private local NTFS folder.
The two protected artifacts occupy separate directories as required by R54B.
No TLS material, environment files or unencrypted keys are copied.
"""
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
import tempfile

import protection_r54b as vault
from protection_r54 import NAMES


def _directory(path):
    path = Path(path)
    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)() or not path.is_dir():
        raise ValueError('An existing local directory is required')
    return path.resolve(strict=True)


def create(root: Path, folder: Path, password: str) -> Path:
    """Create and verify a new backup of a stopped trial. Never update an old bundle."""
    data = _directory(_directory(root) / 'data')
    vault.check_data_directory(data)
    for name in NAMES:
        vault.check_private_file(data / name)
    folder = Path(folder)
    if folder.resolve().is_relative_to(data):
        raise ValueError('Backup must be outside the data directory')
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    parent = _directory(folder)
    prefix = datetime.now(timezone.utc).strftime('MADAR-%Y%m%d-%H%M%SZ-')
    bundle = Path(tempfile.mkdtemp(dir=parent, prefix=prefix))
    key = bundle / 'vault' / 'key.vault'
    snapshot = bundle / 'snapshot.madar'
    try:
        key.parent.mkdir(mode=0o700)
        vault.seal_vault(key, password)
        result = vault.backup(data, snapshot, key, password)
        if vault.verify(snapshot, key, password) != result['id']:
            raise ValueError('Backup verification failed')
    except BaseException:
        # Only remove our own files. Do not recursively delete unexpected contents.
        for file in (snapshot, key):
            with suppress(OSError):
                file.unlink()
        for directory in (key.parent, bundle):
            with suppress(OSError):
                directory.rmdir()
        raise
    return bundle


def restore(bundle: Path, target_root: Path, password: str) -> Path:
    """Restore both validated databases into a fresh root, never an existing one."""
    source = _directory(bundle)
    key = _directory(source / 'vault') / 'key.vault'
    snapshot = vault.check_private_file(source / 'snapshot.madar')
    target = Path(target_root)
    if target.resolve().is_relative_to(source):
        raise ValueError('Restore outside the backup bundle')
    # Exclusive creation also rejects an existing empty directory or dangling link.
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        vault.restore(snapshot, key, target / 'data', password)
    except BaseException:
        # R54B already removes an interrupted partial data pair.
        with suppress(OSError):
            target.rmdir()
        raise
    return target
