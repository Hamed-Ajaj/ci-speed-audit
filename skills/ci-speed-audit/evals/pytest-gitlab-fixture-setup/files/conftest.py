# tests/conftest.py
import pytest
from app import create_app
from app.db import engine, Base, seed_reference_data

@pytest.fixture()
def app():
    app = create_app(testing=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)       # ~140 tables
    seed_reference_data(engine)             # countries, currencies, tax tables
    yield app

@pytest.fixture()
def client(app):
    return app.test_client()
