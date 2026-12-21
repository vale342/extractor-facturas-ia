import csv
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import streamlit as st

RUTA_SRC = Path(__file__).resolve().parent
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

try:
    if "GEMINI_API_KEY" in st.secrets and not os.getenv("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass

from extractor_llm import procesar_documento_completo

OCR_LOCAL_DISPONIBLE = importlib.util.find_spec("easyocr") is not None


def formatear_monto(valor: float | None, moneda: str = "MXN") -> str:
    """Formatea montos con dos decimales o devuelve 'No aplica' si es None."""
    if valor is None:
        return "No aplica"
    return f"${valor:,.2f} {moneda}"


def conceptos_a_csv(conceptos: list[dict]) -> str:
    """Convierte la lista de conceptos extraídos a texto CSV listo para Excel."""
    buffer = io.StringIO()
    campos = ["descripcion", "cantidad", "precio_unitario", "descuento", "importe_final"]
    escritor = csv.DictWriter(buffer, fieldnames=campos)
    escritor.writeheader()
    escritor.writerows(conceptos)
    return buffer.getvalue()


st.set_page_config(
    page_title="Extractor Inteligente de Facturas (IDP)",
    page_icon="🧾",
    layout="wide",
)

st.title("Extractor Inteligente de Facturas y Tickets (IDP)")
st.caption(
    "Arquitectura dual: Modo Híbrido (pdfplumber/EasyOCR + Gemini) y Modo Multimodal (Gemini Visión) con auditoría contable"
)

archivo_subido = st.file_uploader(
    "Sube una factura (PDF) o la foto de un ticket (JPG, JPEG, PNG)",
    type=["pdf", "jpg", "jpeg", "png"],
)

if archivo_subido is not None:
    col_preview, col_accion = st.columns([1, 2])

    with col_preview:
        st.subheader("Documento cargado")
        st.write(f"**Archivo:** {archivo_subido.name}")
        st.write(f"**Tamaño:** {archivo_subido.size / 1024:.1f} KB")

        if archivo_subido.name.lower().endswith((".jpg", ".jpeg", ".png")):
            st.image(archivo_subido, caption="Vista previa de la imagen")
        else:
            st.info("Documento PDF listo para analizar.")

    with col_accion:
        st.subheader("Configuración y ejecución")
        opcion_modo = st.radio(
            "Elige la estrategia de extracción:",
            options=[
                "Multimodal directo (Gemini Visión sin OCR local)",
                "Híbrido (pdfplumber / EasyOCR local + Gemini texto)",
            ],
            index=0,
        )
        modo_elegido = "multimodal" if opcion_modo.startswith("Multimodal") else "hibrido"

        if not OCR_LOCAL_DISPONIBLE:
            st.caption(
                "Entorno en la nube ligero activo: los PDFs digitales soportan ambos modos y las imágenes se procesan con Gemini Visión."
            )

        if st.button("Procesar documento con IA", type="primary"):
            es_imagen = archivo_subido.name.lower().endswith((".jpg", ".jpeg", ".png"))
            if modo_elegido == "hibrido" and es_imagen and not OCR_LOCAL_DISPONIBLE:
                st.info(
                    "EasyOCR local no está cargado en este servidor ligero; redirigiendo la imagen a Gemini Visión (Multimodal)."
                )
                modo_elegido = "multimodal"

            with st.spinner(f"Ejecutando pipeline en modo {modo_elegido} y auditoría contable..."):
                try:
                    with tempfile.TemporaryDirectory() as carpeta_temp:
                        ruta_temporal = Path(carpeta_temp) / archivo_subido.name
                        ruta_temporal.write_bytes(archivo_subido.getvalue())
                        resultado = procesar_documento_completo(
                            ruta_temporal, modo=modo_elegido
                        )

                    st.session_state["ultimo_resultado"] = resultado
                    st.session_state["ultimo_nombre"] = Path(archivo_subido.name).stem
                except Exception as err:
                    st.error(f"Ocurrió un error al procesar el documento: {err}")

if "ultimo_resultado" in st.session_state:
    resultado = st.session_state["ultimo_resultado"]
    meta = resultado["metadatos_ingesta"]
    datos = resultado["datos_extraidos"]
    auditoria = resultado["auditoria"]

    st.divider()
    st.subheader("Resumen ejecutivo")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Tipo de documento", datos.get("tipo_documento") or "N/D")
    total_val = datos.get("total")
    moneda = datos.get("moneda") or "MXN"
    k2.metric("Total", f"${total_val:,.2f} {moneda}" if total_val is not None else "N/D")

    confianza_val = meta.get("confianza_ingesta")
    k3.metric(
        "Confianza ingesta",
        f"{confianza_val * 100:.1f}%" if confianza_val is not None else "Visión directa",
    )
    k4.metric(
        "Auditoría contable",
        "Cuadra" if auditoria["cuadra_matematicamente"] else "Revisar",
    )

    if auditoria["requiere_revision_humana"]:
        st.warning("Revisión humana sugerida (Human-in-the-Loop)")
        for alerta in auditoria["alertas_auditoria"]:
            st.write(f"Alerta detectada: {alerta}")
    else:
        st.success(
            f"Documento validado automáticamente sin alertas (regla: {auditoria['regla_contable_aplicada']})."
        )

    st.subheader("Datos fiscales y de operación")
    d1, d2 = st.columns(2)
    with d1:
        st.write(f"**Emisor:** {datos.get('emisor_nombre') or 'No detectado'}")
        st.write(f"**RFC Emisor:** {datos.get('rfc_emisor') or 'No detectado'}")
        st.write(f"**RFC Receptor:** {datos.get('rfc_receptor') or 'No detectado'}")
        st.write(f"**UUID Fiscal:** {datos.get('uuid_fiscal') or 'No aplica'}")
    with d2:
        st.write(f"**Fecha de emisión:** {datos.get('fecha_emision') or 'No detectada'}")
        st.write(f"**Subtotal:** {formatear_monto(datos.get('subtotal'), moneda)}")
        st.write(f"**Impuestos:** {formatear_monto(datos.get('impuestos'), moneda)}")
        st.write(f"**Descuento total:** {formatear_monto(datos.get('descuento_total'), moneda)}")
        st.write(f"**Ruta / Modelo:** `{meta['ruta_elegida']}` con `{meta['modelo_llm']}`")

    st.subheader("Desglose de conceptos")
    conceptos = datos.get("conceptos") or []
    if conceptos:
        st.dataframe(conceptos)
    else:
        st.info("No se detectaron conceptos individuales en este documento.")

    json_texto = json.dumps(resultado, indent=4, ensure_ascii=False)
    nombre_base = st.session_state.get("ultimo_nombre", "documento")

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        st.download_button(
            label="Descargar resultado completo (JSON)",
            data=json_texto,
            file_name=f"resultado_idp_{nombre_base}.json",
            mime="application/json",
        )
    with col_btn2:
        if conceptos:
            st.download_button(
                label="Descargar conceptos para Excel (CSV)",
                data=conceptos_a_csv(conceptos),
                file_name=f"conceptos_{nombre_base}.csv",
                mime="text/csv",
            )

    with st.expander("Ver JSON técnico completo"):
        st.json(resultado)