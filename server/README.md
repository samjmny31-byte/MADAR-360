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

Render terminates HTTPS. Use hosted.py behind its managed HTTPS proxy only. The gateway requires the service hostname, checks POST origins and connects to a separate loopback TLS server with its own trial CA. The data is temporary. All sessions and changes are discarded at restart. The seven TRIAL_ environment variables must hold unique passwords. The managed account names end in -demo. No self-registration. Never use actual student or employee records.
