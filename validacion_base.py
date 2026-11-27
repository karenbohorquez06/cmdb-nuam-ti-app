"""Utilidades comunes a todas las reglas de validación.

Las usan validators.py (esquemas originales) y reglas_cmdb.py (esquemas CMDB
definidos de forma declarativa). Aquí no hay reglas de negocio, solo piezas
reutilizables: lectura de celdas, normalización, formatos y conteo de nulos.
"""
import ipaddress
import re
import unicodedata
from datetime import date, datetime

import pandas as pd

import catalogos

_norm = catalogos.normalizar

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
URL_RE = re.compile(r"^https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+")
DOMAIN_RE = re.compile(r"^([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$")
TICKET_RE = re.compile(r"^TK-[0-9]{6,}$", re.IGNORECASE)
# Clave de objeto en la CMDB (Jira Assets): prefijo y número, por ejemplo NPC-915837.
OBJECT_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-(\d+)$")
# Referencia a un ticket o incidencia de Jira: ABC-123.
JIRA_ISSUE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]+-\d+$")
PHONE_RE = re.compile(r"^\+?[\d\s().-]+$")
# Texto mal decodificado (UTF-8 leído como Windows-1252): «BOGOTÃƒÂ», «fantasÃ­a», «ðŸ‡¨ðŸ‡´».
MOJIBAKE_RE = re.compile("Ã[\u0080-¿ƒ]|Â[\u0080-¿]|ðŸ|â€")
_LETRAS = "A-Za-zÁÉÍÓÚÜÑáéíóúüñ"
_PAIS_RE = re.compile(rf"[{_LETRAS}][{_LETRAS} .'()-]*$")


# ---------------------------------------------------------------------------
# Celdas y columnas
# ---------------------------------------------------------------------------
def _present(value):
    return pd.notna(value) and str(value).strip() != ""


def _text(value):
    return str(value).strip()


def _repair_mojibake(text):
    """Intenta deshacer el texto UTF-8 leído como Windows-1252; si no aplica, lo deja igual."""
    try:
        return text.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def _canonical(value):
    """Nombre de columna comparable: sin tildes, signos, espacios ni mayúsculas."""
    text = _repair_mojibake(str(value))
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _num(row, col):
    """Valor numérico de una celda, o None si está vacía o no es número."""
    if col is None:
        return None
    value = pd.to_numeric(row.get(col), errors="coerce")
    return None if pd.isna(value) else float(value)


def _resolve_columns(df, fields):
    """{clave: columna real del archivo} usando los alias de `fields`.

    Los nombres se comparan sin tildes, mayúsculas, espacios ni signos, así que
    «País», «Pais» y «PAIS» se reconocen como la misma columna."""
    by_name = {_canonical(c): c for c in df.columns}
    found = {}
    for key, alternatives in fields.items():
        for alternative in alternatives:
            column = by_name.get(_canonical(alternative))
            if column is not None:
                found[key] = column
                break
    return found


def _missing_column_warnings(columns, fields, keys):
    """Avisa de las columnas esperadas que no están: sus reglas no se aplicaron."""
    return [f"Columna '{fields[key][0]}' no encontrada: no se aplicaron sus reglas"
            for key in keys if key not in columns]


def _null_counts(df, columns, keys, required=None):
    """(celdas vacías, celdas evaluadas) de esos campos.

    `required` es {clave: máscara booleana por fila}: un campo condicional (por
    ejemplo, el ticket de retiro, que solo aplica a registros RETIRADOS) se mide
    solo en las filas donde es obligatorio, para no contar como nulo un vacío legítimo."""
    required = required or {}
    missing = total = 0
    for key in keys:
        if key not in columns:
            continue
        present = df[columns[key]].map(_present).astype(bool)
        mask = required.get(key)
        mask = pd.Series(True, index=df.index) if mask is None else mask.astype(bool)
        total += int(mask.sum())
        missing += int((mask & ~present).sum())
    return missing, total


def _null_ratio(df, columns, keys, required=None):
    missing, total = _null_counts(df, columns, keys, required)
    return missing / total if total else 0.0


def _normalized_column(df, columns, key):
    """Columna normalizada (mayúsculas, sin tildes); vacía si no existe o la celda está vacía."""
    if key not in columns:
        return pd.Series("", index=df.index)
    return df[columns[key]].map(lambda v: _norm(v) if _present(v) else "")


# ---------------------------------------------------------------------------
# Formatos
# ---------------------------------------------------------------------------
def es_marcador_generico(value):
    """True si la celda trae un relleno («N/A», «-», «SIN DATO»…) en vez de un dato real."""
    return _present(value) and _norm(value) in catalogos.conjunto_normalizado(catalogos.MARCADORES_GENERICOS)


def tiene_mojibake(value):
    return isinstance(value, str) and bool(MOJIBAKE_RE.search(value))


def normalizar_pais(value):
    """País comparable: quita banderas emoji (también si llegaron mal decodificadas)
    y cualquier prefijo que no sean letras. «🇨🇴 Colombia» y «ðŸ‡¨ðŸ‡´ Colombia» → «COLOMBIA»."""
    text = _repair_mojibake(_text(value))
    match = _PAIS_RE.search(text)
    return _norm(match.group(0) if match else text)


def a_fecha(value):
    """Convierte la celda en Timestamp (sin hora) o None. Acepta fechas ya tipadas,
    texto ISO (2025-06-06 10:49) y día/mes/año (06/06/2025)."""
    if isinstance(value, (datetime, date)):
        return None if pd.isna(value) else pd.Timestamp(value).normalize()
    if not _present(value):
        return None
    text = _text(value)
    stamp = pd.to_datetime(text, errors="coerce", format="ISO8601")
    if pd.isna(stamp):
        stamp = pd.to_datetime(text, errors="coerce", format="mixed", dayfirst=True)
    return None if pd.isna(stamp) else stamp.normalize()


def es_fecha(value):
    """True si la celda es una fecha válida (ya tipada o texto reconocible)."""
    return a_fecha(value) is not None


def es_email(value):
    return bool(EMAIL_RE.fullmatch(_text(value)))


def es_lista_emails(value):
    """Varios correos separados por coma, punto y coma o espacios."""
    partes = [p for p in re.split(r"[;,\s]+", _text(value)) if p]
    return bool(partes) and all(EMAIL_RE.fullmatch(p) for p in partes)


def es_url(value):
    return bool(URL_RE.match(_text(value)))


def es_telefono(value):
    """Dígitos con +, espacios, guiones o paréntesis; entre 7 y 15 dígitos."""
    text = _text(value)
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    digitos = re.sub(r"\D", "", text)
    return bool(PHONE_RE.fullmatch(text)) and 7 <= len(digitos) <= 15


def es_ip(value):
    try:
        ipaddress.ip_address(_text(value))
        return True
    except ValueError:
        return False


MAC_RE = re.compile(r"(?:[0-9A-Fa-f]{2}([:-]))(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}|"
                    r"[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}|[0-9A-Fa-f]{12}")


def es_mac(value):
    """MAC en formato 00:1A:2B:3C:4D:5E, 00-1A-..., 001a.2b3c.4d5e o 12 hex seguidos."""
    return bool(MAC_RE.fullmatch(_text(value)))


def a_subred(value):
    """Red IPv4/IPv6 en notación CIDR (10.0.0.0/24) o None."""
    texto = _text(value)
    if "/" not in texto:
        return None
    try:
        return ipaddress.ip_network(texto, strict=False)
    except ValueError:
        return None


def es_subred(value):
    return a_subred(value) is not None


def es_entero_no_negativo(value):
    number = pd.to_numeric(value, errors="coerce")
    return not pd.isna(number) and float(number).is_integer() and number >= 0


def es_lista_tickets(value):
    """Uno o varios tickets de Jira (ABC-123) separados por coma, punto y coma o espacios."""
    partes = [p for p in re.split(r"[;,\s]+", _text(value)) if p]
    return bool(partes) and all(JIRA_ISSUE_RE.fullmatch(p) for p in partes)


# ---------------------------------------------------------------------------
# Identificación tributaria (Colombia, Chile y Perú)
# ---------------------------------------------------------------------------
def _dv_nit(base):
    pesos = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    resto = sum(int(d) * pesos[i] for i, d in enumerate(reversed(base))) % 11
    return str(resto if resto < 2 else 11 - resto)


def _dv_rut(base):
    total, factor = 0, 2
    for d in reversed(base):
        total += int(d) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - total % 11
    return "0" if resto == 11 else "K" if resto == 10 else str(resto)


def _dv_ruc(numero):
    pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    resto = 11 - sum(int(numero[i]) * pesos[i] for i in range(10)) % 11
    return str(resto % 10)


TIPO_DOC_POR_PAIS = {"COLOMBIA": "NIT", "CO": "NIT", "COL": "NIT",
                     "CHILE": "RUT", "CL": "RUT", "CHL": "RUT",
                     "PERU": "RUC", "PE": "RUC", "PER": "RUC"}


def revisar_doc_tributario(numero, pais=None, tipo=None):
    """Revisa un documento tributario según el país o el tipo indicado.

    Devuelve None si está bien o no hay regla para ese país/tipo; si no, el
    problema: ("formato", detalle) o ("dv", detalle). Admite puntos, guion y una
    letra inicial de prefijo (por ejemplo «C20555387785»), sin perder ceros."""
    if tipo is not None and _present(tipo):
        tipo = _norm(tipo)
    else:
        tipo = TIPO_DOC_POR_PAIS.get(normalizar_pais(pais) if pais is not None and _present(pais) else "")
    if tipo not in {"NIT", "RUT", "RUC"}:
        return None
    text = re.sub(r"[\s.]", "", _text(numero)).upper()
    if re.fullmatch(r"[A-Z]\d.*", text) and tipo != "RUT":
        text = text[1:]
    if tipo == "NIT":
        # Con guion el último dígito es el verificador. Sin guion solo se asume
        # cuando son 10 dígitos que empiezan por 8 o 9 (NIT de empresa + DV).
        m = re.fullmatch(r"(\d{6,10})-(\d)", text) or re.fullmatch(r"([89]\d{8})(\d)", text)
        if not m:
            if re.fullmatch(r"\d{6,10}", text):
                return None  # NIT sin dígito verificador (o cédula): formato válido
            return ("formato", "un NIT debe tener 6 a 10 dígitos y, opcionalmente, guion y dígito verificador")
        dv = _dv_nit(m.group(1))
        return None if dv == m.group(2) else ("dv", f"el dígito verificador del NIT debería ser {dv}")
    if tipo == "RUT":
        m = re.fullmatch(r"[A-Z]?(\d{7,8})-?([\dK])", text)
        if not m:
            return ("formato", "un RUT debe tener 7 u 8 dígitos, guion y dígito verificador (0-9 o K)")
        dv = _dv_rut(m.group(1))
        return None if dv == m.group(2) else ("dv", f"el dígito verificador del RUT debería ser {dv}")
    if not re.fullmatch(r"(10|15|16|17|20)\d{9}", text):
        return ("formato", "un RUC debe tener 11 dígitos y empezar por 10, 15, 16, 17 o 20")
    return None if _dv_ruc(text) == text[-1] else ("dv", f"el dígito verificador del RUC debería ser {_dv_ruc(text)}")


_SUFIJOS_SOCIETARIOS = re.compile(
    r"\b(S\s?A\s?S|S\s?A\s?C|S\s?A\s?A|S\s?A|S\s?P\s?A|LTDA|LIMITADA|E\s?I\s?R\s?L|SRL|S\s?R\s?L|"
    r"INC|LLC|CORP|CORPORATION|CO|LTD|GMBH|SOCIEDAD ANONIMA|Y CIA|CIA)\b")


def razon_social_canonica(value):
    """Nombre comparable para detectar homónimos: sin tildes, signos ni sufijos societarios."""
    text = re.sub(r"[^A-Z0-9 ]+", " ", _norm(_repair_mojibake(_text(value))))
    text = _SUFIJOS_SOCIETARIOS.sub(" ", text)
    return re.sub(r"\s+", "", text)


def doc_canonico(value):
    """Documento comparable: solo dígitos y la K del RUT chileno."""
    return re.sub(r"[^0-9K]", "", _text(value).upper())
