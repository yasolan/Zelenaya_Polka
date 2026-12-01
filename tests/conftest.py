"""Общие фикстуры pytest для ИС «Зелёная полка»."""

from __future__ import annotations

import os
import tempfile

import pytest

from config import Config


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key"
    SITE_PUBLIC_URL = ""


@pytest.fixture()
def app():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    class _Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"

    from app import create_app

    application = create_app(_Cfg)
    application.config["TESTING"] = True

    yield application

    with application.app_context():
        from app.extensions import db

        db.session.remove()
        db.engine.dispose()

    try:
        os.unlink(db_path)
    except OSError:
        pass


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def app_ctx(app):
    with app.app_context():
        yield app


def login(client, username: str, password: str):
    return client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def logout(client):
    return client.get("/auth/logout", follow_redirects=False)
