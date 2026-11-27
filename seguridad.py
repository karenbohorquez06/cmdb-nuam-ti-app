"""Identidad del usuario y auditoría.

Con AUTH_MODE=iis, la autenticación la hace IIS con Autenticación de Windows
(Active Directory) y la autorización por grupo de AD. IIS reenvía el usuario
autenticado en una cabecera (por defecto X-CMDB-User) y la aplicación:

* bloquea la sesión si la cabecera no llega (falla cerrado), y
* registra en auditoria.log quién entra y qué archivos y validaciones procesa.

La cabecera solo es confiable porque la aplicación escucha en 127.0.0.1: nadie
fuera del servidor puede hablarle sin pasar por IIS, que la sobrescribe.
La aplicación nunca recibe ni guarda contraseñas.
"""
import logging
import re

import streamlit as st

_USUARIO_VALIDO = re.compile(r"^[\w.\-$@\\ ]{1,128}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

log = logging.getLogger("cmdb.seguridad")
auditoria_log = logging.getLogger("cmdb.auditoria")


def limpiar_para_log(valor, largo=200):
    """Evita la inyección en logs (saltos de línea) y recorta textos largos."""
    texto = _CONTROL.sub(" ", str(valor))
    return texto if len(texto) <= largo else texto[:largo] + "…"


def usuario_desde_cabeceras(cabeceras, nombre_cabecera):
    """Usuario autenticado (DOMINIO\\usuario) o None si falta o no es válido."""
    if not cabeceras:
        return None
    valor = cabeceras.get(nombre_cabecera)
    if valor is None:
        # st.context.headers no distingue mayúsculas, pero un dict normal sí.
        valor = next((v for k, v in cabeceras.items() if k.lower() == nombre_cabecera.lower()), None)
    valor = (valor or "").strip()
    return valor if _USUARIO_VALIDO.fullmatch(valor) else None


def _cabeceras_actuales():
    try:
        return st.context.headers
    except Exception:  # fuera de una sesión de Streamlit (pruebas, scripts)
        return {}


def auditar(evento, usuario=None, **datos):
    """Registra un evento de auditoría sin contenido de los archivos (solo metadatos)."""
    usuario = usuario if usuario is not None else st.session_state.get("_cmdb_usuario", "-")
    detalle = " ".join(f"{k}={limpiar_para_log(v)!r}" for k, v in datos.items())
    auditoria_log.info("evento=%s usuario=%s %s", evento, limpiar_para_log(usuario, 128), detalle)


def auditar_una_vez(clave, evento, **datos):
    """Igual que auditar, pero solo la primera vez en la sesión (Streamlit re-ejecuta el script)."""
    vistos = st.session_state.setdefault("_cmdb_auditados", set())
    if clave in vistos:
        return
    vistos.add(clave)
    auditar(evento, **datos)


def exigir_acceso(ajustes):
    """Devuelve el usuario de la sesión o detiene la página si el acceso no está autorizado."""
    if "_cmdb_usuario" in st.session_state:
        return st.session_state["_cmdb_usuario"]
    if ajustes.auth_modo == "none":
        usuario = "anonimo"
    else:
        usuario = usuario_desde_cabeceras(_cabeceras_actuales(), ajustes.auth_header)
        if usuario is None and ajustes.auth_header_obligatorio:
            auditar("acceso_denegado", usuario="-", motivo=f"sin cabecera {ajustes.auth_header}")
            st.error("**Acceso no autorizado.** No se recibió la identidad del usuario de Active Directory. "
                     "Ingrese por la URL publicada de la aplicación o contacte a soporte.")
            st.stop()
        usuario = usuario or "desconocido"
    st.session_state["_cmdb_usuario"] = usuario
    auditar("inicio_sesion", usuario=usuario, entorno=ajustes.entorno, version=ajustes.version)
    return usuario
