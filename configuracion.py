"""Configuración de la aplicación por entorno (desarrollo, pruebas, producción).

Todo se parametriza con variables de entorno, que pueden venir de un archivo
.env. La ruta del .env se indica en CMDB_ENV_FILE; si no se indica, se busca
un .env junto a este archivo. Ningún valor depende del equipo donde se desarrolló.

Ver .env.example para la lista completa de variables.
"""
import logging
import logging.handlers
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VERSION_FILE = BASE_DIR / "VERSION"

ENTORNOS = ("development", "testing", "production")
MODOS_AUTH = ("none", "iis")

# Valores por defecto de cada entorno. Cualquier variable de entorno los reemplaza.
_PERFILES = {
    "development": {"APP_HOST": "127.0.0.1", "AUTH_MODE": "none", "LOG_LEVEL": "DEBUG",
                    "SHOW_TECHNICAL_DETAILS": "true", "STREAMLIT_ERROR_DETAILS": "full",
                    "STREAMLIT_TOOLBAR_MODE": "developer", "FILE_WATCHER": "auto"},
    "testing": {"APP_HOST": "127.0.0.1", "AUTH_MODE": "iis", "LOG_LEVEL": "INFO",
                "SHOW_TECHNICAL_DETAILS": "true", "STREAMLIT_ERROR_DETAILS": "type",
                "STREAMLIT_TOOLBAR_MODE": "viewer", "FILE_WATCHER": "none"},
    "production": {"APP_HOST": "127.0.0.1", "AUTH_MODE": "iis", "LOG_LEVEL": "INFO",
                   "SHOW_TECHNICAL_DETAILS": "false", "STREAMLIT_ERROR_DETAILS": "none",
                   "STREAMLIT_TOOLBAR_MODE": "viewer", "FILE_WATCHER": "none"},
}


class ConfiguracionInvalida(ValueError):
    """Un valor del .env no es válido. El mensaje dice cuál y cómo corregirlo."""


@dataclass(frozen=True)
class Ajustes:
    entorno: str
    version: str
    host: str
    puerto: int
    max_upload_mb: int
    log_dir: Path
    log_nivel: str
    log_max_mb: int
    log_respaldos: int
    auth_modo: str
    auth_header: str
    auth_header_obligatorio: bool
    mostrar_detalle_tecnico: bool
    streamlit_error_details: str
    streamlit_toolbar_mode: str
    file_watcher: str
    cors_origenes: tuple = ()

    @property
    def es_produccion(self):
        return self.entorno == "production"

    @property
    def escucha_solo_local(self):
        return self.host in ("127.0.0.1", "localhost", "::1")


def cargar_env_file(ruta=None):
    """Carga el .env sin pisar variables que ya existan en el entorno del proceso.

    Si la ruta se indicó explícitamente (argumento o CMDB_ENV_FILE, como hace el servicio
    de Windows) y el archivo no existe, falla: arrancar con los valores de desarrollo
    dejaría la aplicación sin autenticación."""
    explicita = ruta or os.environ.get("CMDB_ENV_FILE")
    ruta = Path(explicita or BASE_DIR / ".env")
    if not ruta.is_file():
        if explicita:
            raise ConfiguracionInvalida(f"No existe el archivo de configuración indicado en CMDB_ENV_FILE: {ruta}")
        return None
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - python-dotenv está en requirements.txt
        return None
    # utf-8-sig: el Bloc de notas y Set-Content -Encoding UTF8 de PowerShell 5.1 agregan BOM;
    # con utf-8 la primera variable (APP_ENV) se leería como «﻿APP_ENV» y se ignoraría.
    load_dotenv(ruta, override=False, encoding="utf-8-sig")
    return ruta


def _bool(nombre, valor):
    texto = str(valor).strip().lower()
    if texto in ("1", "true", "si", "sí", "yes", "on"):
        return True
    if texto in ("0", "false", "no", "off"):
        return False
    raise ConfiguracionInvalida(f"{nombre}='{valor}' debe ser true o false")


def _entero(nombre, valor, minimo, maximo):
    try:
        numero = int(str(valor).strip())
    except ValueError:
        raise ConfiguracionInvalida(f"{nombre}='{valor}' debe ser un número entero") from None
    if not minimo <= numero <= maximo:
        raise ConfiguracionInvalida(f"{nombre}={numero} debe estar entre {minimo} y {maximo}")
    return numero


def leer(env=None):
    """Construye los ajustes a partir de un diccionario de variables (por defecto, os.environ)."""
    env = os.environ if env is None else env
    entorno = env.get("APP_ENV", "development").strip().lower()
    if entorno not in ENTORNOS:
        raise ConfiguracionInvalida(f"APP_ENV='{entorno}' debe ser uno de: {', '.join(ENTORNOS)}")
    perfil = _PERFILES[entorno]

    def valor(nombre, defecto=None):
        dato = env.get(nombre)
        return dato if dato not in (None, "") else perfil.get(nombre, defecto)

    auth_modo = valor("AUTH_MODE").strip().lower()
    if auth_modo not in MODOS_AUTH:
        raise ConfiguracionInvalida(f"AUTH_MODE='{auth_modo}' debe ser uno de: {', '.join(MODOS_AUTH)}")
    if entorno == "production" and auth_modo == "none":
        raise ConfiguracionInvalida("En producción AUTH_MODE no puede ser 'none'")
    log_dir = Path(valor("LOG_DIR", str(BASE_DIR / "logs")))
    if not log_dir.is_absolute():
        log_dir = BASE_DIR / log_dir
    nivel = valor("LOG_LEVEL").strip().upper()
    if nivel not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ConfiguracionInvalida(f"LOG_LEVEL='{nivel}' debe ser DEBUG, INFO, WARNING o ERROR")
    version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.is_file() else "dev"
    return Ajustes(
        entorno=entorno,
        version=version,
        host=valor("APP_HOST").strip(),
        puerto=_entero("APP_PORT", valor("APP_PORT", "8501"), 1024, 65535),
        max_upload_mb=_entero("MAX_UPLOAD_MB", valor("MAX_UPLOAD_MB", "200"), 1, 2048),
        log_dir=log_dir,
        log_nivel=nivel,
        log_max_mb=_entero("LOG_MAX_MB", valor("LOG_MAX_MB", "10"), 1, 1024),
        log_respaldos=_entero("LOG_BACKUP_COUNT", valor("LOG_BACKUP_COUNT", "10"), 1, 365),
        auth_modo=auth_modo,
        auth_header=valor("AUTH_HEADER", "X-CMDB-User").strip(),
        auth_header_obligatorio=_bool("AUTH_HEADER_REQUIRED", valor("AUTH_HEADER_REQUIRED", "true")),
        mostrar_detalle_tecnico=_bool("SHOW_TECHNICAL_DETAILS", valor("SHOW_TECHNICAL_DETAILS")),
        streamlit_error_details=valor("STREAMLIT_ERROR_DETAILS"),
        streamlit_toolbar_mode=valor("STREAMLIT_TOOLBAR_MODE"),
        file_watcher=valor("FILE_WATCHER"),
        cors_origenes=tuple(o.strip().rstrip("/") for o in valor("CORS_ALLOWED_ORIGINS", "").split(",")
                            if o.strip()),
    )


@lru_cache(maxsize=1)
def actual():
    """Ajustes del proceso en curso (se leen una vez)."""
    cargar_env_file()
    return leer()


# ---------------------------------------------------------------------------
# Logs con rotación
# ---------------------------------------------------------------------------
FORMATO_LOG = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"


def configurar_logs(ajustes):
    """Logs rotativos: app.log (funcionamiento y errores) y auditoria.log (quién hizo qué).

    Es idempotente: Streamlit re-ejecuta el script en cada interacción."""
    raiz = logging.getLogger("cmdb")
    if getattr(raiz, "_cmdb_configurado", False):
        return raiz
    ajustes.log_dir.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter(FORMATO_LOG)

    def rotativo(nombre):
        handler = logging.handlers.RotatingFileHandler(
            ajustes.log_dir / nombre, maxBytes=ajustes.log_max_mb * 1024 * 1024,
            backupCount=ajustes.log_respaldos, encoding="utf-8", delay=True)
        handler.setFormatter(formato)
        return handler

    raiz.setLevel(ajustes.log_nivel)
    raiz.addHandler(rotativo("app.log"))
    raiz.propagate = False
    auditoria = logging.getLogger("cmdb.auditoria")
    auditoria.setLevel(logging.INFO)
    auditoria.addHandler(rotativo("auditoria.log"))
    auditoria.propagate = False
    raiz._cmdb_configurado = True
    return raiz
