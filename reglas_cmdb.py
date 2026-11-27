"""Reglas de validación de los esquemas CMDB: Organizaciones, Proveedores,
Contratos, Telecomunicaciones y Seguridad Informática.

Base: «Análisis de Calidad de Datos CMDB» (hojas Perfilamiento, Reglas propuestas
y Hallazgos). Siguen la misma línea que Cuentas, Usuario e Infraestructura:

* Nivel ALTO: identidad del objeto. Si falta la columna, no se valida el archivo;
  una celda vacía, con un marcador genérico («N/A», «-»…) o con formato inválido
  es un ERROR.
* Nivel MEDIO: datos maestros y de gestión. Vacío o inválido es ADVERTENCIA y el
  porcentaje global de vacíos no debe superar el 5 %.
* Nivel BAJO: datos descriptivos. Solo se revisan cuando tienen valor; el
  porcentaje global de vacíos no debe superar el 20 %.

A diferencia de los esquemas originales, aquí cada esquema se DECLARA (qué campos
tiene, su nivel, formato, catálogo y si es único) y un único motor aplica las
reglas comunes. Lo propio de cada esquema (coherencia entre campos, duplicados
por país, vencimientos) va en funciones de regla cruzada.

Score: cumplimiento = celdas correctas / celdas aplicables, ponderado 40/35/25 por
nivel. Los campos condicionales o vacíos de nivel bajo no aplican (se excluyen).
"""
import ipaddress
import re
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

import catalogos
from validacion_base import (
    OBJECT_KEY_RE, URL_RE, _norm, _present, _resolve_columns, _text, a_fecha, a_subred, doc_canonico,
    es_email, es_entero_no_negativo, es_fecha, es_ip, es_lista_emails, es_lista_tickets, es_mac,
    es_marcador_generico, es_subred, es_telefono, es_url, normalizar_pais, razon_social_canonica,
    revisar_doc_tributario, tiene_mojibake, TIPO_DOC_POR_PAIS,
)

UMBRAL_NULOS = {"medio": 0.05, "bajo": 0.20}
PESOS = {"alto": 0.40, "medio": 0.35, "bajo": 0.25}

# Formatos disponibles para los campos: (función de validación, explicación del error).
FORMATOS = {
    "email": (es_email, "no tiene un formato de correo válido"),
    "emails": (es_lista_emails, "debe contener correos válidos separados por ; o ,"),
    "url": (es_url, "no es una URL válida (debe empezar por http:// o https://)"),
    "telefono": (es_telefono, "debe tener entre 7 y 15 dígitos (se admiten +, espacios, guiones y paréntesis)"),
    "fecha": (es_fecha, "no es una fecha válida"),
    "entero": (es_entero_no_negativo, "debe ser un número entero no negativo"),
    "ip": (es_ip, "no tiene un formato IPv4 o IPv6 válido"),
    "mac": (es_mac, "no es una dirección MAC válida (ej. 00:1A:2B:3C:4D:5E)"),
    "subred": (es_subred, "no es una subred en notación CIDR (ej. 10.0.0.0/24)"),
    "key": (lambda v: bool(OBJECT_KEY_RE.fullmatch(_text(v))),
            "debe tener el formato PREFIJO-número (ej. NPC-915837)"),
    "tickets": (es_lista_tickets, "debe contener claves de ticket de Jira (ej. ABC-123)"),
    "sin_url": (lambda v: not URL_RE.match(_text(v)), "contiene una URL en lugar de un dato de contacto"),
    "categoria_numerada": (lambda v: bool(re.fullmatch(r"\d+\.\s*\S.*", _text(v))),
                           "debe seguir el formato «N. NOMBRE» (ej. 1. BANCO)"),
}


@dataclass(frozen=True)
class Campo:
    """Definición de un campo del esquema. El primer alias es su nombre oficial."""
    alias: tuple
    nivel: str = "bajo"            # alto | medio | bajo
    catalogo: str = None           # clave en catalogos.py; lista vacía = no validar
    formato: str = None            # clave en FORMATOS
    unico: bool = False            # el valor no puede repetirse en el archivo
    estricto: bool = True          # False: un valor fuera de catálogo en nivel alto es advertencia
    columna_obligatoria: bool = None  # por defecto, solo las de nivel alto

    @property
    def etiqueta(self):
        return self.alias[0]

    @property
    def exige_columna(self):
        return self.nivel == "alto" if self.columna_obligatoria is None else self.columna_obligatoria


@dataclass
class Esquema:
    nombre: str
    campos: dict
    # (contexto) -> {clave: máscara de filas donde el campo es obligatorio}
    obligatorio_si: object = None
    # (contexto) -> máscara de filas que no participan del control de unicidad
    excluir_unicidad: object = None
    reglas: tuple = ()


@dataclass
class Contexto:
    """Lo que necesitan las reglas cruzadas: datos, columnas reales, catálogo y resultados."""
    esquema: Esquema
    df: pd.DataFrame
    cols: dict
    catalogo: dict
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def tiene(self, *keys):
        return all(k in self.cols for k in keys)

    def columna(self, key):
        return self.cols.get(key, self.esquema.campos[key].etiqueta)

    def serie(self, key):
        return self.df[self.cols[key]] if key in self.cols else pd.Series(None, index=self.df.index, dtype=object)

    def normalizada(self, key):
        return self.serie(key).map(lambda v: _norm(v) if _present(v) else "")

    def paises(self):
        key = "pais" if "pais" in self.cols else "pais_ubicacion"
        return self.serie(key).map(lambda v: normalizar_pais(v) if _present(v) else "")

    def fechas(self, key):
        return self.serie(key).map(a_fecha)


# ---------------------------------------------------------------------------
# Motor
# ---------------------------------------------------------------------------
def _comprobaciones(campo, catalogo):
    """Lista de (función, mensaje) que debe cumplir un valor no vacío del campo."""
    checks = []
    if campo.catalogo:
        permitidos = catalogos.conjunto_normalizado(catalogo.get(campo.catalogo, []))
        if permitidos:
            normalizar = normalizar_pais if campo.catalogo == "paises" else _norm
            checks.append((lambda v, p=permitidos, n=normalizar: n(v) in p, "no permitido"))
    if campo.formato:
        checks.append(FORMATOS[campo.formato])
    return checks


def _primer_fallo(value, checks):
    for funcion, mensaje in checks:
        try:
            if not funcion(value):
                return mensaje
        except (TypeError, ValueError):
            return mensaje
    return None


def _requeridos(ctx):
    required = {}
    for key, campo in ctx.esquema.campos.items():
        if campo.nivel in ("alto", "medio"):
            required[key] = pd.Series(True, index=ctx.df.index)
    if ctx.esquema.obligatorio_si:
        for key, mask in ctx.esquema.obligatorio_si(ctx).items():
            required[key] = mask.astype(bool)
    return required


def _analizar(ctx):
    """Revisa celda a celda: vacío, marcador genérico, formato/catálogo y unicidad.

    Devuelve {clave: (aplicables, correctas)} para el score, y llena errores/avisos."""
    df, required = ctx.df, _requeridos(ctx)
    excluidas = ctx.esquema.excluir_unicidad(ctx) if ctx.esquema.excluir_unicidad else pd.Series(False, index=df.index)
    medicion = {}
    for key, campo in ctx.esquema.campos.items():
        if key not in ctx.cols:
            continue
        col = ctx.cols[key]
        serie = df[col]
        presente = serie.map(_present).astype(bool)
        if campo.nivel == "bajo":
            marcador = pd.Series(False, index=df.index)
        else:
            marcador = serie.map(es_marcador_generico).astype(bool)
        vacio = ~presente | marcador
        obligatorio = required.get(key, pd.Series(False, index=df.index))
        es_error = campo.nivel == "alto"
        destino_vacio = ctx.errors if es_error else ctx.warnings
        nivel = campo.nivel.capitalize()

        for idx in df.index[obligatorio & vacio]:
            if marcador.at[idx]:
                destino_vacio.append(f"Fila {idx}: {col} tiene el marcador genérico '{serie.at[idx]}' "
                                     f"en lugar de un dato (Nivel {nivel})")
            else:
                destino_vacio.append(f"Fila {idx}: {col} es obligatorio (Nivel {nivel})")

        checks = _comprobaciones(campo, ctx.catalogo)
        fallos = pd.Series(None, index=df.index, dtype=object)
        con_dato = presente & ~marcador
        if checks:
            fallos[con_dato] = serie[con_dato].map(lambda v: _primer_fallo(v, checks))
        invalido = fallos.notna()
        destino_invalido = ctx.errors if es_error and campo.estricto else ctx.warnings
        for idx in df.index[invalido]:
            destino_invalido.append(f"Fila {idx}: {col} '{serie.at[idx]}' {fallos.at[idx]}")

        for idx in df.index[presente & serie.map(tiene_mojibake).astype(bool)]:
            ctx.warnings.append(f"Fila {idx}: {col} '{serie.at[idx]}' tiene caracteres mal codificados; "
                                "corrija la codificación en origen")

        duplicado = pd.Series(False, index=df.index)
        if campo.unico:
            candidatos = con_dato & ~excluidas
            normal = serie[candidatos].map(lambda v: _norm(v))
            duplicado[candidatos] = normal.duplicated(keep=False)
            destino = ctx.errors if es_error else ctx.warnings
            for idx in df.index[duplicado]:
                destino.append(f"Fila {idx}: {col} '{serie.at[idx]}' está repetido; debe ser único")

        aplicables = obligatorio | con_dato if campo.nivel != "bajo" else con_dato
        correctas = aplicables & ~vacio & ~invalido & ~duplicado
        medicion[key] = (aplicables, correctas, vacio, obligatorio)
    return medicion


def _umbrales(ctx, medicion):
    for nivel, umbral in UMBRAL_NULOS.items():
        vacias = total = 0
        for key, (_, _, vacio, obligatorio) in medicion.items():
            if ctx.esquema.campos[key].nivel != nivel:
                continue
            mascara = obligatorio if nivel == "medio" else pd.Series(True, index=ctx.df.index)
            total += int(mascara.sum())
            vacias += int((mascara & vacio).sum())
        ratio = vacias / total if total else 0.0
        if ratio > umbral:
            ctx.warnings.append(f"Nivel {nivel.capitalize()}: porcentaje global de nulos {ratio:.1%} "
                                f"supera el máximo permitido de {umbral:.0%}")


def validar(esquema, df, catalogo=None):
    """Aplica las reglas del esquema y devuelve (errores, advertencias)."""
    catalogo = catalogo if catalogo is not None else catalogos.catalogo(esquema.nombre)
    cols = _resolve_columns(df, {k: c.alias for k, c in esquema.campos.items()})
    ctx = Contexto(esquema, df, cols, catalogo)
    faltantes = [k for k, c in esquema.campos.items() if c.exige_columna and k not in cols]
    if faltantes:
        for key in faltantes:
            ctx.errors.append(f"Columna obligatoria ausente para {esquema.nombre}: {esquema.campos[key].etiqueta}")
        return ctx.errors, ctx.warnings
    if df.empty:
        return ctx.errors, ctx.warnings
    medicion = _analizar(ctx)
    for regla in esquema.reglas:
        regla(ctx)
    _umbrales(ctx, medicion)
    return ctx.errors, ctx.warnings


def puntaje(esquema, df, catalogo=None):
    """Score 0-100: cumplimiento por nivel ponderado 40/35/25 (se excluyen los no aplicables)."""
    if df.empty:
        return 0.0
    catalogo = catalogo if catalogo is not None else catalogos.catalogo(esquema.nombre)
    cols = _resolve_columns(df, {k: c.alias for k, c in esquema.campos.items()})
    ctx = Contexto(esquema, df, cols, catalogo)
    medicion = _analizar(ctx)
    total_peso = acumulado = 0.0
    for nivel, peso in PESOS.items():
        aplicables = correctas = 0
        for key, (apl, ok, _, _) in medicion.items():
            if esquema.campos[key].nivel == nivel:
                aplicables += int(apl.sum())
                correctas += int(ok.sum())
        if aplicables:
            total_peso += peso
            acumulado += peso * correctas / aplicables
    return round(100 * acumulado / total_peso, 2) if total_peso else 0.0


# ---------------------------------------------------------------------------
# Reglas cruzadas reutilizables
# ---------------------------------------------------------------------------
def regla_key_id(ctx):
    """CMDB-0008/0071: Internal Object ID y Key mantienen correspondencia 1 a 1."""
    if not ctx.tiene("id", "key"):
        return
    for idx, (oid, key) in enumerate(zip(ctx.serie("id"), ctx.serie("key"))):
        if not (_present(oid) and _present(key)):
            continue
        match = OBJECT_KEY_RE.fullmatch(_text(key))
        numero = pd.to_numeric(oid, errors="coerce")
        if match and not pd.isna(numero) and int(match.group(1)) != int(numero):
            fila = ctx.df.index[idx]
            ctx.errors.append(f"Fila {fila}: {ctx.columna('key')} '{key}' no corresponde a "
                              f"{ctx.columna('id')} '{_text(oid)}' (deben mantener correspondencia 1 a 1)")


def regla_created_updated(ctx):
    """CMDB-0009/0072: Created y Updated válidas, Updated >= Created y ninguna futura."""
    hoy = pd.Timestamp(datetime.now().date())
    creado = ctx.fechas("created") if ctx.tiene("created") else None
    actualizado = ctx.fechas("updated") if ctx.tiene("updated") else None
    for key, fechas in (("created", creado), ("updated", actualizado)):
        if fechas is None:
            continue
        for idx in ctx.df.index[fechas.map(lambda f: f is not None and f > hoy)]:
            ctx.errors.append(f"Fila {idx}: {ctx.columna(key)} es una fecha futura ({fechas.at[idx]:%Y-%m-%d})")
    if creado is not None and actualizado is not None:
        for idx in ctx.df.index:
            c, u = creado.at[idx], actualizado.at[idx]
            if c is not None and u is not None and u < c:
                ctx.errors.append(f"Fila {idx}: {ctx.columna('updated')} ({u:%Y-%m-%d}) es anterior a "
                                  f"{ctx.columna('created')} ({c:%Y-%m-%d})")


_RANGO_NIVEL = {"BAJO": 1, "BAJA": 1, "MEDIO": 2, "MEDIA": 2, "ALTO": 3, "ALTA": 3, "CRITICO": 4, "CRITICA": 4}


def regla_clasificacion_seguridad(ctx):
    """CMDB-0012/0075: coherencia entre C-I-D, datos personales y criticidad."""
    cid = [k for k in ("confidencialidad", "integridad", "disponibilidad") if ctx.tiene(k)]
    criticidad = next((k for k in ("criticidad_si", "criticidad") if ctx.tiene(k)), None)
    rangos = {k: ctx.normalizada(k).map(lambda v: _RANGO_NIVEL.get(v)) for k in cid}
    personales = ctx.normalizada("datos_personales") if ctx.tiene("datos_personales") else None
    nivel_criticidad = ctx.normalizada(criticidad).map(lambda v: _RANGO_NIVEL.get(v)) if criticidad else None
    for idx in ctx.df.index:
        niveles = {k: rangos[k].at[idx] for k in cid}
        niveles = {k: (None if pd.isna(n) else n) for k, n in niveles.items()}
        if personales is not None and personales.at[idx] == "SI" and niveles.get("confidencialidad") == 1:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('confidencialidad')} BAJA no es coherente con "
                                f"{ctx.columna('datos_personales')} = SI")
        maximo = max([n for n in niveles.values() if n], default=None)
        if nivel_criticidad is not None and maximo and maximo >= 3 and nivel_criticidad.at[idx] == 1:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna(criticidad)} '{ctx.serie(criticidad).at[idx]}' no es "
                                "coherente con la clasificación C-I-D (hay un nivel ALTO o CRÍTICO)")


def regla_doc_tributario(doc_key, tipo_key=None):
    """CMDB-0013/0076: formato y dígito verificador según país (NIT, RUT, RUC) y
    correspondencia entre el tipo de documento y el país."""
    def regla(ctx):
        if not ctx.tiene(doc_key):
            return
        paises = ctx.paises()
        tipos = ctx.normalizada(tipo_key) if tipo_key and ctx.tiene(tipo_key) else None
        destino_formato = ctx.errors if ctx.esquema.campos[doc_key].nivel == "alto" else ctx.warnings
        for idx, numero in ctx.serie(doc_key).items():
            if not _present(numero) or es_marcador_generico(numero):
                continue
            tipo = tipos.at[idx] if tipos is not None and tipos.at[idx] else None
            esperado = TIPO_DOC_POR_PAIS.get(paises.at[idx])
            if tipo and esperado and tipo in TIPO_DOC_POR_PAIS.values() and tipo != esperado:
                ctx.warnings.append(f"Fila {idx}: {ctx.columna(tipo_key)} {tipo} no corresponde al país "
                                    f"'{paises.at[idx].title()}' (se esperaba {esperado})")
                continue
            problema = revisar_doc_tributario(numero, pais=paises.at[idx], tipo=tipo)
            if problema:
                clase, detalle = problema
                destino = destino_formato if clase == "formato" else ctx.warnings
                destino.append(f"Fila {idx}: {ctx.columna(doc_key)} '{numero}': {detalle}")
    return regla


def regla_duplicados_por_pais(key, canonizar, severidad, descripcion):
    """CMDB-0014/0068/0077: duplicados del mismo valor normalizado dentro del mismo país."""
    def regla(ctx):
        if not ctx.tiene(key):
            return
        excluidas = (ctx.esquema.excluir_unicidad(ctx) if ctx.esquema.excluir_unicidad
                     else pd.Series(False, index=ctx.df.index))
        valores = ctx.serie(key).map(lambda v: canonizar(v) if _present(v) and not es_marcador_generico(v) else "")
        grupo = pd.DataFrame({"pais": ctx.paises(), "valor": valores})[(valores != "") & ~excluidas]
        destino = ctx.errors if severidad == "error" else ctx.warnings
        for (pais, _), filas in grupo.groupby(["pais", "valor"]).groups.items():
            if len(filas) < 2:
                continue
            for idx in filas:
                otras = ", ".join(str(f) for f in filas if f != idx)
                donde = f" en {pais.title()}" if pais else ""
                destino.append(f"Fila {idx}: {ctx.columna(key)} '{ctx.serie(key).at[idx]}' {descripcion}{donde} "
                               f"(ver también fila {otras})")
    return regla


def _presente(ctx, key):
    return ctx.serie(key).map(lambda v: _present(v) and not es_marcador_generico(v)).astype(bool)


# ---------------------------------------------------------------------------
# ORGANIZACIONES
# ---------------------------------------------------------------------------
_CID = {
    "integridad": Campo(("Integridad",), "bajo", catalogo="cia"),
    "disponibilidad": Campo(("Disponibilidad",), "bajo", catalogo="cia"),
    "confidencialidad": Campo(("Confidencialidad",), "bajo", catalogo="cia"),
    "datos_personales": Campo(("Datos Personales",), "bajo", catalogo="datos_personales"),
}
_IDENTIDAD = {
    "id": Campo(("Internal Object ID", "Object ID", "ID Interno"), "alto", formato="entero", unico=True,
                columna_obligatoria=False),
    "key": Campo(("Key", "Object Key", "Clave"), "alto", formato="key", unico=True),
    "created": Campo(("Created", "Creado", "Fecha Creacion"), "medio", formato="fecha"),
    "updated": Campo(("Updated", "Actualizado", "Fecha Actualizacion"), "medio", formato="fecha"),
}


def _org_excluir(ctx):
    """Las organizaciones marcadas como DUPLICADO no cuentan en los controles de unicidad."""
    return ctx.normalizada("estado") == "DUPLICADO"


def _org_trio_segmentacion(ctx):
    """Presencia, TIER e Importancia Estratégica se informan juntos (1208 de 4443 en el perfilamiento)."""
    keys = [k for k in ("presencia", "tier", "importancia") if ctx.tiene(k)]
    if len(keys) < 2:
        return
    presentes = {k: _presente(ctx, k) for k in keys}
    for idx in ctx.df.index:
        con = [k for k in keys if presentes[k].at[idx]]
        if con and len(con) < len(keys):
            faltan = ", ".join(ctx.columna(k) for k in keys if k not in con)
            ctx.warnings.append(f"Fila {idx}: Presencia, TIER e Importancia Estratégica deben informarse juntos "
                                f"(falta: {faltan})")


def _org_duplicado_sin_original(ctx):
    """Una organización marcada DUPLICADO debería tener otra con el mismo RUT/NIT."""
    if not ctx.tiene("estado", "rut_nit"):
        return
    docs = ctx.serie("rut_nit").map(lambda v: doc_canonico(v) if _present(v) else "")
    marcadas = ctx.normalizada("estado") == "DUPLICADO"
    for idx in ctx.df.index[marcadas & (docs != "")]:
        if (docs[~marcadas] == docs.at[idx]).sum() == 0:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('estado')} es DUPLICADO pero no hay otra organización "
                                f"con {ctx.columna('rut_nit')} '{ctx.serie('rut_nit').at[idx]}'")


ORGANIZACIONES = Esquema(
    nombre="Organizaciones",
    campos={
        **_IDENTIDAD,
        "razon_social": Campo(("Razon Social", "Razón Social"), "alto"),
        "pais": Campo(("Pais", "País"), "alto", catalogo="paises", estricto=False),
        "rut_nit": Campo(("RUT/NIT", "RUT", "NIT", "Documento Tributario"), "alto"),
        "tipo_organizacion": Campo(("Tipo Organizacion", "Tipo de Organizacion"), "alto", catalogo="tipo_organizacion"),
        "estado": Campo(("Estado",), "alto", catalogo="estado"),
        "codigo_organizacion": Campo(("Codigo Organizacion", "Código Organización"), "medio",
                                     formato="entero", unico=True),
        "nombre_fantasia": Campo(("Nombre fantasía", "Nombre Fantasia"), "bajo"),
        "nemotecnico": Campo(("Nemotecnico", "Nemotécnico"), "bajo"),
        "telefono": Campo(("Telefono Principal", "Teléfono Principal", "Telefono"), "bajo", formato="telefono"),
        "enlace": Campo(("Enlace",), "bajo"),
        "nombre_contacto": Campo(("Nombre Contacto",), "bajo"),
        "direccion": Campo(("Direccion", "Dirección"), "bajo"),
        "zip": Campo(("ZIP", "Codigo Postal"), "bajo"),
        "grupo_jira": Campo(("Grupo Jira",), "bajo"),
        "ciudad": Campo(("Ciudad",), "bajo"),
        "presencia": Campo(("Presencia",), "bajo", catalogo="presencia"),
        "tier": Campo(("TIER",), "bajo", catalogo="tier"),
        "importancia": Campo(("Importancia Estratégica", "Importancia Estrategica"), "bajo", catalogo="importancia"),
        "comentario": Campo(("Comentario",), "bajo"),
        "categoria_lider": Campo(("Categoria Lider", "Categoría Líder"), "bajo", catalogo="categoria_lider",
                                 formato="categoria_numerada"),
        "sub_categoria": Campo(("Sub Categoria", "Subcategoria"), "bajo", catalogo="sub_categoria"),
        "segmento": Campo(("Segmento",), "bajo", catalogo="segmento"),
        "segmentacion_2": Campo(("Segmentacion 2", "Segmentación 2"), "bajo"),
        "propietario_2023": Campo(("Propietario 2023",), "bajo"),
        "ejecutivo_2024": Campo(("Ejecutivo 2024",), "bajo"),
        "jefatura": Campo(("Jefatura directa",), "bajo"),
        "lider": Campo(("Lider", "Líder"), "bajo"),
        "descripcion": Campo(("Descripcion", "Descripción"), "bajo"),
        **_CID,
        "criticidad_si": Campo(("Criticidad SI", "Criticidad"), "bajo", catalogo="cia"),
    },
    excluir_unicidad=_org_excluir,
    reglas=(
        regla_key_id,
        regla_created_updated,
        regla_doc_tributario("rut_nit"),
        regla_duplicados_por_pais("rut_nit", doc_canonico, "error",
                                  "está repetido; el RUT/NIT debe ser único por país "
                                  "(o marque el registro como DUPLICADO)"),
        regla_duplicados_por_pais("razon_social", razon_social_canonica, "aviso",
                                  "parece un duplicado por razón social equivalente; revise si es homónimo"),
        _org_trio_segmentacion,
        _org_duplicado_sin_original,
        regla_clasificacion_seguridad,
    ),
)


# ---------------------------------------------------------------------------
# PROVEEDORES
# ---------------------------------------------------------------------------
PROVEEDORES = Esquema(
    nombre="Proveedores",
    campos={
        **_IDENTIDAD,
        "nombre": Campo(("Nombre", "Razon Social", "Nombre Proveedor"), "alto"),
        "pais": Campo(("Pais", "País"), "alto", catalogo="paises", estricto=False),
        "estado": Campo(("Estado",), "alto", catalogo="estado"),
        "tipo_doc": Campo(("Tipo Doc Tributario", "Tipo Documento Tributario"), "alto",
                          catalogo="tipo_doc_tributario", estricto=False),
        "num_doc": Campo(("Num Doc Tributario", "Numero Documento Tributario", "Número Doc Tributario"), "alto"),
        "correo": Campo(("Correo Comercial",), "medio", formato="email"),
        "nombre_contacto": Campo(("Nombre Contacto Comercial",), "medio", formato="sin_url"),
        "telefono": Campo(("Telefono Comercial", "Teléfono Comercial"), "medio", formato="telefono"),
        "criticidad_si": Campo(("Criticidad SI", "Criticidad"), "medio", catalogo="cia"),
        "area": Campo(("Area", "Área"), "bajo", catalogo="areas"),
        "aplicacion": Campo(("Aplicacion Relacionada", "Aplicación Relacionada", "Producto asociado"), "bajo",
                            catalogo="aplicaciones"),
        "descripcion": Campo(("Descripcion", "Descripción"), "bajo"),
        **_CID,
        "se_renovara": Campo(("Se renovara", "Se renovará"), "bajo", catalogo="se_renovara"),
    },
    reglas=(
        regla_key_id,
        regla_created_updated,
        regla_doc_tributario("num_doc", "tipo_doc"),
        regla_duplicados_por_pais("num_doc", doc_canonico, "error", "está repetido para otro proveedor"),
        regla_duplicados_por_pais("nombre", razon_social_canonica, "aviso",
                                  "parece un duplicado por razón social equivalente; revise si es homónimo"),
        regla_clasificacion_seguridad,
    ),
)


# ---------------------------------------------------------------------------
# CONTRATOS
# ---------------------------------------------------------------------------
_ESTADOS_VIGENTES = {"VIGENTE", "ACTIVO"}


def _contratos_obligatorios(ctx):
    """La fecha límite de renovación solo se exige si el contrato se renueva."""
    renueva = pd.Series(False, index=ctx.df.index)
    for key in ("renovacion_automatica", "se_renovara"):
        if ctx.tiene(key):
            renueva |= ctx.normalizada(key) == "SI"
    return {"fecha_limite_renovacion": renueva}


def _contratos_fechas(ctx):
    """Fecha límite de renovación <= vencimiento; Días Restantes coherente; estado vs. vencimiento."""
    hoy = pd.Timestamp(datetime.now().date())
    vence = ctx.fechas("fecha_vencimiento")
    limite = ctx.fechas("fecha_limite_renovacion") if ctx.tiene("fecha_limite_renovacion") else None
    estado = ctx.normalizada("estado")
    dias = None
    if ctx.tiene("dias_restantes"):
        dias = ctx.serie("dias_restantes").map(lambda v: pd.to_numeric(v, errors="coerce"))
    for idx in ctx.df.index:
        v = vence.at[idx]
        if v is None:
            continue
        if limite is not None and limite.at[idx] is not None and limite.at[idx] > v:
            ctx.errors.append(f"Fila {idx}: {ctx.columna('fecha_limite_renovacion')} ({limite.at[idx]:%Y-%m-%d}) "
                              f"es posterior a {ctx.columna('fecha_vencimiento')} ({v:%Y-%m-%d})")
        if dias is not None and not pd.isna(dias.at[idx]) and abs(dias.at[idx] - (v - hoy).days) > 1:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('dias_restantes')} ({dias.at[idx]:g}) no coincide con "
                                f"cálculo ({(v - hoy).days})")
        if v < hoy and estado.at[idx] in _ESTADOS_VIGENTES:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('estado')} '{ctx.serie('estado').at[idx]}' pero el contrato "
                                f"venció el {v:%Y-%m-%d}")
        elif v >= hoy and estado.at[idx] == "VENCIDO":
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('estado')} VENCIDO pero {ctx.columna('fecha_vencimiento')} "
                                f"es {v:%Y-%m-%d}")


CONTRATOS = Esquema(
    nombre="Contratos",
    campos={
        **_IDENTIDAD,
        "nombre": Campo(("Nombre", "Nombre Contrato"), "alto"),
        "numero_contrato": Campo(("Numero del Contrato", "Número del Contrato", "Numero Contrato"), "alto",
                                 unico=True),
        "tipo_contrato": Campo(("Tipo de Contrato", "Tipo Contrato"), "alto", catalogo="tipo_contrato"),
        "proveedor": Campo(("Proveedor Asociado", "Proveedor"), "alto", catalogo="proveedores"),
        "estado": Campo(("Estado",), "alto", catalogo="estado"),
        "fecha_vencimiento": Campo(("Fecha Vencimiento", "Fecha de Vencimiento"), "alto", formato="fecha"),
        "responsable": Campo(("Responsable",), "alto", catalogo="responsables"),
        "pais": Campo(("Pais", "País"), "medio", catalogo="paises"),
        "descripcion": Campo(("Descripcion (Alcance del Contrato)", "Descripcion", "Alcance del Contrato"), "medio"),
        "criticidad_contrato": Campo(("Criticidad Contrato",), "medio", catalogo="criticidad_contrato"),
        "fecha_limite_renovacion": Campo(("Fecha Limite Renovacion", "Fecha Límite Renovación"), "medio",
                                         formato="fecha"),
        "gerencia": Campo(("Gerencia",), "medio", catalogo="gerencias"),
        "area": Campo(("Area", "Área"), "medio", catalogo="areas"),
        "personas_notificar": Campo(("Personas a Notificar",), "medio"),
        "organizacion": Campo(("Organizacion", "Organización"), "medio", catalogo="organizaciones"),
        "renovacion_automatica": Campo(("Renovacion Automatica", "Renovación Automática"), "medio", catalogo="si_no"),
        "enlace": Campo(("Enlace Contrato", "Enlace del Contrato"), "medio", formato="url"),
        "correo": Campo(("Correo",), "medio", formato="email"),
        "fecha_actual": Campo(("Fecha Actual",), "bajo", formato="fecha"),
        "dias_restantes": Campo(("Dias Restantes", "Días Restantes"), "bajo"),
        "producto": Campo(("Producto Asociado",), "bajo", catalogo="productos"),
        **_CID,
        "criticidad_si": Campo(("Criticidad SI",), "bajo", catalogo="cia"),
        "se_renovara": Campo(("Se renovara", "Se renovará"), "bajo", catalogo="si_no"),
        "gerencia_2026": Campo(("Gerencia 2026",), "bajo", catalogo="gerencias"),
        "area_2026": Campo(("Area 2026", "Área 2026"), "bajo", catalogo="areas"),
        "responsable_2026": Campo(("Responsable 2026",), "bajo", catalogo="responsables"),
    },
    obligatorio_si=_contratos_obligatorios,
    reglas=(regla_key_id, regla_created_updated, _contratos_fechas, regla_clasificacion_seguridad),
)


# ---------------------------------------------------------------------------
# TELECOMUNICACIONES
# ---------------------------------------------------------------------------
DIAS_MAX_REVISION = 365


def _telco_obligatorios(ctx):
    """La ubicación en rack solo se exige a los equipos que están en un DataCenter."""
    if not ctx.tiene("datacenter"):
        return {}
    return {"ubicacion_rack": _presente(ctx, "datacenter")}


def _telco_ciclo_de_vida(ctx):
    """EOS/EOL vencido en equipos activos, coherencia con obsolescencia y vigencia de la revisión."""
    hoy = pd.Timestamp(datetime.now().date())
    estado = ctx.normalizada("estado")
    if ctx.tiene("eos_eol"):
        eol = ctx.fechas("eos_eol")
        obsoleto = ctx.normalizada("obsolescencia") if ctx.tiene("obsolescencia") else None
        for idx in ctx.df.index:
            f = eol.at[idx]
            if f is None or f >= hoy:
                continue
            if estado.at[idx] == "ACTIVO":
                ctx.warnings.append(f"Fila {idx}: equipo ACTIVO con {ctx.columna('eos_eol')} vencido ({f:%Y-%m-%d}); "
                                    "planifique su reemplazo o registre la excepción")
            if obsoleto is not None and obsoleto.at[idx] in {"NO", "BAJO", "BAJA"}:
                valor = ctx.serie('obsolescencia').at[idx]
                ctx.warnings.append(f"Fila {idx}: {ctx.columna('obsolescencia')} '{valor}' "
                                    f"no es coherente con {ctx.columna('eos_eol')} vencido ({f:%Y-%m-%d})")
    if ctx.tiene("fecha_revision"):
        revision = ctx.fechas("fecha_revision")
        for idx in ctx.df.index:
            f = revision.at[idx]
            if f is None:
                continue
            if f > hoy:
                ctx.errors.append(f"Fila {idx}: {ctx.columna('fecha_revision')} es una fecha futura ({f:%Y-%m-%d})")
            elif (hoy - f).days > DIAS_MAX_REVISION and estado.at[idx] == "ACTIVO":
                ctx.warnings.append(f"Fila {idx}: {ctx.columna('fecha_revision')} ({f:%Y-%m-%d}) tiene más de "
                                    f"{DIAS_MAX_REVISION} días; el activo debe revisarse")


TELECOMUNICACIONES = Esquema(
    nombre="Telecomunicaciones",
    campos={
        **_IDENTIDAD,
        "nombre_activo": Campo(("Nombre Activo", "Nombre del Activo", "Hostname"), "alto", unico=True),
        "estado": Campo(("Estado",), "alto", catalogo="estado"),
        "tipo": Campo(("Tipo", "Tipo de Equipo"), "alto", catalogo="tipos"),
        "fabricante": Campo(("Fabricante", "Marca"), "alto", catalogo="fabricantes"),
        "modelo": Campo(("Modelo",), "alto", catalogo="modelos"),
        "serial": Campo(("Serial", "Número de Serie", "Numero de Serie"), "alto", unico=True),
        "ambiente": Campo(("Ambiente", "Entorno"), "alto", catalogo="ambiente"),
        "nombre_activo_cmdb": Campo(("Nombre Activo CMDB", "Nombre CMDB"), "medio", unico=True),
        "fecha_revision": Campo(("Fecha Revision", "Fecha Revisión"), "medio", formato="fecha"),
        "datacenter": Campo(("DataCenter", "Data Center"), "medio", catalogo="datacenters"),
        "tipo_ubicacion": Campo(("Tipo de Ubicacion", "Tipo de Ubicación", "Tipo Ubicacion"), "medio",
                                catalogo="tipos_ubicacion"),
        "ubicacion_rack": Campo(("Ubicacion Rack", "Ubicación Rack", "Rack"), "medio"),
        "version_software": Campo(("Version Software", "Versión Software", "Firmware"), "medio"),
        "custodio": Campo(("Custodio",), "medio", catalogo="custodios"),
        "lider": Campo(("Lider Responsable", "Líder Responsable"), "medio"),
        "eos_eol": Campo(("EOS / EOL", "EOS/EOL", "Fecha EOL", "Fecha EOS"), "medio", formato="fecha"),
        "empresa": Campo(("Empresa", "Empresa Propietaria"), "medio", catalogo="empresas"),
        "ip_gestion": Campo(("IP Gestion", "IP Gestión", "IP de Gestion"), "medio", formato="ip", unico=True),
        "confidencialidad": Campo(("Confidencialidad",), "medio", catalogo="cia"),
        "integridad": Campo(("Integridad",), "medio", catalogo="cia"),
        "disponibilidad": Campo(("Disponibilidad",), "medio", catalogo="cia"),
        "criticidad": Campo(("Criticidad", "Criticidad SI"), "medio", catalogo="cia"),
        "pais_ubicacion": Campo(("Pais Ubicacion Fisica", "País Ubicación Física", "Pais", "País"), "medio",
                                catalogo="paises"),
        "cargo": Campo(("Cargo",), "bajo"),
        "datos_personales": Campo(("Datos Personales",), "bajo", catalogo="datos_personales"),
        "obsolescencia": Campo(("Obsolescencia Tecnologica", "Obsolescencia Tecnológica", "Obsolescencia"), "bajo",
                               catalogo="obsolescencia"),
        "novedad": Campo(("Novedad/Comentario", "Novedad", "Comentario"), "bajo"),
        "tickets": Campo(("Tickets relacionados", "Tickets"), "bajo", formato="tickets"),
    },
    obligatorio_si=_telco_obligatorios,
    reglas=(regla_key_id, regla_created_updated, _telco_ciclo_de_vida, regla_clasificacion_seguridad),
)


# ---------------------------------------------------------------------------
# SEGURIDAD INFORMÁTICA
# ---------------------------------------------------------------------------
# Ambientes sin equipo propio (no se exige modelo, IP ni ubicación física) y
# ambientes sin hardware dedicado (no se exige serial).
_AMBIENTES_SIN_HARDWARE = {"SAAS"}
_AMBIENTES_VIRTUALES = {"SAAS", "SERVIDORES VIRTUALES"}
_ESTADOS_ACTIVOS_SEG = {"ACTIVO"}


def _fecha_eos(value):
    """EoS es texto libre en Jira: acepta fechas y años sueltos (2027 = fin de ese año)."""
    texto = _text(value)
    if re.fullmatch(r"(19|20)\d{2}", texto):
        return pd.Timestamp(int(texto), 12, 31)
    return a_fecha(value)


def _seg_obligatorios(ctx):
    """SaaS no tiene equipo ni red propia; los servidores virtuales no tienen serial físico."""
    ambiente = ctx.normalizada("ambiente")
    fisico = ~ambiente.isin(_AMBIENTES_VIRTUALES)
    con_red = ~ambiente.isin(_AMBIENTES_SIN_HARDWARE)
    return {"serial": fisico, "modelo": con_red, "ip": con_red, "ubicacion": con_red}


def _seg_unicos_activos(ctx):
    """IP, MAC y serial no se repiten entre activos ACTIVOS (los dados de baja liberan el valor)."""
    activos = ctx.normalizada("estado").isin(_ESTADOS_ACTIVOS_SEG)
    for key in ("ip", "mac", "serial"):
        if not ctx.tiene(key):
            continue
        if key == "mac":
            valores = ctx.serie(key).map(lambda v: re.sub(r"[^0-9A-Z]", "", _norm(v)))
        else:
            valores = ctx.normalizada(key)
        grupo = valores[activos & _presente(ctx, key)]
        for _, filas in grupo.groupby(grupo).groups.items():
            if len(filas) < 2:
                continue
            for idx in filas:
                otras = ", ".join(str(f) for f in filas if f != idx)
                ctx.warnings.append(f"Fila {idx}: {ctx.columna(key)} '{ctx.serie(key).at[idx]}' está repetido en "
                                    f"otro activo ACTIVO (ver también fila {otras})")


def _seg_ip_en_subred(ctx):
    """La IP debe pertenecer a la subred declarada."""
    if not ctx.tiene("ip", "subred"):
        return
    for idx in ctx.df.index:
        red = a_subred(ctx.serie("subred").at[idx])
        ip = _text(ctx.serie("ip").at[idx])
        if red is None or not es_ip(ip):
            continue
        direccion = ipaddress.ip_address(ip)
        if direccion.version != red.version or direccion not in red:
            ctx.warnings.append(f"Fila {idx}: {ctx.columna('ip')} '{ip}' no pertenece a "
                                f"{ctx.columna('subred')} '{red}'")


def _seg_ciclo_de_vida(ctx):
    """EoS vencido en activos vigentes, revisión vencida y monitoreo de activos críticos."""
    hoy = pd.Timestamp(datetime.now().date())
    activo = ctx.normalizada("estado").isin(_ESTADOS_ACTIVOS_SEG)
    eos = None
    if ctx.tiene("eos"):
        eos = pd.Series(None, index=ctx.df.index, dtype=object)
        for idx, valor in ctx.serie("eos").items():
            if not _present(valor) or es_marcador_generico(valor):
                continue
            eos.at[idx] = _fecha_eos(valor)
            if eos.at[idx] is None:
                ctx.warnings.append(f"Fila {idx}: {ctx.columna('eos')} '{valor}' no es una fecha ni un año válido")
            elif eos.at[idx] < hoy and activo.at[idx]:
                ctx.warnings.append(f"Fila {idx}: activo ACTIVO con {ctx.columna('eos')} vencido "
                                    f"({eos.at[idx]:%Y-%m-%d}); sin soporte del fabricante no recibe parches "
                                    "de seguridad: planifique su reemplazo o registre la excepción")
    if ctx.tiene("proxima_revision"):
        revision = ctx.fechas("proxima_revision")
        for idx in ctx.df.index[activo]:
            f = revision.at[idx]
            if f is not None and f < hoy:
                ctx.warnings.append(f"Fila {idx}: {ctx.columna('proxima_revision')} ({f:%Y-%m-%d}) ya pasó; "
                                    "registre la revisión y programe la siguiente")
    if ctx.tiene("solarwinds", "criticidad_si"):
        monitoreo = ctx.normalizada("solarwinds")
        criticidad = ctx.normalizada("criticidad_si")
        saas = ctx.normalizada("ambiente").isin(_AMBIENTES_SIN_HARDWARE)
        for idx in ctx.df.index[activo & (monitoreo == "NO") & ~saas]:
            if _RANGO_NIVEL.get(criticidad.at[idx], 0) >= 3:
                ctx.warnings.append(f"Fila {idx}: activo con {ctx.columna('criticidad_si')} "
                                    f"'{ctx.serie('criticidad_si').at[idx]}' sin {ctx.columna('solarwinds')}; "
                                    "los activos críticos deben estar monitoreados")


SEGURIDAD_INFORMATICA = Esquema(
    nombre="Seguridad Informática",
    campos={
        **_IDENTIDAD,
        "nombre": Campo(("Nombre", "Nombre del Objeto", "Nombre Activo"), "alto", unico=True),
        "estado": Campo(("Estado (Activo/inactivo)", "Estado (Activo/Inactivo)", "Estado"), "alto",
                        catalogo="estado"),
        "tipo": Campo(("Tipo", "Tipo de Activo"), "alto", catalogo="tipos"),
        "ambiente": Campo(("Ambiente", "Entorno"), "alto", catalogo="ambiente"),
        "fabricante": Campo(("Fabricante", "Marca"), "alto", catalogo="fabricantes"),
        "empresa": Campo(("Empresa",), "medio", catalogo="empresas"),
        "lider": Campo(("Lider Responsable TI", "Líder Responsable TI", "Lider Responsable"), "medio",
                       catalogo="colaboradores"),
        "custodio": Campo(("Responsable (Custodio)", "Responsable Custodio", "Custodio"), "medio",
                          catalogo="colaboradores"),
        "modelo": Campo(("Modelo",), "medio", catalogo="modelos"),
        "serial": Campo(("Serial", "Número de Serie", "Numero de Serie"), "medio"),
        "version_so": Campo(("version - SO", "Versión - SO", "Version SO", "Versión SO"), "medio"),
        "ip": Campo(("IP", "Direccion IP", "Dirección IP"), "medio", formato="ip"),
        "ubicacion": Campo(("Ubicación", "Ubicacion"), "medio"),
        "firmware": Campo(("Firmware Actual Marca / Release", "Firmware Actual", "Firmware"), "medio"),
        "eos": Campo(("EoS", "End of Support"), "medio"),
        "proxima_revision": Campo(("Fecha de próxima revisión", "Fecha de proxima revision",
                                   "Fecha Proxima Revision"), "medio", formato="fecha"),
        "proveedor": Campo(("Proveedor",), "medio", catalogo="proveedores"),
        "confidencialidad": Campo(("Confidencialidad",), "medio", catalogo="cia"),
        "integridad": Campo(("Integridad",), "medio", catalogo="cia"),
        "disponibilidad": Campo(("Disponibilidad",), "medio", catalogo="cia"),
        "datos_personales": Campo(("Datos Personales",), "medio", catalogo="datos_personales"),
        "criticidad_si": Campo(("Criticidad SI", "Criticidad"), "medio", catalogo="cia"),
        "pais": Campo(("Pais responsable", "País responsable", "Pais", "País"), "medio", catalogo="paises"),
        "solarwinds": Campo(("Solarwinds Monitoreo", "Monitoreo Solarwinds"), "medio", catalogo="si_no"),
        "descripcion": Campo(("Descripcion", "Descripción"), "bajo"),
        "mac": Campo(("MAC", "Direccion MAC", "Dirección MAC"), "bajo", formato="mac"),
        "subred": Campo(("Subred", "Segmento de Red"), "bajo", formato="subred"),
        "antiguedad": Campo(("Antigüedad", "Antiguedad"), "bajo", catalogo="antiguedad"),
        "roll": Campo(("Roll", "Rol"), "bajo", catalogo="roles"),
        "version_cambios": Campo(("Versión control de cambios", "Version control de cambios"), "bajo"),
        "licencia": Campo(("Licencia Asociada",), "bajo"),
        "certificado": Campo(("Certificado asociado",), "bajo"),
        "tickets": Campo(("Tickets asociados", "Tickets relacionados", "Tickets"), "bajo", formato="tickets"),
    },
    obligatorio_si=_seg_obligatorios,
    reglas=(regla_key_id, regla_created_updated, _seg_unicos_activos, _seg_ip_en_subred, _seg_ciclo_de_vida,
            regla_clasificacion_seguridad),
)


ESQUEMAS = {e.nombre: e for e in (ORGANIZACIONES, PROVEEDORES, CONTRATOS, TELECOMUNICACIONES,
                                       SEGURIDAD_INFORMATICA)}
