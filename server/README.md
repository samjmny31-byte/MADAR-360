# MADAR 360 • R56X

تشغيل تجريبي ببيانات اصطناعية فقط. هذه نسخة الخادم المتاحة حتى R56X، ولا تشمل امتداد التقويم R57B أو دمج بوابة R57C.2. لا تضع بيانات حقيقية أو أسراراً في المستودع.

## تجربة محلية

Use Python 3.12 in this directory with a fresh virtual environment.

```sh
python -m pip install -r requirements.txt
python run_madar.py
```

The local launcher creates a private trial directory in your home folder. On first launch save the seven passwords immediately. Verify the local test CA before using the local HTTPS endpoint. To run integration tests install requests and run python -m unittest discover -v in this directory.

## Hosted demo

Single Render instance behind managed HTTPS. SQLite runs in a private temporary directory. Versioned encrypted snapshots of the auth and review databases persist in Supabase. Sessions and internal TLS certificates are regenerated. No production imports. Do not run multiple writers.

For a new installation only, provision a dedicated database with the SQL template in migrations, replacing the placeholder with the SHA-256 hex digest of an independent high-entropy token. Configure STATE_HOST, STATE_PUBLIC, STATE_TOKEN and a separate 32-byte STATE_KEY in hex. Set STATE_BOOTSTRAP=yes only for an empty project, then disable it. Keep the encryption key in authorized secure storage separate from the database. Supply independent random TRIAL_ credentials for the seven roles in hosted.py and TRIAL_ADMIN. Initial passwords only apply to new databases. Unassigned positions are disabled by default.

Backups retain the latest 20 successful snapshot writes. State conflicts or storage errors suspend writes. Verify the latest snapshot and deployment logs before recovery. Data is synthetic. No automatic production migration or institutional approvals.
