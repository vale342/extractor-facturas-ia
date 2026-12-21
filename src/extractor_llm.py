import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

from ingesta_documentos import ingestar_documento

load_dotenv()

MODELOS_GEMINI = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

INSTRUCCIONES_SISTEMA = """
Eres un sistema experto en Procesamiento Inteligente de Documentos (IDP) para facturas fiscales mexicanas (CFDI) y tickets de compra.
Extrae la información del documento o texto proporcionado siguiendo estas reglas estrictas:
1. Presta máxima atención a códigos fiscales como el RFC y el UUID para no confundir caracteres visualmente parecidos (por ejemplo M vs H, 0 vs O, 1 vs I). Normaliza el RFC sin guiones ni espacios, en mayúsculas.
2. Si el texto proviene de OCR con ruido en números (por ejemplo '1,922,90'), conviértelo a número flotante real (1922.90).
3. Normaliza todas las fechas al formato ISO AAAA-MM-DD.
4. No inventes datos que no existan en el documento; si un campo no aparece, devuelve null.
5. En los conceptos de tickets con descuento por artículo, calcula o registra el importe_final neto ya con el descuento aplicado.
"""


class Concepto(BaseModel):
    descripcion: str = Field(description="Nombre o descripción corta del producto o servicio.")
    cantidad: float = Field(description="Cantidad adquirida; usar 1.0 si no se especifica.")
    precio_unitario: float = Field(description="Precio unitario antes de descuento.")
    descuento: float = Field(description="Monto de descuento aplicado al concepto; usar 0.0 si no aplica.")
    importe_final: float = Field(description="Importe neto final del concepto después de descuentos.")


class DocumentoFiscal(BaseModel):
    tipo_documento: str = Field(description="Clasificación: 'factura_cfdi', 'ticket_compra' u 'otro'.")
    emisor_nombre: Optional[str] = Field(description="Nombre comercial o razón social del emisor.")
    rfc_emisor: Optional[str] = Field(description="RFC del emisor limpio, sin guiones ni espacios, en mayúsculas.")
    rfc_receptor: Optional[str] = Field(description="RFC del cliente o receptor si aparece en el documento.")
    uuid_fiscal: Optional[str] = Field(description="Folio fiscal UUID del CFDI si existe.")
    fecha_emision: Optional[str] = Field(description="Fecha de emisión normalizada en formato AAAA-MM-DD.")
    moneda: str = Field(description="Código de moneda de 3 letras, por ejemplo 'MXN' o 'USD'.")
    conceptos: list[Concepto] = Field(description="Lista de productos o servicios cobrados.")
    subtotal: Optional[float] = Field(description="Subtotal antes de impuestos si aparece explícitamente.")
    impuestos: Optional[float] = Field(description="Total de impuestos (como IVA) si aparece explícitamente.")
    descuento_total: Optional[float] = Field(description="Suma total de descuentos aplicados si existen.")
    total: Optional[float] = Field(description="Monto total final pagado o facturado.")


def _llamar_gemini_con_respaldo(
    contenido, max_reintentos: int = 3
) -> tuple[DocumentoFiscal, str]:
    """Ejecuta la llamada a Gemini con reintentos progresivos y respaldo de modelos."""
    if not os.getenv("GEMINI_API_KEY"):
        raise EnvironmentError(
            "No se encontró GEMINI_API_KEY. Verifica que el archivo .env exista en la raíz y esté guardado."
        )

    cliente = genai.Client()
    errores_por_modelo = []

    for modelo in MODELOS_GEMINI:
        espera_segundos = 2

        for intento in range(1, max_reintentos + 1):
            try:
                respuesta = cliente.models.generate_content(
                    model=modelo,
                    contents=contenido,
                    config=types.GenerateContentConfig(
                        system_instruction=INSTRUCCIONES_SISTEMA,
                        temperature=0.0,
                        response_mime_type="application/json",
                        response_schema=DocumentoFiscal,
                    ),
                )
                datos = (
                    respuesta.parsed
                    if respuesta.parsed is not None
                    else DocumentoFiscal.model_validate_json(respuesta.text)
                )
                return datos, modelo

            except errors.APIError as err:
                if err.code in {429, 503}:
                    if intento < max_reintentos:
                        print(
                            f"[{modelo}] Ocupado (código {err.code}). Reintentando ({intento}/{max_reintentos}) en {espera_segundos}s..."
                        )
                        time.sleep(espera_segundos)
                        espera_segundos *= 2
                    else:
                        errores_por_modelo.append(f"{modelo} -> {err.code} ({err.status})")
                        print(
                            f"[{modelo}] Sigue saturado (código {err.code}). Probando siguiente modelo de respaldo..."
                        )
                elif err.code == 404:
                    errores_por_modelo.append(f"{modelo} -> 404 (no disponible)")
                    print(f"[{modelo}] No disponible para esta clave. Probando siguiente modelo...")
                    break
                else:
                    raise

    resumen_errores = " | ".join(errores_por_modelo)
    raise RuntimeError(
        f"Ningún modelo de Gemini pudo responder. Detalle: {resumen_errores}"
    )

def extraer_con_gemini(texto_documento: str) -> tuple[DocumentoFiscal, str]:
    """Extrae datos estructurados a partir de texto ya extraído por PDF o OCR."""
    prompt = f"Extrae los datos estructurados del siguiente documento:\n\n{texto_documento}"
    return _llamar_gemini_con_respaldo(prompt)


def extraer_multimodal_con_gemini(ruta_archivo: Path) -> tuple[DocumentoFiscal, str]:
    """Envía directamente una imagen o PDF a Gemini Visión sin pasar por OCR local."""
    if not ruta_archivo.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {ruta_archivo}")

    extension = ruta_archivo.suffix.lower()
    mime_type = MIME_TYPES.get(extension)
    if not mime_type:
        raise ValueError(f"Formato no soportado para modo multimodal: {extension}")

    parte_archivo = types.Part.from_bytes(
        data=ruta_archivo.read_bytes(),
        mime_type=mime_type,
    )
    contenido = [
        parte_archivo,
        "Analiza visualmente este documento fiscal o ticket y extrae todos los datos estructurados con exactitud.",
    ]
    return _llamar_gemini_con_respaldo(contenido)


def auditar_documento(
    doc: DocumentoFiscal, confianza_ingesta: float | None
) -> dict:
    """Aplica reglas deterministas de auditoría contable y formato sobre la salida del LLM."""
    alertas = []

    if doc.rfc_emisor:
        if not re.fullmatch(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}", doc.rfc_emisor):
            alertas.append(f"Formato de RFC emisor sospechoso: '{doc.rfc_emisor}'")

    suma_conceptos = (
        round(sum(item.importe_final for item in doc.conceptos), 2)
        if doc.conceptos
        else None
    )

    cuadra_total = False
    regla_validada = "sin_datos_suficientes"

    if doc.subtotal is not None and doc.impuestos is not None and doc.total is not None:
        if abs((doc.subtotal + doc.impuestos) - doc.total) <= 0.05:
            cuadra_total = True
            regla_validada = "subtotal_mas_impuestos_igual_total"
        else:
            alertas.append(
                f"Descuadre contable: subtotal ({doc.subtotal}) + impuestos ({doc.impuestos}) != total ({doc.total})"
            )
    elif suma_conceptos is not None and doc.total is not None:
        if abs(suma_conceptos - doc.total) <= 0.05:
            cuadra_total = True
            regla_validada = "suma_conceptos_igual_total"
        else:
            alertas.append(
                f"Descuadre en conceptos: suma ({suma_conceptos}) != total ({doc.total})"
            )

    if confianza_ingesta is not None and confianza_ingesta < 0.75:
        alertas.append(
            f"Confianza OCR de entrada baja ({confianza_ingesta * 100:.1f}%): conviene verificación humana."
        )

    return {
        "suma_conceptos_calculada": suma_conceptos,
        "cuadra_matematicamente": cuadra_total,
        "regla_contable_aplicada": regla_validada,
        "alertas_auditoria": alertas,
        "requiere_revision_humana": (not cuadra_total) or (len(alertas) > 0),
    }


def procesar_documento_completo(
    ruta_archivo: Path, modo: str = "hibrido"
) -> dict:
    """Ejecuta el pipeline en modo 'hibrido' (OCR/PDF + LLM) o 'multimodal' (Visión directa)."""
    if modo == "multimodal":
        datos_extraidos, modelo_usado = extraer_multimodal_con_gemini(ruta_archivo)
        auditoria = auditar_documento(datos_extraidos, confianza_ingesta=None)
        return {
            "metadatos_ingesta": {
                "archivo": str(ruta_archivo),
                "ruta_elegida": "gemini_multimodal_directo",
                "confianza_ingesta": None,
                "modelo_llm": modelo_usado,
            },
            "datos_extraidos": datos_extraidos.model_dump(),
            "auditoria": auditoria,
        }

    ingesta = ingestar_documento(ruta_archivo)
    datos_extraidos, modelo_usado = extraer_con_gemini(ingesta["texto_completo"])
    auditoria = auditar_documento(datos_extraidos, ingesta["confianza_promedio"])

    return {
        "metadatos_ingesta": {
            "archivo": ingesta["archivo"],
            "ruta_elegida": ingesta["tipo_detectado"],
            "confianza_ingesta": ingesta["confianza_promedio"],
            "modelo_llm": modelo_usado,
        },
        "datos_extraidos": datos_extraidos.model_dump(),
        "auditoria": auditoria,
    }


if __name__ == "__main__":
    ruta_entrada = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path("datos_prueba") / "ticket_prueba.jpeg"
    )
    modo_ejecucion = sys.argv[2] if len(sys.argv) > 2 else "hibrido"

    resultado_final = procesar_documento_completo(ruta_entrada, modo=modo_ejecucion)

    print(f"\n--- RESULTADO DEL PIPELINE IDP (MODO: {modo_ejecucion.upper()}) ---")
    print(json.dumps(resultado_final, indent=4, ensure_ascii=False))

    nombre_json = f"resultado_{modo_ejecucion}_{ruta_entrada.stem}.json"
    ruta_salida = Path("datos_prueba") / nombre_json
    with open(ruta_salida, "w", encoding="utf-8") as archivo:
        json.dump(resultado_final, archivo, indent=4, ensure_ascii=False)

    print(f"\nResultado guardado en: {ruta_salida}")