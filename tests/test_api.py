import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

RUTA_SRC = Path(__file__).resolve().parent.parent / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from api import app

client = TestClient(app)


def test_health_check():
    """El endpoint /health debe responder 200 y confirmar que el servicio está activo."""
    respuesta = client.get("/health")
    datos = respuesta.json()

    assert respuesta.status_code == 200
    assert datos["estado"] == "ok"
    assert datos["servicio"] == "extractor-facturas-idp"


def test_extraer_rechaza_formato_invalido():
    """Subir un archivo .txt debe devolver error 400."""
    archivos = {"archivo": ("notas.txt", b"contenido de prueba", "text/plain")}
    respuesta = client.post("/api/v1/extraer", files=archivos)

    assert respuesta.status_code == 400
    assert "Formato no soportado" in respuesta.json()["detail"]


def test_extraer_rechaza_archivo_vacio():
    """Subir un PDF vacío debe devolver error 400."""
    archivos = {"archivo": ("vacio.pdf", b"", "application/pdf")}
    respuesta = client.post("/api/v1/extraer", files=archivos)

    assert respuesta.status_code == 400
    assert "vacío" in respuesta.json()["detail"]


@patch("api.procesar_documento_completo")
def test_extraer_documento_exitoso_con_mock(mock_procesar):
    """Una petición válida debe devolver 200 con la estructura JSON esperada."""
    mock_procesar.return_value = {
        "metadatos_ingesta": {
            "archivo": "ticket.jpg",
            "ruta_elegida": "gemini_multimodal_directo",
            "confianza_ingesta": None,
            "modelo_llm": "gemini-3.5-flash-lite",
        },
        "datos_extraidos": {
            "tipo_documento": "ticket_compra",
            "total": 199.0,
            "moneda": "MXN",
        },
        "auditoria": {
            "cuadra_matematicamente": True,
            "requiere_revision_humana": False,
        },
    }

    archivos = {"archivo": ("ticket.jpg", b"bytes-de-imagen-simulada", "image/jpeg")}
    respuesta = client.post("/api/v1/extraer?modo=multimodal", files=archivos)

    assert respuesta.status_code == 200
    assert respuesta.json()["auditoria"]["cuadra_matematicamente"] is True
    mock_procesar.assert_called_once()