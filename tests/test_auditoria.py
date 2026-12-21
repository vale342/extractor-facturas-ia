import sys
from pathlib import Path

RUTA_SRC = Path(__file__).resolve().parent.parent / "src"
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from extractor_llm import Concepto, DocumentoFiscal, auditar_documento


def crear_concepto(descripcion: str, precio: float, descuento: float = 0.0) -> Concepto:
    """Auxiliar para construir conceptos de prueba de forma limpia."""
    return Concepto(
        descripcion=descripcion,
        cantidad=1.0,
        precio_unitario=precio,
        descuento=descuento,
        importe_final=round(precio - descuento, 2),
    )


def test_factura_cfdi_cuadra_sin_alertas():
    """Una factura digital con subtotal + IVA == total y RFC válido no debe generar alertas."""
    factura = DocumentoFiscal(
        tipo_documento="factura_cfdi",
        emisor_nombre="WAL-MART INNOVACION",
        rfc_emisor="WIN200304FS3",
        rfc_receptor="XAXX010101000",
        uuid_fiscal="233AE721-E095-4621-ABBC-EC9BD8AE1DAC",
        fecha_emision="2026-11-27",
        moneda="MXN",
        conceptos=[crear_concepto("Plan pospago", 171.55)],
        subtotal=171.55,
        impuestos=27.45,
        descuento_total=None,
        total=199.00,
    )

    resultado = auditar_documento(factura, confianza_ingesta=1.0)

    assert resultado["cuadra_matematicamente"] is True
    assert resultado["regla_contable_aplicada"] == "subtotal_mas_impuestos_igual_total"
    assert resultado["alertas_auditoria"] == []
    assert resultado["requiere_revision_humana"] is False


def test_factura_cfdi_detecta_descuadre_contable():
    """Si subtotal + impuestos no coincide con el total, debe activar revisión humana."""
    factura = DocumentoFiscal(
        tipo_documento="factura_cfdi",
        emisor_nombre="PROVEEDOR DEMO SA DE CV",
        rfc_emisor="PDE200101AB1",
        rfc_receptor="XAXX010101000",
        uuid_fiscal=None,
        fecha_emision="2026-12-01",
        moneda="MXN",
        conceptos=[crear_concepto("Licencia de software", 100.00)],
        subtotal=100.00,
        impuestos=16.00,
        descuento_total=None,
        total=150.00,
    )

    resultado = auditar_documento(factura, confianza_ingesta=1.0)

    assert resultado["cuadra_matematicamente"] is False
    assert resultado["requiere_revision_humana"] is True
    assert any("Descuadre contable" in alerta for alerta in resultado["alertas_auditoria"])


def test_ticket_multimodal_cuadra_por_suma_de_conceptos():
    """Un ticket sin subtotal/IVA debe validarse sumando sus conceptos netos."""
    ticket = DocumentoFiscal(
        tipo_documento="ticket_compra",
        emisor_nombre="Distribuidora Liverpool S.A. de C.V.",
        rfc_emisor="DLI931201MI9",
        rfc_receptor=None,
        uuid_fiscal=None,
        fecha_emision="2026-12-13",
        moneda="MXN",
        conceptos=[
            crear_concepto("TOP ONLY", 599.00, 179.70),
            crear_concepto("BLUSA HOLLISTER", 1050.00, 315.00),
            crear_concepto("TOP BIOGRAPHY", 399.00, 119.70),
            crear_concepto("BLUSA COFFEE BEAN", 699.00, 209.70),
        ],
        subtotal=None,
        impuestos=None,
        descuento_total=824.10,
        total=1922.90,
    )

    resultado = auditar_documento(ticket, confianza_ingesta=None)

    assert resultado["suma_conceptos_calculada"] == 1922.90
    assert resultado["cuadra_matematicamente"] is True
    assert resultado["regla_contable_aplicada"] == "suma_conceptos_igual_total"
    assert resultado["requiere_revision_humana"] is False


def test_confianza_ocr_baja_activa_revision_humana():
    """Aunque los números cuadren, una confianza OCR menor a 75% debe pedir revisión."""
    ticket = DocumentoFiscal(
        tipo_documento="ticket_compra",
        emisor_nombre="Distribuidora Liverpool S.A. de C.V.",
        rfc_emisor="DLI931201MI9",
        rfc_receptor=None,
        uuid_fiscal=None,
        fecha_emision="2026-12-13",
        moneda="MXN",
        conceptos=[crear_concepto("Artículo único", 500.00)],
        subtotal=None,
        impuestos=None,
        descuento_total=0.0,
        total=500.00,
    )

    resultado = auditar_documento(ticket, confianza_ingesta=0.66)

    assert resultado["cuadra_matematicamente"] is True
    assert resultado["requiere_revision_humana"] is True
    assert any("Confianza OCR" in alerta for alerta in resultado["alertas_auditoria"])


def test_rfc_formato_invalido_genera_alerta():
    """Un RFC que no cumpla la estructura del SAT debe marcarse como sospechoso."""
    factura = DocumentoFiscal(
        tipo_documento="factura_cfdi",
        emisor_nombre="EMPRESA EJEMPLO",
        rfc_emisor="RFC-INVALIDO-123",
        rfc_receptor=None,
        uuid_fiscal=None,
        fecha_emision="2026-12-10",
        moneda="MXN",
        conceptos=[crear_concepto("Consultoría", 1000.00)],
        subtotal=1000.00,
        impuestos=160.00,
        descuento_total=None,
        total=1160.00,
    )

    resultado = auditar_documento(factura, confianza_ingesta=1.0)

    assert resultado["cuadra_matematicamente"] is True
    assert resultado["requiere_revision_humana"] is True
    assert any("RFC emisor sospechoso" in alerta for alerta in resultado["alertas_auditoria"])


def test_tolerancia_por_redondeo_de_centavos():
    """Diferencias mínimas de redondeo (hasta 5 centavos) deben aceptarse como válidas."""
    factura = DocumentoFiscal(
        tipo_documento="factura_cfdi",
        emisor_nombre="SERVICIOS TECH SA",
        rfc_emisor="STE210505XY9",
        rfc_receptor=None,
        uuid_fiscal=None,
        fecha_emision="2026-12-15",
        moneda="MXN",
        conceptos=[crear_concepto("Suscripción mensual", 100.00)],
        subtotal=100.00,
        impuestos=16.01,
        descuento_total=None,
        total=116.00,
    )

    resultado = auditar_documento(factura, confianza_ingesta=1.0)

    assert resultado["cuadra_matematicamente"] is True
    assert resultado["requiere_revision_humana"] is False