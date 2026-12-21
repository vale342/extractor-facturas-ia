import warnings
from pathlib import Path
import cv2
import easyocr

warnings.filterwarnings("ignore", category=UserWarning, module="torch")


def preprocesar_imagen(ruta_imagen: Path) -> Path:
    """Normaliza tamaño, reduce ruido de papel térmico y equilibra contraste."""
    if not ruta_imagen.exists():
        raise FileNotFoundError(f"No se encontró la imagen: {ruta_imagen}")

    imagen = cv2.imread(str(ruta_imagen))
    if imagen is None:
        raise ValueError(f"No se pudo leer la imagen. Verifica el archivo: {ruta_imagen}")

    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)

    alto, ancho = gris.shape
    if ancho < 1200:
        escala = 1400 / ancho
        gris = cv2.resize(gris, None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    elif ancho > 2000:
        escala = 1600 / ancho
        gris = cv2.resize(gris, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)

    sin_ruido = cv2.fastNlMeansDenoising(gris, h=7, templateWindowSize=7, searchWindowSize=21)
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    mejorada = clahe.apply(sin_ruido)

    ruta_salida = ruta_imagen.with_name(f"{ruta_imagen.stem}_procesada.png")
    cv2.imwrite(str(ruta_salida), mejorada)
    return ruta_salida


def ejecutar_ocr(ruta_imagen: Path, lector: easyocr.Reader) -> dict:
    """Ejecuta EasyOCR sobre una imagen y calcula métricas de confianza."""
    if not ruta_imagen.exists():
        raise FileNotFoundError(f"No se encontró la imagen: {ruta_imagen}")

    resultados = lector.readtext(str(ruta_imagen))

    lineas = []
    confianzas = []
    lineas_baja_confianza = []

    for _caja, texto, confianza in resultados:
        confianza_num = float(confianza)
        lineas.append(texto)
        confianzas.append(confianza_num)

        if confianza_num < 0.60:
            lineas_baja_confianza.append(
                {"texto": texto, "confianza": round(confianza_num, 2)}
            )

    confianza_promedio = (
        round(sum(confianzas) / len(confianzas), 2) if confianzas else 0.0
    )

    return {
        "archivo_leido": str(ruta_imagen),
        "texto_completo": "\n".join(lineas),
        "total_fragmentos": len(lineas),
        "confianza_promedio": confianza_promedio,
        "revisar_manualmente": lineas_baja_confianza,
    }


def extraer_texto_imagen(ruta_imagen: Path, usar_preprocesamiento: bool = True) -> dict:
    """Función reutilizable para extraer texto de una imagen desde otros módulos."""
    lector = easyocr.Reader(["es"], gpu=False)
    ruta_objetivo = preprocesar_imagen(ruta_imagen) if usar_preprocesamiento else ruta_imagen
    return ejecutar_ocr(ruta_objetivo, lector)


if __name__ == "__main__":
    ruta_ticket = Path("datos_prueba") / "ticket_prueba.jpeg"
    lector_compartido = easyocr.Reader(["es"], gpu=False)

    print("1) Evaluando imagen ORIGINAL...")
    res_original = ejecutar_ocr(ruta_ticket, lector_compartido)

    print("2) Evaluando imagen PREPROCESADA (escala + filtro de ruido + CLAHE suave)...")
    ruta_proc = preprocesar_imagen(ruta_ticket)
    res_procesada = ejecutar_ocr(ruta_proc, lector_compartido)

    print("\n--- COMPARATIVA DE CALIDAD OCR ---")
    print(
        f"Original     -> Fragmentos: {res_original['total_fragmentos']} | "
        f"Confianza promedio: {res_original['confianza_promedio'] * 100:.1f}% | "
        f"Alertas (<60%): {len(res_original['revisar_manualmente'])}"
    )
    print(
        f"Preprocesada -> Fragmentos: {res_procesada['total_fragmentos']} | "
        f"Confianza promedio: {res_procesada['confianza_promedio'] * 100:.1f}% | "
        f"Alertas (<60%): {len(res_procesada['revisar_manualmente'])}"
    )

    mejor = (
        res_procesada
        if res_procesada["confianza_promedio"] >= res_original["confianza_promedio"]
        else res_original
    )
    print(f"\nGanadora: {mejor['archivo_leido']}")
    print("\n--- TEXTO DE LA VERSIÓN GANADORA ---")
    print(mejor["texto_completo"])