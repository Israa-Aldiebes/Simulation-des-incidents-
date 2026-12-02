import getpass

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from cybertabletop.api import passwords
from cybertabletop.config import ROOT, settings
from cybertabletop.db import User, engine


def main():
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")
    with Session(engine) as session:
        if session.scalar(select(User).where(User.username == "admin")) is not None:
            print("Compte admin déjà initialisé.")
            return
        if engine.dialect.name == "sqlite" and settings.llm_mode == "demo" and not settings.admin_password:
            print("Les comptes de démonstration seront créés au démarrage.")
            return
        password = settings.admin_password or getpass.getpass("Mot de passe initial admin : ")
        if len(password) < 12:
            raise SystemExit("Le mot de passe doit contenir au moins 12 caractères.")
        session.add(User(username="admin", role="admin", password_hash=passwords.hash(password)))
        session.commit()
        print("Compte admin initialisé.")


if __name__ == "__main__":
    main()

