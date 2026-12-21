"""Provision back-office accounts locally. Never accept role changes via public registration."""

import argparse
from getpass import getpass
from os import environ

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import delete, select
from app import models as m
from app.core.db import SessionLocal
from app.core.security import hasher


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=["create", "disable", "reset"])
    cli.add_argument("--email", required=True)
    cli.add_argument("--name", default="后台管理员")
    cli.add_argument("--role", choices=["admin", "operator"], default="admin")
    args = cli.parse_args()
    email = TypeAdapter(EmailStr).validate_python(args.email).lower()
    with SessionLocal() as db:
        staff = db.scalar(select(m.Staff).where(m.Staff.email == email))
        if args.action == "create" and staff:
            raise SystemExit("后台账号已存在，未覆盖")
        if not staff and args.action != "create":
            raise SystemExit("未找到后台账号")
        if args.action == "disable":
            staff.enabled = False
        else:
            password = environ.get("DAY100_STAFF_PASSWORD") or getpass("New staff password: ")
            if not 14 <= len(password) <= 128:
                raise SystemExit("后台密码长度为 14 至 128 位")
            if not staff:
                staff = m.Staff(email=email, name=args.name[:40], role=args.role)
                db.add(staff)
            staff.password_hash = hasher.hash(password)
            staff.enabled = True
        if staff.id:
            db.execute(delete(m.StaffSession).where(m.StaffSession.staff_id == staff.id))
        db.commit()
        print("Staff account updated:", staff.role)


if __name__ == "__main__":
    main()
