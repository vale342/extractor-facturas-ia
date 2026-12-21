# Extractor Inteligente de Facturas (IDP)

Sistema modular en Python para Procesamiento Inteligente de Documentos (IDP) orientado a la extracción, normalización y validación automática de facturas fiscales (CFDI).

## Avance actual (Semanas 1 y 2)

| Módulo | Archivo | Función |
| :--- | :--- | :--- |
| Lectura de PDF | `src/extractor_pdf.py` | Extrae texto por página desde PDFs digitales con `pdfplumber`. |
| Parser y validación | `src/parser_basico.py` | Identifica RFC por rol (emisor, receptor, PAC), UUID fiscal, fecha en formato ISO y valida `subtotal + IVA == total`. |
| OCR y Visión Artificial | `src/extractor_ocr.py` | Preprocesa imágenes con OpenCV (escala, reducción de ruido y CLAHE) y extrae texto con métricas de confianza usando EasyOCR. |
| Enrutador IDP | `src/ingesta_documentos.py` | Detecta automáticamente PDFs digitales, PDFs escaneados e imágenes con estrategia adaptativa de OCR y bandera de revisión humana. |

## Ejecución local

1. Crear entorno virtual: `python -m venv venv`
2. Activar entorno virtual en Windows: `.\venv\Scripts\Activate.ps1`
3. Instalar dependencias: `pip install -r requirements.txt`
4. Ejecutar parser: `python src/parser_basico.py`