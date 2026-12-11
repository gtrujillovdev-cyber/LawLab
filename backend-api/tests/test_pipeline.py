"""Test del pipeline en dos pasos: extraer no calcula; confirmar sí."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


@pytest.fixture
def mock_pypdf_loader():
    with patch(
        "api.v1.routers.pipeline.extract_pdf_text",
        return_value=(
            "Contrato indefinido. Fecha inicio: 2015-05-15. "
            "Despido el 2026-05-20. Salario: 2250 euros."
        ),
    ) as mock_extract:
        yield mock_extract


@pytest.fixture
def mock_ollama():
    with patch("api.v1.routers.pipeline.ChatOllama") as mock_chat, patch(
        "api.v1.routers.pipeline.check_ollama_status", return_value=True
    ), patch(
        "api.v1.routers.pipeline.check_chromadb_status", return_value=False
    ):
        mock_extraction = MagicMock()
        mock_extraction.content = (
            '{"start_date": "2015-05-15", "end_date": "2026-05-20", '
            '"salary": 2250.0, "dismissal_reason": "Sin justificar", '
            '"is_disciplinary": false}'
        )
        mock_draft = MagicMock()
        mock_draft.content = "Borrador de demanda redactado por la IA."
        mock_instance = MagicMock()
        mock_instance.ainvoke = AsyncMock(side_effect=[mock_extraction, mock_draft])
        mock_chat.return_value = mock_instance
        yield mock_chat


def test_extract_does_not_calculate(mock_pypdf_loader, mock_ollama):
    files = {"files": ("dummy.pdf", b"%PDF-1.4\n", "application/pdf")}
    response = client.post("/api/v1/pipeline/despido", files=files)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["requires_confirmation"] is True
    assert data["extracted_data"]["start_date"] == "2015-05-15"
    assert data["extracted_data"]["salary"] == 2250.0
    assert "calculations" not in data


def test_confirm_calculates(mock_ollama):
    response = client.post(
        "/api/v1/pipeline/despido/confirm",
        json={
            "start_date": "2015-05-15",
            "end_date": "2026-05-20",
            "salary": 2250.0,
            "dismissal_reason": "Sin justificar",
            "is_disciplinary": False,
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["calculations"]["daily_salary"] > 0
    assert data["calculations"]["improcedente_final"] > data["calculations"]["objetivo_final"] > 0
    assert data["draft"]


def test_confirm_rejects_inverted_dates():
    response = client.post(
        "/api/v1/pipeline/despido/confirm",
        json={"start_date": "2026-05-20", "end_date": "2015-05-15", "salary": 2250.0},
    )
    assert response.status_code == 422
