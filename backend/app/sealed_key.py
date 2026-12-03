"""Encrypt the project credential on disk. The unlock key stays with the operator."""

from getpass import getpass
from pathlib import Path
import os
import sys
import tempfile

from cryptography.fernet import Fernet, InvalidToken


PROJECT_TOKEN = Path(__file__).resolve().parents[1] / "deepseek.key.enc"
LOCAL_UNLOCK = Path.home() / ".outsea" / "deepseek.unlock"


def unlock_token(token_path: Path, unlock: bytes) -> str:
    try:
        return Fernet(unlock).decrypt(token_path.read_bytes().strip()).decode("ascii")
    except (ValueError, InvalidToken) as exc:
        raise RuntimeError("OUTSEA could not unlock its DeepSeek credential") from exc


def read_project_token(unlock: str | None) -> str | None:
    if not PROJECT_TOKEN.is_file():
        return None
    if unlock:
        return unlock_token(PROJECT_TOKEN, unlock.encode("ascii"))
    if LOCAL_UNLOCK.is_file():
        return unlock_token(PROJECT_TOKEN, LOCAL_UNLOCK.read_bytes().strip())
    return None


def seal_token(value: str, token_path: Path, unlock_path: Path) -> None:
    unlock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not unlock_path.exists() and token_path.exists():
        raise RuntimeError("Restore the original unlock key before replacing an existing credential.")
    try:
        fd = os.open(unlock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        unlock = unlock_path.read_bytes().strip()
    else:
        unlock = Fernet.generate_key()
        with os.fdopen(fd, "wb") as stream:
            stream.write(unlock)
    if token_path.exists():
        unlock_token(token_path, unlock)
    ciphertext = Fernet(unlock).encrypt(value.encode("ascii"))
    with tempfile.NamedTemporaryFile(dir=token_path.parent, delete=False) as tmp:
        tmp.write(ciphertext)
    temp_path = Path(tmp.name)
    try:
        temp_path.replace(token_path)
    finally:
        temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    if not sys.stdin.isatty():
        sys.exit("请从电脑上的终端运行，密钥需在隐藏输入框中粘贴。")
    value = getpass("请粘贴 DeepSeek API Key（输入隐藏），然后按回车：").strip()
    if not value or not value.isascii() or any(ch.isspace() for ch in value):
        sys.exit("没有读到有效密钥。")
    seal_token(value, PROJECT_TOKEN, LOCAL_UNLOCK)
    print("密文已保存。本机后端重启后可用。")
    print("部署到另一台服务器时，将此文件内容填入后端 Secret OUTSEA_DEEPSEEK_UNLOCK_KEY：", LOCAL_UNLOCK)
