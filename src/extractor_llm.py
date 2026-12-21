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
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]

INSTRUCCIONES_SISTEMA = """
Eres un sistema experto en Procesamiento Inteligente de Documentos (IDP) para facturas fiscales mexicanas (CFDI) y tickets de compra.
Extrae la información del texto proporcionado siguiendo estas reglas estrictas:
1. Si el texto proviene de OCR y contiene ruido evidente en números o etiquetas (por ejemplo '1,922,90' en lugar de '1922.90', o guiones dentro de un RFC como 'DLI-931201-HI9'), normaliza el dato a su formato limpio (números flotantes reales y RFC sin guiones ni espacios).
2. Normaliza todas las fechas al formato ISO AAAA-MM-DD.
3. No inventes datos que no existan en el texto; si un campo no aparece, devuelve null.
4. En los conceptos de tickets con descuento por artículo, calcula o registra el importe_final neto ya con el descuento aplicado.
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


def extraer_con_gemini(
    texto_documento: str, max_reintentos: int = 2
) -> tuple[DocumentoFiscal, str]:
    """Envía el texto a Gemini con reintentos y respaldo automático entre modelos."""
    if not os.getenv("GEMINI_API_KEY"):
        raise EnvironmentError(
            "No se encontró GEMINI_API_KEY. Verifica que el archivo .env exista en la raíz y esté guardado."
        )

    cliente = genai.Client()
    ultimo_error = None

    for modelo in MODELOS_GEMINI:
        espera_segundos = 2

        for intento in range(1, max_reintentos + 1):
            try:
                respuesta = cliente.models.generate_content(
                    model=modelo,
                    contents=f"Extrae los datos estructurados del siguiente documento:\n\n{texto_documento}",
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
                ultimo_error = err
                if err.code in {429, 503}:
                    if intento < max_reintentos:
                        print(
                            f"[{modelo}] Ocupado (código {err.code}). Reintentando ({intento}/{max_reintentos}) en {espera_segundos}s..."
                        )
                        time.sleep(espera_segundos)
                        espera_segundos *= 2
                    else:
                        print(
                            f"[{modelo}] Sigue saturado (código {err.code}). Probando siguiente modelo de respaldo..."
                        )
                elif err.code == 404:
                    print(f"[{modelo}] No disponible para esta clave. Probando siguiente modelo...")
                    break
                else:
                    raise

    raise RuntimeError(
        f"Ningún modelo de Gemini pudo responder. Último error recibido: {ultimo_error}"
    )


def auditar_documento(doc: DocumentoFiscal, confianza_ingesta: float) -> dict:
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

    if confianza_ingesta < 0.75:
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


def procesar_documento_completo(ruta_archivo: Path) -> dict:
    """Ejecuta el pipeline completo: Ingesta -> Extracción LLM -> Auditoría."""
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
    resultado_final = procesar_documento_completo(ruta_entrada)

    print("\n--- RESULTADO DEL PIPELINE IDP (INGESTA + GEMINI + AUDITORÍA) ---")
    print(json.dumps(resultado_final, indent=4, ensure_ascii=False))

    nombre_json = f"resultado_llm_{ruta_entrada.stem}.json"
    ruta_salida = Path("datos_prueba") / nombre_json
    with open(ruta_salida, "w", encoding="utf-8") as archivo:
        json.dump(resultado_final, archivo, indent=4, ensure_ascii=False)

    print(f"\nResultado guardado en: {ruta_salida}")