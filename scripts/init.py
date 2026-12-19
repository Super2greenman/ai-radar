import secrets
from pathlib import Path

env = Path(".env")
if not env.exists():
    text = Path(".env.example").read_text()
    for key in ["APP_SECRET", "POSTGRES_PASSWORD"]:
        text = text.replace(key + "=\n", key + "=" + secrets.token_urlsafe(36) + "\n")
    with env.open("x", encoding="utf8") as f:
        f.write(text)
    env.chmod(0o600)
    print("已创建 .env，登录令牌见 APP_SECRET。")
else:
    print("保留现有 .env。")
