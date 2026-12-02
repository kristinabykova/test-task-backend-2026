import pytest

from app import create_app
from models import db


@pytest.fixture
def session(mocker):
    mocker.patch.dict(
        "os.environ",
        {
            "DATABASE_URL": (
                "postgresql+psycopg2://postgres:password" "@localhost:5433/crm_test"
            )
        },
    )

    app = create_app()
    app.config["TESTING"] = True

    with app.app_context():
        db.create_all()

        try:
            yield db.session
        finally:
            db.session.rollback()
            db.session.remove()
            db.drop_all()
