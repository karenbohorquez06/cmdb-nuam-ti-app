"""Pruebas de la lógica de negocio: carga, tipos, comparación y diferencias.

Ejecutar:  python tests/test_nucleo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd  # noqa: E402

import data_cleaning as dc  # noqa: E402
import data_loader as dl  # noqa: E402
import diffing  # noqa: E402
import schema_mapper as sm  # noqa: E402
import catalogos  # noqa: E402
import validators as v  # noqa: E402
from comparator import CompareOptions, compare_dataframes, compare_positional  # noqa: E402
from tests import fixtures  # noqa: E402


def test_carga_csv_detecta_separador_y_codificacion():
    df, avisos = dl.load_table("archivo1.csv", fixtures.CSV_A)
    assert list(df.columns)[:2] == ["ID", "Nombre"]
    assert len(df) == 5
    assert "Perú" in df["Pais"].tolist(), "debe respetar las tildes de un archivo Windows-1252"
    detalle = " ".join(a["detalle"] for a in avisos)
    assert "punto y coma" in detalle and "Windows-1252" in detalle
    # El índice es el número de fila real del archivo, para que los mensajes coincidan.
    assert df.index.tolist() == [2, 3, 4, 5, 6]


def test_carga_excel_avisa_de_celdas_combinadas_y_ocultas():
    libro = fixtures.excel_multihoja()
    hojas = dl.get_sheet_info("multi.xlsx", libro)
    assert [h["nombre"] for h in hojas] == ["Portada", "Datos", "Oculta"]
    assert hojas[2]["visible"] is False

    df, avisos = dl.load_table("multi.xlsx", libro, sheet="Datos", header_row=2)
    titulos = {a["titulo"] for a in avisos}
    assert "Celdas combinadas" in titulos
    assert "Columnas ocultas o colapsadas" in titulos
    assert "Filas ocultas, filtradas o colapsadas" in titulos
    assert df["Serial"].tolist() == ["00123", "00124"], "el cero a la izquierda debe conservarse"

    # Al excluir lo oculto, desaparecen la columna C y la fila 4.
    df2, _ = dl.load_table("multi.xlsx", libro, sheet="Datos", header_row=2,
                           skip_hidden_rows=True, skip_hidden_cols=True)
    assert "Costo" not in df2.columns and len(df2) == 1


def test_errores_en_lenguaje_natural():
    casos = [("informe.pdf", b"x", "formato no soportado"),
             ("libro.xlsx", b"no es un zip", "no es un libro de Excel"),
             ("vacio.csv", b"", "está vacío"),
             ("roto.csv", b"a,b\n1,2\n1,2,3,4\n", "columnas")]
    for nombre, datos, esperado in casos:
        try:
            dl.load_table(nombre, datos)
            raise AssertionError(f"{nombre} debería fallar")
        except dl.FileLoadError as exc:
            assert esperado in exc.message, f"{nombre}: {exc.message}"
            assert exc.suggestion, "todo error debe traer una sugerencia para el usuario"


def test_tipos_sin_perdida_de_formato():
    df, _ = dl.load_table("archivo1.csv", fixtures.CSV_A)
    esquema = sm.infer_schema(dc.clean_data(df))
    tipos = dict(zip(esquema["Columna"], esquema["Tipo detectado"]))
    assert tipos["ID"] == sm.IDENTIFICADOR
    assert tipos["Responsable / Correo"] == sm.EMAIL
    assert tipos["Cantidad Total"] == sm.DECIMAL
    assert tipos["Fecha Compra"] == sm.FECHA


def test_separador_decimal_por_columna():
    casos = {
        "coma": (["100,50", "100,505", "200", "7"], [100.5, 100.505, 200.0, 7.0]),
        "punto": (["1,234.56", "9.99", "1,000.00", "12"], [1234.56, 9.99, 1000.0, 12.0]),
        "mixto_eu": (["1.234,56", "2.000", "15,5", "0,75"], [1234.56, 2000.0, 15.5, 0.75]),
        "miles_coma": (["1,000", "2,500", "3,750", "10"], [1000.0, 2500.0, 3750.0, 10.0]),
        "miles_punto": (["1.000", "2.500", "3.750", "10"], [1000.0, 2500.0, 3750.0, 10.0]),
    }
    for nombre, (valores, esperado) in casos.items():
        estilo = sm.column_decimal_style(pd.Series(valores))
        assert [sm.parse_number(x, estilo) for x in valores] == esperado, nombre


def test_el_estilo_decimal_se_deduce_con_ambos_archivos():
    # "100,505" es ambiguo por sí solo; junto a "100,50" queda claro que la coma es decimal.
    a = pd.DataFrame({"Cantidad": ["100,50", "200", "300"]})
    b = pd.DataFrame({"Cantidad": ["100,505", "200", "50"]})
    esquema = {"Cantidad": sm.DECIMAL}
    estilos = sm.decimal_styles(esquema, a, b)
    assert estilos["Cantidad"] == sm.ESTILO_COMA_DECIMAL
    assert sm.apply_schema(b, esquema, estilos)[0]["Cantidad"].tolist() == [100.505, 200.0, 50.0]


def _preparar(datos, nombre, esquema=None, estilos=None):
    df, _ = dl.load_table(nombre, datos)
    limpio = dc.clean_data(df)
    if esquema is None:
        info = sm.infer_schema(limpio)
        esquema = dict(zip(info["Columna"], info["Tipo de dato"]))
    return sm.apply_schema(limpio, esquema, estilos)[0], esquema


def _ambos_archivos():
    a_limpio = dc.clean_data(dl.load_table("a.csv", fixtures.CSV_A)[0])
    b_limpio = dc.clean_data(dl.load_table("b.csv", fixtures.CSV_B)[0])
    info = sm.infer_schema(a_limpio, b_limpio)
    esquema = dict(zip(info["Columna"], info["Tipo de dato"]))
    estilos = sm.decimal_styles(esquema, a_limpio, b_limpio)
    return (sm.apply_schema(a_limpio, esquema, estilos)[0],
            sm.apply_schema(b_limpio, esquema, estilos)[0])


COLUMNAS = ["Nombre", "Responsable / Correo", "Cantidad Total", "Fecha Compra", "Pais", "Auditoria"]


def test_duplicados_se_emparejan_uno_a_uno_sin_descartar():
    a, b = _ambos_archivos()
    opciones = CompareOptions(excluded=["Auditoria"])
    r = compare_dataframes(a, b, ["ID"], COLUMNAS, opciones)
    # L-1 aparece 3 veces en A y 2 en B: se cruzan 1ª-1ª y 2ª-2ª, y la 3ª queda como baja.
    assert len(r.added) == 1 and len(r.removed) == 2
    assert len(r.changed) == 2 and len(r.unchanged) == 1
    assert len(r.added) + len(r.removed) + len(r.changed) + len(r.unchanged) == r.total_keys
    assert r.huerfanos_a == 1 and r.huerfanos_b == 0
    assert r.frecuencias.iloc[0]["Veces en Archivo 1"] == 3
    assert r.frecuencias.iloc[0]["Veces en Archivo 2"] == 2
    # Ninguna fila del archivo original desaparece del resultado.
    assert len(r.consolidated) == r.total_keys


def test_tipos_de_diferencia_y_tolerancias():
    a, b = _ambos_archivos()
    estricto = CompareOptions(excluded=["Auditoria"], ignore_spaces=False)
    tipos = set(compare_dataframes(a, b, ["ID"], COLUMNAS, estricto).details["Tipo de diferencia"])
    assert {diffing.TILDES, diffing.MAYUSCULAS, diffing.NUM_DISTINTO} <= tipos

    tolerante = CompareOptions(excluded=["Auditoria"], ignore_case=True, ignore_accents=True,
                               ignore_spaces=True, numeric_tolerance=0.01, date_tolerance=True)
    r = compare_dataframes(a, b, ["ID"], COLUMNAS, tolerante)
    assert r.details.empty, "con las tolerancias activas no debe quedar ninguna diferencia"
    assert len(r.unchanged) == 3


def test_inclusion_del_archivo_1_en_el_2():
    a, b = _ambos_archivos()
    parcial = compare_dataframes(a, b, ["ID"], COLUMNAS, CompareOptions(excluded=["Auditoria"]))
    assert parcial.inclusion["contenido"] is False
    assert parcial.inclusion["faltantes"] == 2

    total = compare_dataframes(a, pd.concat([a, b], ignore_index=True), ["ID"], COLUMNAS,
                               CompareOptions(excluded=["Auditoria"]))
    assert total.inclusion["contenido"] is True
    assert total.inclusion["cobertura_exacta"] == 100.0
    assert len(total.removed) == 0


def test_columnas_volatiles_excluidas():
    a, b = _ambos_archivos()
    sin_excluir = compare_dataframes(a, b, ["ID"], COLUMNAS, CompareOptions())
    con_excluir = compare_dataframes(a, b, ["ID"], COLUMNAS, CompareOptions(excluded=["Auditoria"]))
    assert "Auditoria" in sin_excluir.cols and "Auditoria" not in con_excluir.cols
    assert len(sin_excluir.unchanged) < len(con_excluir.unchanged)


def test_cruce_posicional():
    a = pd.DataFrame({"ID": ["1", "2", "3", "4"], "V": ["a", "b", "c", "d"]})
    b = pd.DataFrame({"ID": ["1", "9", "2", "3"], "V": ["a", "z", "b", "C"]})
    pos = compare_positional(a, b, ["ID", "V"], CompareOptions())
    assert pos.mismo_orden is False
    assert (pos.iguales, pos.desplazadas, pos.distintas) == (1, 1, 1)
    assert (pos.solo_en_a, pos.solo_en_b) == (1, 1)
    assert set(pos.detalle["Tipo"]) == {"Solo en Archivo 1", "Solo en Archivo 2", "Desplazada",
                                        "Contenido distinto en la misma posición"}

    igual = compare_positional(a, a.copy(), ["ID", "V"], CompareOptions())
    assert igual.mismo_orden is True and igual.iguales == 4


def test_clasificacion_y_resaltado_por_caracter():
    casos = [
        (("Hola", "hola"), diffing.MAYUSCULAS),
        (("Camión", "Camion"), diffing.TILDES),
        (("a  b", "a b"), diffing.ESPACIOS),
        (("2024-01-15", "15/01/2024"), diffing.FORMATO_FECHA),
        (("100.00", "100.005"), diffing.NUM_TOLERANCIA),
        (("Servidor A", "Servidor B"), diffing.TEXTO_DISTINTO),
        (("dato", None), diffing.FALTANTE),
    ]
    for (x, y), esperado in casos:
        tipo, _ = diffing.classify_difference(x, y, numeric_tolerance=0.01)
        assert tipo == esperado, f"{x!r} vs {y!r} -> {tipo}"

    izquierda, derecha = diffing.char_diff_html("Camión rojo", "Camion Rojo")
    assert 'class="diff-del"' in izquierda and 'class="diff-ins"' in derecha
    assert "&lt;" not in "Camión rojo"  # el escapado solo aplica a contenido peligroso
    assert diffing.char_diff_html("<b>", "x")[0].startswith('<span class="diff-del">&lt;b&gt;')

    assert diffing.jaro_winkler("Servidor A", "Servidor B") > 0.9
    assert 0 < diffing.levenshtein_ratio("Servidor A", "Servidor B") < 1


def test_limpieza_respeta_correos_codigos_y_vacios():
    df = pd.DataFrame({"ID": ["  007 "], "Correo": [" Juan.Perez+ti@Empresa.COM "],
                       "Nombre": ["  josé   pérez  "], "Vacio": ["   "]})
    esquema = {"ID": sm.IDENTIFICADOR, "Correo": sm.EMAIL, "Nombre": sm.TEXTO, "Vacio": sm.TEXTO}
    tipado = sm.apply_schema(dc.clean_data(df), esquema)[0]
    limpio = dc.normalize_text_data(tipado, esquema)
    assert limpio["ID"].iloc[0] == "007", "un identificador no pierde el cero a la izquierda"
    assert limpio["Correo"].iloc[0] == "Juan.Perez+ti@empresa.com", "el correo conserva su formato"
    assert limpio["Nombre"].iloc[0] == "Jose Perez", "la limpieza de texto normaliza tildes"
    assert pd.isna(limpio["Vacio"].iloc[0]), "una celda en blanco no se convierte en el texto 'nan'"


def test_validador_infraestructura_reconoce_la_columna_modelo():
    """Regresión: un mapeo mal escrito hacía que el validador abortara sin revisar nada."""
    df = fixtures.marco_infraestructura()
    errores, _ = v.validate_infraestructura(df)
    assert not any("ausente" in e for e in errores), errores
    faltante = df.drop(columns=["Modelo"])
    errores2, _ = v.validate_infraestructura(faltante)
    assert any("Modelo" in e and "ausente" in e for e in errores2)


def test_catalogo_vacio_no_genera_advertencias_falsas():
    """Una lista vacía en catalogos.py significa «no validar ese campo»."""
    df = pd.DataFrame([{"Producto asociado": "App que no está en ninguna lista",
                        "Responsable / Correo": "quien.sea@empresa.com",
                        "Activo Asociado": "Otro activo",
                        "Responsable TI": "otro@empresa.com"}])
    for esquema in ["Licencias TI", "Dominios", "Certificados"]:
        errores, avisos = v.run_validation(esquema, df, {})
        assert not any("no existe" in m for m in errores + avisos), f"{esquema}: {avisos}"


def test_catalogo_cargado_si_valida():
    df = pd.DataFrame([{"Producto asociado": "App desconocida",
                        "Responsable / Correo": "quien.sea@empresa.com"}])
    catalogo = {"aplicaciones": ["SAP ERP"], "responsables": ["ana@empresa.com"], "paises": []}
    _, avisos = v.run_validation("Licencias TI", df, catalogo)
    assert any("no existe en aplicaciones" in m for m in avisos)
    assert any("no existe en usuarios" in m for m in avisos)


def test_los_valores_permitidos_vienen_del_catalogo():
    # Los esquemas nuevos comparan en mayúsculas contra el catálogo.
    assert v.CUENTAS_ENUMS["estado"] == catalogos.conjunto("Cuentas", "estado")
    assert v.INFRA_ENUMS["ambiente"] == catalogos.conjunto("Infraestructura", "ambiente")
    assert v.USUARIO_ENUMS["tipo_identificacion"] == catalogos.conjunto("Usuario", "tipo_identificacion")
    assert "CHILE" in v.CUENTAS_COUNTRIES
    # Todos los esquemas de la app tienen entrada en el catálogo.
    for esquema in list(v.VALIDADORES) + ["General"]:
        assert esquema in catalogos.CATALOGOS, esquema


def test_contrato_de_los_validadores():
    import re
    df = fixtures.marco_infraestructura()
    for esquema in [e for e in v.VALIDADORES]:
        resultado = v.run_validation(esquema, df)
        assert isinstance(resultado, tuple) and len(resultado) == 2, esquema
        errores, avisos = resultado
        assert isinstance(errores, list) and isinstance(avisos, list), esquema
        for mensaje in errores + avisos:
            assert re.match(r"^(Fila \S+?:|Columna |Nivel )", mensaje), f"{esquema}: {mensaje}"
    assert v.run_validation("General", df) == ([], [])


def test_infraestructura_acepta_fechas_ya_tipadas():
    """Regresión: una columna tipada como Fecha llegaba como '2025-01-31 00:00:00' y se rechazaba."""
    df = fixtures.marco_infraestructura()
    df["Cuenta con Soporte"] = "Sí"
    df["Fecha Vencimiento Soporte"] = "2025-01-31"
    esquema = {"Fecha Vencimiento Soporte": sm.FECHA}
    tipado = sm.apply_schema(df, esquema)[0]
    _, avisos = v.validate_infraestructura(tipado)
    assert not any("Vencimiento Soporte" in a for a in avisos), avisos
    tipado["Fecha Vencimiento Soporte"] = pd.NaT
    _, avisos = v.validate_infraestructura(tipado)
    assert any("Vencimiento Soporte" in a for a in avisos)


def test_comparaciones_ignoran_tildes_y_decimales():
    df = fixtures.marco_infraestructura()
    df["Ambiente"] = "Producción"
    errores, _ = v.validate_infraestructura(df)
    assert not any("Ambiente" in e for e in errores), errores
    assert v._valid_cia(1.0) and v._valid_cia("medio")


def test_cuentas_activas_sin_ticket_de_retiro_no_es_error():
    df = pd.DataFrame({"Nombre cuenta": ["Cuenta Uno", "Cuenta Dos"], "Usuario": ["u1", "u2"],
                       "Estado": ["ACTIVO", "RETIRADO"],
                       "Ticket de Creación de Usuario": ["TK-000001", None],
                       "Ticket de Retiro de usuario": [None, "TK-000009"]})
    errores, _ = v.validate_cuentas(df)
    assert errores == [], errores
    assert v.cuentas_quality_score(df) > 0
    df.loc[1, "Ticket de Retiro de usuario"] = None
    errores, _ = v.validate_cuentas(df)
    assert any("Ticket de Retiro" in e and "Fila 1" in e for e in errores)
    assert any(e.startswith("Columna Ticket de Retiro") for e in errores)


def test_usuario_umbral_medio_ignora_campos_condicionales():
    df = pd.DataFrame({"Nombre": ["A"] * 3, "Estado": ["ACTIVO"] * 3,
                       "Correo Email": ["a@x.com", "b@x.com", "c@x.com"],
                       "Identificación": ["1", "2", "3"], "Tipo de Identificación": ["CC"] * 3,
                       "Empresa": ["E"] * 3, "Ticket de Ingreso": ["TK-000001"] * 3,
                       "Ticket de Retiro": [None] * 3, "Teléfono": ["123"] * 3})
    _, avisos = v.validate_usuario(df)
    assert not any(a.startswith("Nivel Medio") for a in avisos), avisos


def test_esquemas_basicos_reconocen_alias_y_avisan_columnas_faltantes():
    df = pd.DataFrame({"País": ["Narnia"], "Cantidad total": [-5]})
    errores, avisos = v.run_validation("Licencias TI", df)
    assert any("Narnia" in e for e in errores), errores
    assert any("Cantidad Total no puede ser negativa" in e for e in errores)
    assert any("'Fecha Compra' no encontrada" in a for a in avisos), avisos
    errores, _ = v.run_validation("Licencias TI", pd.DataFrame({"Pais": ["peru"]}))
    assert errores == [], "el país se compara sin tildes ni mayúsculas"


def _org_valida():
    return pd.DataFrame({
        "Internal Object ID": [1582380, 407411], "Key": ["CUC-1582380", "CUC-407411"],
        "Created": ["2025-03-18 13:00:00", "2025-03-17 17:33:00"],
        "Updated": ["2025-05-06 16:19:00", "2025-03-17 19:19:00"],
        "Razon Social": ["LA TINKA S.A.", "12F FINANZAS S.A.S."],
        "Pais": ["🇵🇪 Peru", "Colombia"], "RUT/NIT": ["C20555387785", "901016909-8"],
        "Tipo Organizacion": ["EMISORES", "CLIENTE"], "Estado": ["ACTIVO", "ACTIVO"],
        "Codigo Organizacion": [729, 362]})


def test_organizaciones_valida_identidad_documento_y_duplicados():
    df = _org_valida()
    errores, avisos = v.run_validation("Organizaciones", df)
    assert errores == [], errores
    assert not any(a.startswith("Fila") for a in avisos), avisos
    assert v.validation_quality_score("Organizaciones", df) == 100.0

    malo = df.copy()
    malo.loc[1, "Key"] = "CUC-999"                         # Key no corresponde al ID
    malo.loc[1, "RUT/NIT"] = "901016909-3"                  # dígito verificador incorrecto
    malo.loc[0, "Razon Social"] = "N/A"                     # marcador genérico en nivel alto
    malo.loc[0, "Updated"] = "2025-01-01"                   # Updated anterior a Created
    errores, avisos = v.run_validation("Organizaciones", malo)
    assert any("no corresponde a Internal Object ID" in e for e in errores)
    assert any("marcador genérico 'N/A'" in e for e in errores)
    assert any("es anterior a Created" in e for e in errores)
    assert any("dígito verificador del NIT debería ser 8" in a for a in avisos)

    dup = pd.concat([df, df.iloc[[0]].assign(**{"Internal Object ID": 1, "Key": "CUC-1"})], ignore_index=True)
    errores, _ = v.run_validation("Organizaciones", dup)
    assert any("RUT/NIT" in e and "único por país" in e for e in errores)
    dup.loc[2, "Estado"] = "DUPLICADO"                      # marcado como duplicado: se acepta
    errores, _ = v.run_validation("Organizaciones", dup)
    assert not any("único por país" in e for e in errores), errores

    sin_columna = df.drop(columns=["RUT/NIT"])
    errores, _ = v.run_validation("Organizaciones", sin_columna)
    assert errores == ["Columna obligatoria ausente para Organizaciones: RUT/NIT"]


def test_proveedores_tipo_documento_contacto_y_pais_con_emoji():
    df = pd.DataFrame({
        "Key": ["NPC-915837", "NPC-343283"], "Nombre": ["1PASSWORD", "2NV S.A.S"],
        "Pais": ["Extranjero", "ðŸ‡¨ðŸ‡´ Colombia"],
        "Estado": ["Activo", "Activo"], "Tipo Doc Tributario": ["OTRO", "RUT"],
        "Num Doc Tributario": ["X1", "900.780.461-2"],
        "Correo Comercial": ["https://1password.com/es/contact-sales", "nacho@2nv.co"],
        "Nombre Contacto Comercial": ["https://1password.com/es/contact-sales", "NESTOR"]})
    errores, avisos = v.run_validation("Proveedores", df)
    assert errores == [], errores
    assert any("Correo Comercial" in a and "correo válido" in a for a in avisos)
    assert any("contiene una URL" in a for a in avisos)
    assert any("RUT no corresponde al país 'Colombia'" in a for a in avisos)
    assert any("mal codificados" in a for a in avisos)
    assert not any("no permitido" in a for a in avisos), "el país con bandera mal decodificada se reconoce"


def test_contratos_vencimiento_renovacion_y_numero_unico():
    df = pd.DataFrame({
        "Key": ["CON-1", "CON-2"], "Nombre": ["Soporte", "Enlaces"], "Numero del Contrato": ["C-001", "C-001"],
        "Tipo de Contrato": ["Servicio", "Servicio"], "Proveedor Asociado": ["SAP", "GTD"],
        "Estado": ["Vigente", "Vencido"], "Fecha Vencimiento": ["2020-01-31", "2999-01-01"],
        "Responsable": ["Ana", "Luis"], "Renovacion Automatica": ["SI", "NO"],
        "Fecha Limite Renovacion": [None, "3000-01-01"]})
    errores, avisos = v.run_validation("Contratos", df)
    assert sum("Numero del Contrato 'C-001' está repetido" in e for e in errores) == 2
    assert any("Fecha Limite Renovacion" in e and "posterior" in e for e in errores)
    assert any("Fila 0: Fecha Limite Renovacion es obligatorio" in a for a in avisos)
    assert not any("Fila 1: Fecha Limite Renovacion es obligatorio" in a for a in avisos)
    assert any("pero el contrato venció" in a for a in avisos)
    assert any("VENCIDO pero" in a for a in avisos)


def test_telecomunicaciones_unicidad_ip_y_ciclo_de_vida():
    df = pd.DataFrame({
        "Key": ["TEL-1", "TEL-2"], "Nombre Activo": ["SW-CORE-01", "SW-CORE-01"], "Estado": ["ACTIVO", "ACTIVO"],
        "Tipo": ["Switch", "Router"], "Fabricante": ["Cisco", "Cisco"], "Modelo": ["C9300", "ISR"],
        "Serial": ["FOC1", "FOC2"], "Ambiente": ["Producción", "QA"], "DataCenter": ["DC1", None],
        "Ubicacion Rack": [None, None], "EOS / EOL": ["2024-01-01", "2999-01-01"],
        "Obsolescencia Tecnologica": ["NO", None], "IP Gestion": ["10.0.0.1", "10.0.0.300"]})
    errores, avisos = v.run_validation("Telecomunicaciones", df)
    assert sum("Nombre Activo 'SW-CORE-01' está repetido" in e for e in errores) == 2
    assert any("Ambiente 'QA' no permitido" in e for e in errores)
    assert not any("Producción" in e for e in errores), "las tildes no cuentan"
    assert any("Fila 0: Ubicacion Rack es obligatorio" in a for a in avisos)
    assert not any("Fila 1: Ubicacion Rack" in a for a in avisos), "sin DataCenter no se exige el rack"
    assert any("IPv4 o IPv6" in a for a in avisos)
    assert any("EOS / EOL vencido" in a and "ACTIVO" in a for a in avisos)
    assert any("Obsolescencia Tecnologica 'NO' no es coherente" in a for a in avisos)
    assert 0 < v.validation_quality_score("Telecomunicaciones", df) < 100


def test_seguridad_informatica_saas_red_y_ciclo_de_vida():
    df = pd.DataFrame({
        "Key": ["SEG-1", "SEG-2", "SEG-3", "SEG-4"],
        "Nombre": ["FW-01", "FW-02", "EDR Cloud", "FW-OLD"],
        "Estado (Activo/inactivo)": ["ACTIVO", "ACTIVO", "ACTIVO", "INACTIVO"],
        "Tipo": ["Firewall", "Firewall", "EDR", "Firewall"], "Fabricante": ["Fortinet"] * 4,
        "Ambiente": ["Producción", "Produccion", "SaaS", "Produccion"],
        "Modelo": ["FG-100F", "FG-100F", None, "FG-60"], "Serial": ["FG1", "FG2", None, "FG1"],
        "IP": ["10.0.0.5", "10.0.1.5", None, "10.0.0.5"], "Subred": ["10.0.0.0/24", "10.0.0.0/24", None, None],
        "MAC": ["00:1A:2B:3C:4D:5E", "00-1A-2B-3C-4D-5E", None, "ZZ"], "Ubicación": ["DC1", "DC1", None, "DC1"],
        "EoS": ["2020", "2999-01-01", None, "2020"], "Fecha de próxima revisión": ["2001-01-01", None, None, None],
        "Criticidad SI": ["ALTO", "BAJO", "ALTO", None], "Solarwinds Monitoreo": ["No", "Si", "No", "No"]})
    errores, avisos = v.run_validation("Seguridad Informática", df)
    assert not errores, errores
    assert not any("Fila 2:" in a and "es obligatorio" in a and c in a
                   for a in avisos for c in ("Serial", "Modelo", "IP", "Ubicación")), "SaaS no exige hardware"
    assert any("Fila 1: IP '10.0.1.5' no pertenece a Subred" in a for a in avisos)
    assert sum("MAC" in a and "repetido en otro activo ACTIVO" in a for a in avisos) == 2
    assert not any("Serial 'FG1' está repetido" in a for a in avisos), "un activo INACTIVO libera su serial"
    assert any("Fila 3: MAC 'ZZ' no es una dirección MAC" in a for a in avisos)
    assert any("Fila 0: activo ACTIVO con EoS vencido (2020-12-31)" in a for a in avisos)
    assert not any("Fila 3: activo ACTIVO" in a for a in avisos)
    assert any("Fila 0: Fecha de próxima revisión" in a and "ya pasó" in a for a in avisos)
    assert any("Fila 0:" in a and "sin Solarwinds Monitoreo" in a for a in avisos)
    assert not any("Fila 2:" in a and "Solarwinds" in a for a in avisos), "SaaS no se monitorea con Solarwinds"
    assert 0 < v.validation_quality_score("Seguridad Informática", df) < 100
    errores, _ = v.run_validation("Seguridad Informática", df.assign(Ambiente="Nube"))
    assert any("Ambiente 'Nube' no permitido" in e for e in errores)


def test_configuracion_por_entorno_y_valores_invalidos():
    import configuracion as cfg
    dev = cfg.leer({})
    assert dev.entorno == "development" and dev.auth_modo == "none" and dev.mostrar_detalle_tecnico
    prod = cfg.leer({"APP_ENV": "production", "APP_PORT": "9000", "LOG_DIR": "registros"})
    assert prod.auth_modo == "iis" and not prod.mostrar_detalle_tecnico
    assert prod.streamlit_error_details == "none" and prod.file_watcher == "none"
    assert prod.puerto == 9000 and prod.log_dir.is_absolute() and prod.escucha_solo_local
    for malo in ({"APP_ENV": "qa"}, {"APP_PORT": "80"}, {"APP_PORT": "abc"}, {"AUTH_MODE": "ldap"},
                 {"APP_ENV": "production", "AUTH_MODE": "none"}, {"AUTH_HEADER_REQUIRED": "quizas"}):
        try:
            cfg.leer(malo)
        except cfg.ConfiguracionInvalida:
            continue
        raise AssertionError(f"debió rechazarse {malo}")


def test_env_con_bom_y_env_inexistente_fallan_cerrado():
    import os
    import tempfile
    from pathlib import Path
    import configuracion as cfg
    claves = ("APP_ENV", "AUTH_MODE")
    previo = {k: os.environ.pop(k, None) for k in claves}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            # Así lo guardan el Bloc de notas y Set-Content -Encoding UTF8 de PowerShell 5.1.
            env.write_bytes("APP_ENV=production\r\nAUTH_MODE=iis\r\n".encode("utf-8-sig"))
            cfg.cargar_env_file(env)
            assert cfg.leer().entorno == "production", "con BOM, APP_ENV se ignoraba y quedaba development"
            try:
                cfg.cargar_env_file(Path(tmp) / "no-existe.env")
            except cfg.ConfiguracionInvalida:
                pass
            else:
                raise AssertionError("un .env indicado que no existe debe impedir el arranque")
    finally:
        for k, v in previo.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_servidor_sin_debug_y_escuchando_donde_se_configura():
    import configuracion as cfg
    import run_server
    args = run_server.argumentos_streamlit(cfg.leer({"APP_ENV": "production", "APP_HOST": "127.0.0.1"}))
    for esperado in ("--server.address=127.0.0.1", "--server.port=8501", "--server.headless=true",
                     "--server.runOnSave=false", "--server.fileWatcherType=none",
                     "--server.enableXsrfProtection=true", "--browser.gatherUsageStats=false",
                     "--client.showErrorDetails=none", "--client.toolbarMode=viewer"):
        assert esperado in args, esperado
    con_origenes = cfg.leer({"CORS_ALLOWED_ORIGINS": "https://validador.local/, https://10.0.0.1"})
    assert run_server.argumentos_streamlit(con_origenes)[-2:] == [
        "--server.corsAllowedOrigins=https://validador.local", "--server.corsAllowedOrigins=https://10.0.0.1"]


def test_identidad_desde_cabecera_y_logs_sin_inyeccion():
    from seguridad import limpiar_para_log, usuario_desde_cabeceras as usuario
    assert usuario({"X-CMDB-User": r"NUAM\jperez"}, "X-CMDB-User") == r"NUAM\jperez"
    assert usuario({"x-cmdb-user": "jperez@nuam.com"}, "X-CMDB-User") == "jperez@nuam.com"
    assert usuario({}, "X-CMDB-User") is None
    assert usuario({"X-CMDB-User": ""}, "X-CMDB-User") is None
    assert usuario({"X-CMDB-User": "<script>"}, "X-CMDB-User") is None
    assert usuario({"X-CMDB-User": "a" * 200}, "X-CMDB-User") is None
    assert "\n" not in limpiar_para_log("archivo.csv\nevento=falso")


def test_documentos_tributarios_por_pais():
    from validacion_base import revisar_doc_tributario as revisar
    assert revisar("901016909-8", pais="Colombia") is None
    assert revisar("9014895641", pais="CO") is None
    assert revisar("99.547.540-5", pais="Chile") is None
    assert revisar("C20609968916", pais="Perú") is None
    assert revisar("901016909-1", pais="Colombia")[0] == "dv"
    assert revisar("12345", tipo="RUC")[0] == "formato"
    assert revisar("cualquiera", pais="Extranjero") is None


if __name__ == "__main__":
    from tests.runner import ejecutar
    sys.exit(ejecutar(globals(), "núcleo"))
