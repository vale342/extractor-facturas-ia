# Extractor Inteligente de Facturas (IDP)

Sistema modular en Python para Procesamiento Inteligente de Documentos (IDP) orientado a la extracción, normalización y auditoría automática de facturas fiscales (CFDI) y tickets de compra.

## Arquitectura y módulos (Semanas 1 a 4)

| Módulo | Archivo | Función |
| :--- | :--- | :--- |
| Lectura de PDF | `src/extractor_pdf.py` | Extrae texto por página desde PDFs digitales con `pdfplumber`. |
| Parser base (Regex) | `src/parser_basico.py` | Línea base determinista con roles de RFC, fecha ISO y validación contable. |
| OCR y Visión Artificial | `src/extractor_ocr.py` | Evalúa imágenes originales y preprocesadas con OpenCV y extrae texto con métricas de confianza usando EasyOCR. |
| Enrutador IDP | `src/ingesta_documentos.py` | Detecta automáticamente PDFs digitales, PDFs escaneados e imágenes con estrategia adaptativa de OCR. |
| Extracción LLM y Auditoría | `src/extractor_llm.py` | Estructura documentos con Gemini (`google-genai`) y Pydantic, con reintentos, respaldo automático de modelos, auditoría contable y banderas *Human-in-the-Loop*. |
| Interfaz web | `src/app.py` | Aplicación interactiva en Streamlit con carga de archivos, semáforo *Human-in-the-Loop* y exportación a JSON y CSV. |

## Ejecución local

1. Crear entorno virtual: `python -m venv venv`
2. Activar entorno virtual en Windows: `.\venv\Scripts\Activate.ps1`
3. Instalar dependencias: `pip install -r requirements.txt`
4. Copiar `.env.example` a `.env` y colocar tu clave `GEMINI_API_KEY` de Google AI Studio.
5. Ejecutar el pipeline por consola: `python src/extractor_llm.py datos_prueba/factura_prueba.pdf`
6. Lanzar la interfaz web en el navegador: `streamlit run src/app.py`