from fastapi.testclient import TestClient


def test_root_endpoint_returns_service_status() -> None:
    from app.main import app

    client = TestClient(app)
    response = client.get("/")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "BizMind API"
    assert body["status"] == "ok"
    assert body["docs"] == "/docs"
    assert body["ready"] == "/api/v1/ready"


def test_health_endpoint_returns_api_status() -> None:
    from app.main import app

    client = TestClient(app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_checks_database(client: TestClient) -> None:
    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readiness_endpoint_reports_database_failure(client: TestClient) -> None:
    from sqlalchemy.exc import OperationalError

    from app.db.session import get_db
    from app.main import app

    class UnavailableSession:
        def execute(self, statement):
            raise OperationalError(statement, {}, RuntimeError("database unavailable"))

    def override_unavailable_db():
        yield UnavailableSession()

    app.dependency_overrides[get_db] = override_unavailable_db
    response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database readiness check failed."


def test_unknown_api_route_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/nonexistent-endpoint")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
