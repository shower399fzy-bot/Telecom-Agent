import argparse
import asyncio
from getpass import getpass

from app.db.database import engine, initialize_mock_db, session_factory
from app.schemas.auth import UserProfile
from app.services.base import StateConflictError
from app.services.users import UserService


async def create_user(profile: UserProfile, password: str) -> None:
    """在配置的客服平台库中创建账号。"""
    try:
        await initialize_mock_db()
        await UserService(session_factory).create_user(profile, password=password)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="创建客服登录账号")
    parser.add_argument("phone_number", help="手机号")
    parser.add_argument("name", help="姓名")
    parser.add_argument("--line-id", help="已有的线路 ID，可以省略")
    parser.add_argument("--set-password", action="store_true", help="交互输入密码，省略时使用默认密码")
    args = parser.parse_args()

    password = getpass("密码：") if args.set_password else "111111"
    if not 1 <= len(password) <= 128:
        parser.error("密码长度必须为 1 至 128 个字符")
    profile = UserProfile(phone_number=args.phone_number, name=args.name, line_id=args.line_id)
    try:
        asyncio.run(create_user(profile, password))
    except StateConflictError as error:
        parser.exit(1, f"{error}\n")
    print("账号已创建")


if __name__ == "__main__":
    main()
