import json
import sys
import tempfile
from pathlib import Path
import pdfplumber
from extractor_pdf import extraer_texto_pdf

_LECTOR_OCR = None


def obtener_lector_ocr():
    """Carga EasyOCR bajo demanda para no consumir memoria en PDFs digitales."""
    global _LECTOR_OCR
    if _LECTOR_OCR is None:
        import easyocr
        _LECTOR_OCR = easyocr.Reader(["es"], gpu=False)
    return _LECTOR_OCR


def procesar_imagen_adaptativa(ruta_imagen: Path, umbral_confianza: float = 0.60) -> dict:
    """Ejecuta OCR en la imagen original y solo prueba preprocesamiento si la confianza es baja."""
    from extractor_ocr import ejecutar_ocr, preprocesar_imagen

    lector = obtener_lector_ocr()
    res_original = ejecutar_ocr(ruta_imagen, lector)

    if res_original["confianza_promedio"] >= umbral_confianza:
        res_original["estrategia_imagen"] = "original"
        return res_original

    ruta_proc = preprocesar_imagen(ruta_imagen)
    res_proc = ejecutar_ocr(ruta_proc, lector)

    if res_proc["confianza_promedio"] > res_original["confianza_promedio"]:
        res_proc["estrategia_imagen"] = "preprocesada_rescate"
        return res_proc

    res_original["estrategia_imagen"] = "original_tras_comparativa"
    return res_original


def procesar_pdf_escaneado(ruta_pdf: Path) -> dict:
    """Convierte cada página de un PDF escaneado a PNG y aplica OCR adaptativo."""
    textos_paginas = []
    confianzas = []
    alertas_totales = []

    with tempfile.TemporaryDirectory() as carpeta_temp:
        with pdfplumber.open(ruta_pdf) as pdf:
            for numero, pagina in enumerate(pdf.pages, start=1):
                ruta_img = Path(carpeta_temp) / f"pagina_{numero}.png"
                pagina.to_image(resolution=200).original.save(ruta_img)
                res_ocr = procesar_imagen_adaptativa(ruta_img)
                textos_paginas.append(
                    f"--- PÁGINA {numero} (OCR) ---\n{res_ocr['texto_completo']}"
                )
                confianzas.append(res_ocr["confianza_promedio"])
                alertas_totales.extend(res_ocr["revisar_manualmente"])

    confianza_global = round(sum(confianzas) / len(confianzas), 2) if confianzas else 0.0
    return {
        "archivo": str(ruta_pdf),
        "tipo_detectado": "pdf_escaneado_ocr",
        "confianza_promedio": confianza_global,
        "total_alertas_baja_confianza": len(alertas_totales),
        "requiere_revision_humana": confianza_global < 0.75,
        "texto_completo": "\n\n".join(textos_paginas),
    }


def ingestar_documento(ruta_archivo: Path, umbral_texto_digital: int = 50) -> dict:
    """Enruta automáticamente PDFs digitales, PDFs escaneados e imágenes."""
    if not ruta_archivo.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {ruta_archivo}")

    extension = ruta_archivo.suffix.lower()

    if extension in {".jpg", ".jpeg", ".png"}:
        res_ocr = procesar_imagen_adaptativa(ruta_archivo)
        return {
            "archivo": str(ruta_archivo),
            "tipo_detectado": f"imagen_ocr ({res_ocr['estrategia_imagen']})",
            "confianza_promedio": res_ocr["confianza_promedio"],
            "total_alertas_baja_confianza": len(res_ocr["revisar_manualmente"]),
            "requiere_revision_humana": res_ocr["confianza_promedio"] < 0.75,
            "texto_completo": res_ocr["texto_completo"],
        }

    if extension == ".pdf":
        texto_digital = extraer_texto_pdf(ruta_archivo)
        lineas_utiles = [
            linea.strip()
            for linea in texto_digital.splitlines()
            if linea.strip() and not linea.strip().startswith("--- PÁGINA")
        ]
        if len(" ".join(lineas_utiles)) >= umbral_texto_digital:
            return {
                "archivo": str(ruta_archivo),
                "tipo_detectado": "pdf_digital",
                "confianza_promedio": 1.0,
                "total_alertas_baja_confianza": 0,
                "requiere_revision_humana": False,
                "texto_completo": texto_digital,
            }
        return procesar_pdf_escaneado(ruta_archivo)

    raise ValueError(f"Formato no soportado: {extension}. Usa PDF, JPG, JPEG o PNG.")


if __name__ == "__main__":
    ruta_entrada = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path("datos_prueba") / "factura_prueba.pdf"
    )
    resultado = ingestar_documento(ruta_entrada)

    print("\n--- RESUMEN DE INGESTA IDP ---")
    print(f"Archivo: {resultado['archivo']}")
    print(f"Ruta elegida: {resultado['tipo_detectado']}")
    print(f"Confianza promedio: {resultado['confianza_promedio'] * 100:.1f}%")
    print(f"Alertas (<60%): {resultado['total_alertas_baja_confianza']}")
    print(f"Revisión humana sugerida: {resultado['requiere_revision_humana']}")

    ruta_salida = Path("datos_prueba") / "ultima_ingesta.json"
    with open(ruta_salida, "w", encoding="utf-8") as archivo:
        json.dump(resultado, archivo, indent=4, ensure_ascii=False)

    print(f"Resultado completo guardado en: {ruta_salida}")