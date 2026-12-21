import json
import re
from pathlib import Path
from extractor_pdf import extraer_texto_pdf

MESES_ES = {
    "enero": "01",
    "febrero": "02",
    "marzo": "03",
    "abril": "04",
    "mayo": "05",
    "junio": "06",
    "julio": "07",
    "agosto": "08",
    "septiembre": "09",
    "octubre": "10",
    "noviembre": "11",
    "diciembre": "12",
}


def limpiar_monto(valor: str | None) -> float | None:
    """Convierte un monto en texto (ej. '1,199.00') a número flotante."""
    if not valor:
        return None
    return float(valor.replace(",", ""))


def extraer_fecha_emision(texto: str) -> str | None:
    """Extrae la fecha real de emisión y la normaliza a formato AAAA-MM-DD."""
    coincidencia_iso = re.search(r"\b(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2}\b", texto)
    if coincidencia_iso:
        return coincidencia_iso.group(1)

    patron_texto = (
        r"\b(\d{1,2})\s+de\s+"
        r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
        r"\s+(?:de|del)\s+(\d{4})\b"
    )
    coincidencia_texto = re.search(patron_texto, texto, flags=re.IGNORECASE)
    if coincidencia_texto:
        dia = coincidencia_texto.group(1).zfill(2)
        mes = MESES_ES[coincidencia_texto.group(2).lower()]
        anio = coincidencia_texto.group(3)
        return f"{anio}-{mes}-{dia}"

    coincidencia_simple = re.search(
        r"\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})\b", texto
    )
    return coincidencia_simple.group(0) if coincidencia_simple else None


def extraer_campos_factura(texto: str) -> dict:
    """Extrae campos con roles definidos y valida consistencia matemática."""
    rfcs = list(dict.fromkeys(re.findall(r"\b[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}\b", texto)))

    rfc_receptor_match = re.search(
        r"R\.?F\.?C\.?\s*(?:CLIENTE|RECEPTOR)\s*:?\s*([A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3})",
        texto,
        flags=re.IGNORECASE,
    )
    rfc_pac_match = re.search(
        r"\|\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\|([A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3})\|",
        texto,
    )

    rfc_emisor = rfcs[0] if len(rfcs) >= 1 else None
    rfc_receptor = (
        rfc_receptor_match.group(1)
        if rfc_receptor_match
        else (rfcs[1] if len(rfcs) >= 2 else None)
    )
    rfc_pac = (
        rfc_pac_match.group(1)
        if rfc_pac_match
        else (rfcs[2] if len(rfcs) >= 3 else None)
    )

    uuid_match = re.search(
        r"\b[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\b",
        texto,
    )

    subtotal_match = re.findall(
        r"\bsubtotal\s*[:$]?\s*\$?\s*([\d,]+\.\d{2})", texto, flags=re.IGNORECASE
    )
    iva_match = re.findall(
        r"\b(?:002-)?iva(?:\s+[\d.]+%)?\s*[:$]?\s*\$?\s*([\d,]+\.\d{2})",
        texto,
        flags=re.IGNORECASE,
    )
    total_match = re.findall(
        r"(?<!Sub-)(?<!Sub)\b(?:total|importe\s+total|monto\s+total)\s*[:$]?\s*\$?\s*([\d,]+\.\d{2})",
        texto,
        flags=re.IGNORECASE,
    )

    subtotal = limpiar_monto(subtotal_match[-1]) if subtotal_match else None
    iva = limpiar_monto(iva_match[-1]) if iva_match else None
    total = limpiar_monto(total_match[-1]) if total_match else None

    cuadra_total = False
    if subtotal is not None and iva is not None and total is not None:
        cuadra_total = round(subtotal + iva, 2) == round(total, 2)

    return {
        "rfc_emisor": rfc_emisor,
        "rfc_receptor": rfc_receptor,
        "rfc_pac": rfc_pac,
        "uuid_fiscal": uuid_match.group(0) if uuid_match else None,
        "fecha_emision": extraer_fecha_emision(texto),
        "subtotal": subtotal,
        "iva": iva,
        "total": total,
        "validacion_matematica_ok": cuadra_total,
    }


if __name__ == "__main__":
    ruta_pdf = Path("datos_prueba") / "factura_prueba.pdf"
    texto_extraido = extraer_texto_pdf(ruta_pdf)
    datos = extraer_campos_factura(texto_extraido)

    print("\n--- DATOS ESTRUCTURADOS Y VALIDADOS (JSON) ---")
    print(json.dumps(datos, indent=4, ensure_ascii=False))

    ruta_salida = Path("datos_prueba") / "resultado_basico.json"
    with open(ruta_salida, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, indent=4, ensure_ascii=False)

    print(f"\nResultado guardado en: {ruta_salida}")