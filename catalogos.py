"""Valores predeterminados de cada esquema de validación.

Este archivo reemplaza a la base de datos: aquí se editan, en un solo lugar, los
valores permitidos y los maestros de referencia que usan las reglas de negocio.

REGLA IMPORTANTE: una lista vacía significa «no validar ese campo».
Así, mientras no cargue sus aplicaciones o sus responsables, la app no marcará
advertencias falsas; el día que los complete, la validación se activa sola.

Todas las comparaciones contra estas listas se hacen en mayúsculas y sin tildes
(ver `normalizar`), así que da igual cómo escriba los valores de sus listas.
"""
import unicodedata

# Rellenos que no cuentan como dato en un campo obligatorio (niveles alto y medio).
# En el nivel bajo se aceptan, porque ahí «NO APLICA» suele ser un valor legítimo.
MARCADORES_GENERICOS = ["N/A", "NA", "N.A.", "NO APLICA", "-", "--", ".", "0", "SIN DATO",
                        "SIN INFORMACION", "PENDIENTE", "POR DEFINIR", "XXX", "X", "NULL",
                        "NONE", "NAN", "?", "TBD"]

# Listas compartidas por los esquemas CMDB (Organizaciones, Proveedores, Contratos,
# Telecomunicaciones). Se aceptan nombres y códigos ISO; las banderas emoji del
# export de Jira Assets se ignoran al comparar.
_PAISES_CMDB = ["CHILE", "CL", "CHL", "COLOMBIA", "CO", "COL", "PERU", "PE", "PER",
                "ARGENTINA", "AR", "BRASIL", "BRAZIL", "BR", "MEXICO", "MX", "PANAMA", "PA",
                "ECUADOR", "EC", "BOLIVIA", "BO", "URUGUAY", "UY", "PARAGUAY", "PY",
                "VENEZUELA", "VE", "COSTA RICA", "CR", "ESTADOS UNIDOS", "USA", "US",
                "CANADA", "CA", "ESPAÑA", "ES", "REINO UNIDO", "UK", "GB", "ALEMANIA", "DE",
                "FRANCIA", "FR", "IRLANDA", "IE", "SUIZA", "CH", "LUXEMBURGO", "LU",
                "PAISES BAJOS", "NL", "ISRAEL", "IL", "INDIA", "IN",
                "EXTRANJERO", "INTERNACIONAL", "TRANSVERSAL", "REGIONAL"]
# Nivel de clasificación de seguridad (C-I-D y criticidad). Se aceptan ambos géneros.
_NIVELES_CMDB = ["ALTO", "MEDIO", "BAJO", "CRITICO", "ALTA", "MEDIA", "BAJA", "CRITICA", "1", "2", "3"]
_SI_NO = ["SI", "NO"]

CATALOGOS = {
    # -----------------------------------------------------------------------
    "Licencias TI": {
        # Se compara con la columna "Producto asociado".
        # Ejemplo: ["SAP ERP", "Salesforce", "Active Directory"]
        "aplicaciones": [],
        # Correos válidos para la columna "Responsable / Correo" (sin distinguir mayúsculas).
        # Ejemplo: ["juan.perez@empresa.com", "maria.gomez@empresa.com"]
        "responsables": [],
        # Se compara con la columna "Pais".
        "paises": ["Colombia", "Perú", "Chile", "tranversal"],
    },
    # -----------------------------------------------------------------------
    "Dominios": {
        # Se compara con la columna "Activo Asociado".
        "aplicaciones": [],
        # Se compara con la columna "Responsable TI".
        "responsables": [],
        "paises": ["Colombia", "Perú", "Chile"],
    },
    # -----------------------------------------------------------------------
    "Certificados": {
        # Se compara con la columna "Activo asociado".
        "aplicaciones": [],
        "tipos_certificado": ["OV", "EV", "Firma Digital", "Interno"],
        "estados": ["Activo", "Por Renovar", "Por vencer", "Vencido", "Inactivo"],
    },
    # -----------------------------------------------------------------------
    "Cuentas": {
        "estado": ["ACTIVO", "INACTIVO", "SUSPENDIDO", "RETIRADO"],
        "novedad": ["CREACION", "MODIFICACION", "RETIRO", "SIN NOVEDAD"],
        "criticidad": ["ALTA", "MEDIA", "BAJA", "CRITICA"],
        # Nivel de confidencialidad/integridad/disponibilidad.
        "cia": ["ALTO", "MEDIO", "BAJO", "1", "2", "3"],
        "paises": ["CO", "COL", "COLOMBIA", "PA", "PANAMA", "PE", "PER", "PERU", "PERÚ",
                   "CL", "CHL", "CHILE", "MX", "MEX", "MEXICO", "MÉXICO",
                   "US", "USA", "ESTADOS UNIDOS"],
    },
    # -----------------------------------------------------------------------
    "Usuario": {
        "estado": ["ACTIVO", "INACTIVO", "SUSPENDIDO", "RETIRADO"],
        "tipo_identificacion": ["CC", "CE", "PASAPORTE", "NIT", "PEP"],
    },
    # -----------------------------------------------------------------------
    "Infraestructura": {
        "ambiente": ["PRODUCCION", "DESARROLLO", "PRUEBAS", "STAGING"],
        "estado": ["ACTIVO", "INACTIVO", "MANTENIMIENTO", "RETIRADO"],
        "cia": ["ALTA", "MEDIA", "BAJA", "CRITICA", "SI", "NO"],
    },
    # -----------------------------------------------------------------------
    # Esquemas CMDB. Reglas en reglas_cmdb.py, tomadas del «Análisis de Calidad
    # de Datos CMDB». Las listas vacías son maestros que aún no se han cargado.
    "Organizaciones": {
        "estado": ["ACTIVO", "INACTIVO", "DUPLICADO"],
        "paises": _PAISES_CMDB,
        # 42 valores distintos en el perfilamiento (EMISORES, CLIENTE, AFP...): cárguelos para validarlos.
        "tipo_organizacion": [],
        "tier": ["1", "2", "3", "NO APLICA"],
        "importancia": ["ALTA", "MEDIA", "BAJA", "NO APLICA"],
        "presencia": [],
        "categoria_lider": [],
        "sub_categoria": [],
        "segmento": [],
        "cia": _NIVELES_CMDB,
        "datos_personales": _SI_NO,
    },
    # -----------------------------------------------------------------------
    "Proveedores": {
        "estado": ["ACTIVO", "INACTIVO", "SUSPENDIDO", "RETIRADO"],
        "paises": _PAISES_CMDB,
        "tipo_doc_tributario": ["NIT", "RUT", "RUC", "CUIT", "RFC", "EIN", "TAX ID", "VAT",
                                "CC", "CE", "DNI", "PASAPORTE", "OTRO"],
        "cia": _NIVELES_CMDB,
        "datos_personales": _SI_NO,
        "se_renovara": _SI_NO,
        # Maestro de aplicaciones para «Aplicacion Relacionada» (integridad referencial).
        "aplicaciones": [],
        "areas": [],
    },
    # -----------------------------------------------------------------------
    "Contratos": {
        "estado": ["VIGENTE", "ACTIVO", "POR RENOVAR", "POR VENCER", "EN RENOVACION",
                   "VENCIDO", "FINALIZADO", "CANCELADO", "INACTIVO"],
        "paises": _PAISES_CMDB,
        "tipo_contrato": [],
        "criticidad_contrato": _NIVELES_CMDB,
        "cia": _NIVELES_CMDB,
        "datos_personales": _SI_NO,
        "si_no": _SI_NO,
        # Maestros para la integridad referencial (vacíos = no validar).
        "proveedores": [],
        "organizaciones": [],
        "productos": [],
        "responsables": [],
        "gerencias": [],
        "areas": [],
    },
    # -----------------------------------------------------------------------
    "Telecomunicaciones": {
        "estado": ["ACTIVO", "INACTIVO", "MANTENIMIENTO", "RETIRADO"],
        "ambiente": ["PRODUCCION", "DESARROLLO", "PRUEBAS", "STAGING"],
        "paises": _PAISES_CMDB,
        "cia": _NIVELES_CMDB,
        "datos_personales": _SI_NO,
        "obsolescencia": _NIVELES_CMDB + _SI_NO,
        # Maestros para la integridad referencial (vacíos = no validar).
        "tipos": [],
        "fabricantes": [],
        "modelos": [],
        "datacenters": [],
        "tipos_ubicacion": [],
        "empresas": [],
        "custodios": [],
    },
    # -----------------------------------------------------------------------
    # Valores tomados del diccionario de atributos «ATRIBUTOS SEG INFORMATICA».
    "Seguridad Informática": {
        "estado": ["ACTIVO", "INACTIVO", "PENDIENTE DAR DE BAJA"],
        "ambiente": ["Contingencia", "Produccion", "Servidor Fisico", "SaaS", "Servidores Virtuales",
                     "Equipo Fisico", "Servicio Fisico", "Pruebas", "Appliance Fisicos", "Pre-Produccion"],
        "antiguedad": ["1", "2", "3", "4", "5", "6"],
        "paises": _PAISES_CMDB,
        "cia": _NIVELES_CMDB,
        "datos_personales": _SI_NO,
        "si_no": _SI_NO,
        # Maestros para la integridad referencial (vacíos = no validar).
        "tipos": [],
        "fabricantes": [],
        "modelos": [],
        "roles": [],
        "empresas": [],
        "colaboradores": [],
        "proveedores": [],
    },
    # «General» no aplica reglas de negocio, solo métricas de calidad.
    "General": {},
}

# Listas que existían en el código pero que ningún validador compara todavía.
# Se conservan aquí para no perder la información: para activarlas hay que
# escribir la comprobación en validators.py.
PENDIENTES_DE_APLICAR = {
    "Licencias TI": {
        "tipos_licencia": ["Hardware", "Software", "Soporte", "Nube"],
        "tipos_vigencia": ["Activo", "Por Renovar", "Por vencer", "Vencido", "Inactivo"],
        "tipos_usuario": ["Equipos de Computo", "Celulares", "Personas", "Cuentas"],
        "entornos": ["Producción", "Pruebas", "Certificación", "Todos los Anteriores", "No Aplica"],
        "estados": ["Vigente", "Vencida", "Finalizada"],
        "monedas": ["USD", "UF", "COP", "CLP", "PEN", "EUR", "Varias monedas"],
    },
    "Dominios": {
        "tipos_vigencia": ["Anual", "semestral", "Mensual"],
        "entornos": ["Producción", "Pruebas", "Certificación", "Todos los Anteriores", "No Aplica"],
        "estados": ["Activo", "Por Renovar", "Por vencer", "Vencido", "Inactivo"],
    },
    "Certificados": {
        "tipos_vigencia": ["Anual", "Mensual", "Vitalicia"],
    },
}


def catalogo(esquema):
    """Valores predeterminados del esquema indicado."""
    return CATALOGOS.get(esquema, {})


def valores(esquema, clave):
    """Lista de valores permitidos de un campo. Vacía significa «no validar»."""
    return list(catalogo(esquema).get(clave, []))


def normalizar(valor):
    """Forma comparable de un valor: sin tildes, en mayúsculas y sin espacios en
    los extremos. Un número entero escrito como decimal (1.0) se compara como «1»."""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    return texto.strip().upper()


def conjunto_normalizado(valores_lista):
    """Conjunto de valores normalizados, listo para comparar con `normalizar`."""
    return {normalizar(v) for v in valores_lista}


def conjunto(esquema, clave):
    """Los mismos valores normalizados (mayúsculas, sin tildes), listos para comparar."""
    return conjunto_normalizado(valores(esquema, clave))


def enums(esquema, claves=None):
    """Diccionario {campo: conjunto de valores en mayúsculas} del esquema."""
    claves = claves if claves is not None else catalogo(esquema).keys()
    return {clave: conjunto(esquema, clave) for clave in claves}
