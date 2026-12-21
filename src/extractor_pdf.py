from pathlib import Path
import pdfplumber

def extraer_texto_pdf(ruta_pdf: Path) -> str:
    """Abre un archivo PDF digital y devuelve todo su texto extraído."""
    if not ruta_pdf.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {ruta_pdf}")

    texto_completo = []

    with pdfplumber.open(ruta_pdf) as pdf:
        print(f"Total de páginas detectadas: {len(pdf.pages)}")

        for numero, pagina in enumerate(pdf.pages, start=1):
            texto_pagina = pagina.extract_text() or ""
            texto_completo.append(f"--- PÁGINA {numero} ---\n{texto_pagina}")

    return "\n\n".join(texto_completo)


if __name__ == "__main__":
    ruta_archivo = Path("datos_prueba") / "factura_prueba.pdf"
    resultado = extraer_texto_pdf(ruta_archivo)
    print(resultado)