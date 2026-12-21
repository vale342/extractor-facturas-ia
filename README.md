# Extractor Inteligente de Facturas (IDP)

Sistema modular en Python para Procesamiento Inteligente de Documentos (IDP) orientado a la extracción, normalización y auditoría automática de facturas fiscales (CFDI) y tickets de compra.

**Demo interactiva en vivo:** [Abrir Extractor Inteligente de Facturas (IDP)](https://extractor-facturas-ia-vale.streamlit.app/)

## Arquitectura y módulos

| Módulo | Archivo | Función |
| :--- | :--- | :--- |
| Lectura de PDF | `src/extractor_pdf.py` | Extrae texto por página desde PDFs digitales con `pdfplumber`. |
| Parser base (Regex) | `src/parser_basico.py` | Línea base determinista con roles de RFC, fecha ISO y validación contable. |
| OCR y Visión Artificial | `src/extractor_ocr.py` | Evalúa imágenes originales y preprocesadas con OpenCV y extrae texto con métricas de confianza usando EasyOCR. |
| Enrutador IDP | `src/ingesta_documentos.py` | Detecta automáticamente PDFs digitales, PDFs escaneados e imágenes con estrategia adaptativa de OCR. |
| Extracción LLM y Auditoría | `src/extractor_llm.py` | Soporta **modo híbrido** (texto + LLM) y **modo multimodal** (Gemini Visión directa) con Pydantic, reintentos, respaldo automático de modelos (`gemini-3.8-flash` → `gemini-3.5-flash-lite`) y auditoría contable. |
| Interfaz web | `src/app.py` | Aplicación interactiva en Streamlit con selector de estrategia, semáforo *Human-in-the-Loop* y exportación a JSON y CSV. |
| API REST | `src/api.py` | Microservicio en FastAPI con endpoints `GET /health` y `POST /api/v1/extraer` más documentación interactiva Swagger UI. |
| Pruebas y Contenedor | `tests/` y `Dockerfile` | Batería de 10 pruebas unitarias con `pytest` y empaquetado ligero en Docker listo para producción. |

## Hallazgos experimentales (Benchmark en ticket térmico)

* **Preprocesamiento OCR:** En fotos reales de papel térmico, la imagen original alcanzó `66.0%` de confianza frente a `59.0%` con CLAHE fuerte y `63.0%` con reducción de ruido + CLAHE suave; por ello el enrutador usa una estrategia adaptativa.
* **Híbrido vs. Multimodal:** El flujo híbrido sufrió propagación de error del OCR en el RFC (`DLI931201HI9`), correctamente marcado por la bandera de revisión humana; el flujo multimodal directo con `gemini-3.5-flash-lite` corrigió el RFC a `DLI931201MI9`, limpió los nombres de los conceptos y cuadró el total (`$1,922.90 MXN`) sin alertas.

## Ejecución local

1. Crear entorno virtual: `python -m venv venv`
2. Activar entorno virtual en Windows: `.\venv\Scripts\Activate.ps1`
3. Instalar dependencias: `pip install -r requirements-local.txt`
4. Copiar `.env.example` a `.env` y colocar tu clave `GEMINI_API_KEY` de Google AI Studio.
5. Ejecutar por consola (modo `hibrido` o `multimodal`): `python src/extractor_llm.py datos_prueba/ticket_prueba.jpeg multimodal`
6. Lanzar la interfaz web en el navegador: `streamlit run src/app.py`
7. Levantar la API REST con Swagger UI (`/docs`): `uvicorn src.api:app --reload`
8. Ejecutar las pruebas automatizadas: `pytest -v`