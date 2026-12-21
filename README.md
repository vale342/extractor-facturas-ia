# Extractor Inteligente de Facturas (IDP)

Sistema modular en Python para Procesamiento Inteligente de Documentos (IDP) orientado a la extracción, normalización y validación automática de facturas fiscales (CFDI).

## Avance actual (Semana 1)

| Módulo | Archivo | Función |
| :--- | :--- | :--- |
| Lectura de PDF | `src/extractor_pdf.py` | Extrae texto por página desde PDFs digitales con `pdfplumber`. |
| Parser y validación | `src/parser_basico.py` | Identifica RFC por rol (emisor, receptor, PAC), UUID fiscal, fecha en formato ISO y valida `subtotal + IVA == total`. |

## Ejecución local

1. Crear entorno virtual: `python -m venv venv`
2. Activar entorno virtual en Windows: `.\venv\Scripts\Activate.ps1`
3. Instalar dependencias: `pip install -r requirements.txt`
4. Ejecutar parser: `python src/parser_basico.py`