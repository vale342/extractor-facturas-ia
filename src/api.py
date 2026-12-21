import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Query, UploadFile

RUTA_SRC = Path(__file__).resolve().parent
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from extractor_llm import procesar_documento_completo

EXTENSIONES_PERMITIDAS = {".pdf", ".jpg", ".jpeg", ".png"}
OCR_LOCAL_DISPONIBLE = importlib.util.find_spec("easyocr") is not None

app = FastAPI(
    title="API Extractor Inteligente de Facturas (IDP)",
    description=(
        "Microservicio REST para extracción estructurada y auditoría contable de "
        "facturas fiscales (CFDI) y tickets de compra usando Gemini y Pydantic."
    ),
    version="1.0.0",
)


@app.get("/health", tags=["Sistema"])
def verificar_estado() -> dict:
    """Verifica que el servicio esté activo y reporta las capacidades cargadas."""
    return {
        "estado": "ok",
        "servicio": "extractor-facturas-idp",
        "gemini_api_configurada": bool(os.getenv("GEMINI_API_KEY")),
        "ocr_local_disponible": OCR_LOCAL_DISPONIBLE,
    }


@app.post("/api/v1/extraer", tags=["Extracción IDP"])
async def extraer_documento(
    archivo: UploadFile = File(
        ..., description="Factura en PDF o fotografía de ticket (JPG, JPEG, PNG)."
    ),
    modo: Literal["multimodal", "hibrido"] = Query(
        default="multimodal",
        description="Estrategia de extracción: 'multimodal' (Gemini Visión) o 'hibrido' (PDF/OCR + Gemini).",
    ),
) -> dict:
    """Procesa un documento subido por HTTP y devuelve los datos estructurados y auditados."""
    if not archivo.filename:
        raise HTTPException(status_code=400, detail="El archivo no tiene un nombre válido.")

    extension = Path(archivo.filename).suffix.lower()
    if extension not in EXTENSIONES_PERMITIDAS:
        raise HTTPException(
            status_code=400,
            detail=f"Formato no soportado ({extension}). Usa PDF, JPG, JPEG o PNG.",
        )

    contenido = await archivo.read()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo enviado está vacío.")

    try:
        with tempfile.TemporaryDirectory() as carpeta_temp:
            ruta_temporal = Path(carpeta_temp) / Path(archivo.filename).name
            ruta_temporal.write_bytes(contenido)
            resultado = procesar_documento_completo(ruta_temporal, modo=modo)
        return resultado

    except EnvironmentError as err:
        raise HTTPException(status_code=500, detail=str(err)) from err
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err
    except Exception as err:
        raise HTTPException(
            status_code=500,
            detail=f"Error interno al procesar el documento: {err}",
        ) from err