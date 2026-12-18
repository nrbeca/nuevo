# ============================================================================
# PROCESADOR DE ARCHIVOS MAP - BASADO EN SCRIPT COLAB ORIGINAL
# ============================================================================

import pandas as pd
import numpy as np
from datetime import date
from config import (
    MONTH_NAMES, round_like_excel, detectar_fecha_archivo,
    get_config_by_year, numero_a_letras_mx, UR_MAP
)


def sum_columns(df, prefix, months_to_use):
    """Suma las columnas de un prefijo para los meses especificados"""
    cols = [f'{prefix}_{month}' for month in months_to_use if f'{prefix}_{month}' in df.columns]
    if not cols:
        return pd.Series([0] * len(df))
    result = df[cols].fillna(0).sum(axis=1)
    return result.apply(lambda x: round_like_excel(x, 2))


def crear_pivot_suma(df, filtro_func):
    """Crea una suma de Original, ModificadoAnualNeto, ModificadoPeriodoNeto, Ejercido"""
    filtered = df[filtro_func(df)]
    if len(filtered) == 0:
        return {'Original': 0, 'ModificadoAnualNeto': 0, 'ModificadoPeriodoNeto': 0, 'Ejercido': 0}
    return {
        'Original':              round_like_excel(filtered['Original'].sum(), 2),
        'ModificadoAnualNeto':   round_like_excel(filtered['ModificadoAnualNeto'].sum(), 2),
        'ModificadoPeriodoNeto': round_like_excel(filtered['ModificadoPeriodoNeto'].sum(), 2),
        'Ejercido':              round_like_excel(filtered['Ejercido'].sum(), 2),
    }


# Programas cuyo gasto de adquisición se ejerce en capítulos 2000 y 3000:
# su renglón los incluye (y por lo tanto no van en Gasto corriente).
PROGRAMAS_CON_CAPITULOS_2000_3000 = ['B004', 'B006']


def filtro_programa(df, programa):
    """Filas que integran el renglón de un programa específico (capítulo 4000)"""
    capitulos = [4000]
    if programa in PROGRAMAS_CON_CAPITULOS_2000_3000:
        capitulos = [2000, 3000, 4000]
    return (df['Pp'] == programa) & df['Capitulo'].isin(capitulos)


def calcular_congelado_programa(df, programa):
    """Calcula el congelado anual de un programa específico"""
    df_programa = df[filtro_programa(df, programa)]
    if len(df_programa) == 0:
        return 0
    return round_like_excel(df_programa['CongeladoAnual'].sum(), 2)


def calcular_congelado_periodo_programa(df, programa):
    """Calcula el congelado al periodo de un programa específico"""
    df_programa = df[filtro_programa(df, programa)]
    if len(df_programa) == 0:
        return 0
    return round_like_excel(df_programa['CongeladoPeriodo'].sum(), 2)


def calcular_congelado_por_capitulos(df, capitulos, programas_especificos):
    """
    Calcula el congelado anual y al periodo para uno o varios capítulos de gasto,
    excluyendo los programas específicos.
    Retorna (congelado_anual, congelado_periodo).
    """
    df_cap = df[
        df['Capitulo'].isin(capitulos) &
        (~df['Pp'].isin(programas_especificos))
    ]
    if df_cap.empty:
        return 0, 0
    anual   = round_like_excel(df_cap['CongeladoAnual'].sum(), 2)
    periodo = round_like_excel(df_cap['CongeladoPeriodo'].sum(), 2)
    return anual, periodo


def procesar_map(df, filename):
    """Procesa un archivo MAP y genera el resumen presupuestario"""

    fecha_archivo, mes_archivo, año_archivo = detectar_fecha_archivo(filename)
    config = get_config_by_year(año_archivo)

    month_names = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC']
    months_up_to_current = month_names[:mes_archivo]

    PROGRAMAS_ESPECIFICOS = config['programas_especificos']
    FUSION_PROGRAMAS = config.get('fusion_programas', {})

    # ── Calcular columnas ────────────────────────────────────────────────────
    df['NuevaUR'] = df['UNIDAD'].apply(
        lambda x: 811 if x == 'G00' else UR_MAP.get(int(x) if str(x).isdigit() else 0, int(x) if str(x).isdigit() else 0)
    )
    df['Pp_Original'] = df['IDEN_PROY'].astype(str) + df['PROYECTO'].astype(str).str.zfill(3)

    def mapear_programa(pp):
        return FUSION_PROGRAMAS.get(pp, pp)

    df['Pp'] = df['Pp_Original'].apply(mapear_programa)

    df['PARTIDA'] = pd.to_numeric(df['PARTIDA'], errors='coerce').fillna(0).astype(int)
    df['Capitulo'] = (df['PARTIDA'] // 10000) * 1000

    for prefix in ['ORI', 'AMP', 'RED', 'MOD', 'CONG', 'DESCONG', 'EJE']:
        for month in month_names:
            col = f'{prefix}_{month}'
            if col in df.columns:
                df[col] = df[col].fillna(0).apply(lambda x: round_like_excel(x, 2))

    # ── Calcular totales ─────────────────────────────────────────────────────
    año_actual = date.today().year
    es_cierre_año_anterior = (mes_archivo in [1, 2]) and (año_archivo < año_actual)

    df['Original']          = sum_columns(df, 'ORI', month_names)
    df['OriginalPeriodo']   = sum_columns(df, 'ORI', months_up_to_current)
    df['ModificadoAnualBruto']   = sum_columns(df, 'MOD', month_names)

    if es_cierre_año_anterior:
        df['ModificadoPeriodoBruto'] = sum_columns(df, 'MOD', month_names)
    else:
        df['ModificadoPeriodoBruto'] = sum_columns(df, 'MOD', months_up_to_current)

    cong_anual   = sum_columns(df, 'CONG', month_names)
    descong_anual = sum_columns(df, 'DESCONG', month_names)

    if es_cierre_año_anterior:
        cong_periodo   = sum_columns(df, 'CONG', month_names)
        descong_periodo = sum_columns(df, 'DESCONG', month_names)
    else:
        cong_periodo   = sum_columns(df, 'CONG', months_up_to_current)
        descong_periodo = sum_columns(df, 'DESCONG', months_up_to_current)

    df['CongeladoAnual']   = (cong_anual - descong_anual).apply(lambda x: round_like_excel(x, 2))
    df['CongeladoPeriodo'] = (cong_periodo - descong_periodo).apply(lambda x: round_like_excel(x, 2))

    mod_anual_sum = sum_columns(df, 'MOD', month_names)
    df['ModificadoAnualNeto'] = (mod_anual_sum - df['CongeladoAnual']).apply(lambda x: round_like_excel(x, 2))

    if es_cierre_año_anterior:
        df['ModificadoPeriodoNeto'] = df['ModificadoAnualNeto'].copy()
    else:
        mod_periodo_sum = sum_columns(df, 'MOD', months_up_to_current)
        df['ModificadoPeriodoNeto'] = (mod_periodo_sum - df['CongeladoPeriodo']).apply(lambda x: round_like_excel(x, 2))

    df['Ejercido']            = sum_columns(df, 'EJE', month_names)
    df['DisponibleAnualNeto'] = (df['ModificadoAnualNeto']   - df['Ejercido']).apply(lambda x: round_like_excel(x, 2))
    df['DisponiblePeriodoNeto'] = (df['ModificadoPeriodoNeto'] - df['Ejercido']).apply(lambda x: round_like_excel(x, 2))

    # ── Congelados por programa (para notas del Excel) ───────────────────────
    # Se calculan para TODOS los programas específicos del año; las notas del
    # Excel y de la app solo se generan para los que tengan congelado > 0.
    programas_con_congelados = list(PROGRAMAS_ESPECIFICOS)
    congelados_valores  = {}
    congelados_textos   = {}
    congelados_valores_periodo = {}
    congelados_textos_periodo  = {}

    for prog in programas_con_congelados:
        valor_anual   = calcular_congelado_programa(df, prog)
        valor_periodo = calcular_congelado_periodo_programa(df, prog)
        congelados_valores[prog]          = valor_anual
        congelados_textos[prog]           = numero_a_letras_mx(valor_anual)
        congelados_valores_periodo[prog]  = valor_periodo
        congelados_textos_periodo[prog]   = numero_a_letras_mx(valor_periodo)

    # ── Congelados por capítulo (5000, 6000 y 7000 por separado) ─────────────
    bm_cong_anual, bm_cong_periodo = calcular_congelado_por_capitulos(df, [5000], [])
    ip_cong_anual, ip_cong_periodo = calcular_congelado_por_capitulos(df, [6000], [])
    if_cong_anual, if_cong_periodo = calcular_congelado_por_capitulos(df, [7000], [])

    # ── Tablas dinámicas ─────────────────────────────────────────────────────
    # Cada importe cae en un solo renglón, para que los renglones sumen el Total:
    #   - Servicios personales: todo el capítulo 1000.
    #   - Gasto corriente: capítulos 2000 y 3000, incluidos los gastos de
    #     operación de los programas (excepto B004/B006).
    #   - Programas: capítulo 4000 (B004/B006 también 2000 y 3000).
    #   - Otros programas: capítulo 4000 de los demás programas.
    #   - Capítulos 5000, 6000 y 7000: completos.
    pivot_cap1000 = crear_pivot_suma(df, lambda d: d['Capitulo'] == 1000)
    pivot_cap2000_3000 = crear_pivot_suma(
        df, lambda d: d['Capitulo'].isin([2000, 3000]) & (~d['Pp'].isin(PROGRAMAS_CON_CAPITULOS_2000_3000))
    )

    pivot_programas = {}
    for prog in PROGRAMAS_ESPECIFICOS:
        pivot_programas[prog] = crear_pivot_suma(df, lambda d, p=prog: filtro_programa(d, p))

    pivot_cap4000 = crear_pivot_suma(
        df, lambda d: (d['Capitulo'] == 4000) & (~d['Pp'].isin(PROGRAMAS_ESPECIFICOS))
    )
    pivot_cap5000 = crear_pivot_suma(df, lambda d: d['Capitulo'] == 5000)
    pivot_cap6000 = crear_pivot_suma(df, lambda d: d['Capitulo'] == 6000)
    pivot_cap7000 = crear_pivot_suma(df, lambda d: d['Capitulo'] == 7000)

    # ── Subtotales y totales ─────────────────────────────────────────────────
    subtotal_subsidios = {
        'Original':              sum(pivot_programas[p]['Original']              for p in PROGRAMAS_ESPECIFICOS),
        'ModificadoAnualNeto':   sum(pivot_programas[p]['ModificadoAnualNeto']   for p in PROGRAMAS_ESPECIFICOS),
        'ModificadoPeriodoNeto': sum(pivot_programas[p]['ModificadoPeriodoNeto'] for p in PROGRAMAS_ESPECIFICOS),
        'Ejercido':              sum(pivot_programas[p]['Ejercido']              for p in PROGRAMAS_ESPECIFICOS),
    }

    # Totales: se calcula directo sobre TODO el archivo (sin importar capítulo
    # ni programa).
    totales = crear_pivot_suma(df, lambda d: pd.Series(True, index=d.index))

    categorias = {
        'servicios_personales':   pivot_cap1000,
        'gasto_corriente':        pivot_cap2000_3000,
        'subsidios':              subtotal_subsidios,
        'otros_programas':        pivot_cap4000,
        'bienes_muebles':         pivot_cap5000,
        'inversion_publica':      pivot_cap6000,
        'inversiones_financieras': pivot_cap7000,
    }

    # ── Cálculos por UR para Dashboard Presupuesto ───────────────────────────
    PARTIDAS_EXCLUIR = [39801]
    df_dashboard = df[(df['Capitulo'] != 1000) & (~df['PARTIDA'].isin(PARTIDAS_EXCLUIR))].copy()

    resultados_por_ur = {}
    capitulos_por_ur  = {}
    partidas_por_ur   = {}

    for ur in df['UNIDAD'].unique():
        ur_str = str(ur).strip()
        df_ur  = df_dashboard[df_dashboard['UNIDAD'].astype(str).str.strip() == ur_str]
        if len(df_ur) == 0:
            continue

        original    = round_like_excel(df_ur['Original'].sum(), 2)
        mod_anual   = round_like_excel(df_ur['ModificadoAnualNeto'].sum(), 2)
        mod_periodo = round_like_excel(df_ur['ModificadoPeriodoNeto'].sum(), 2)
        ejercido    = round_like_excel(df_ur['Ejercido'].sum(), 2)
        cong_anual_ur  = round_like_excel(df_ur['CongeladoAnual'].sum(), 2)
        cong_periodo_ur = round_like_excel(df_ur['CongeladoPeriodo'].sum(), 2)

        disp_anual   = round_like_excel(mod_anual   - ejercido, 2)
        disp_periodo = round_like_excel(mod_periodo - ejercido, 2)

        resultados_por_ur[ur_str] = {
            'Original': original, 'Modificado_anual': mod_anual,
            'Modificado_periodo': mod_periodo, 'Ejercido': ejercido,
            'Disponible_anual': disp_anual, 'Disponible_periodo': disp_periodo,
            'Congelado_anual': cong_anual_ur, 'Congelado_periodo': cong_periodo_ur,
            'Pct_avance_anual':   ejercido / mod_anual   if mod_anual   > 0 else 0,
            'Pct_avance_periodo': ejercido / mod_periodo if mod_periodo > 0 else 0,
        }

        caps = {}
        for cap in [2000, 3000, 4000]:
            df_cap = df_ur[df_ur['Capitulo'] == cap]
            caps[str(cap // 1000)] = {
                'Original':          round_like_excel(df_cap['Original'].sum(), 2),
                'Modificado_anual':  round_like_excel(df_cap['ModificadoAnualNeto'].sum(), 2),
                'Modificado_periodo': round_like_excel(df_cap['ModificadoPeriodoNeto'].sum(), 2),
                'Ejercido':          round_like_excel(df_cap['Ejercido'].sum(), 2),
            }
        capitulos_por_ur[ur_str] = caps

        df_part = df_ur.groupby(['PARTIDA', 'Pp']).agg({
            'Original': 'sum', 'ModificadoAnualNeto': 'sum',
            'ModificadoPeriodoNeto': 'sum', 'Ejercido': 'sum'
        }).reset_index()
        df_part['Disponible'] = df_part['ModificadoPeriodoNeto'] - df_part['Ejercido']
        df_part = df_part[df_part['Disponible'] > 0].sort_values('Disponible', ascending=False).head(5)

        partidas_list = []
        for _, row in df_part.iterrows():
            partidas_list.append({
                'Partida':       int(row['PARTIDA']),
                'Programa':      row['Pp'],
                'Denom_Programa': config['programas_nombres'].get(row['Pp'], ''),
                'Disponible':    round_like_excel(row['Disponible'], 2),
            })
        partidas_por_ur[ur_str] = partidas_list

    # ── Return ───────────────────────────────────────────────────────────────
    return {
        'congelados': {
            'valores':          congelados_valores,
            'textos':           congelados_textos,
            'valores_periodo':  congelados_valores_periodo,
            'textos_periodo':   congelados_textos_periodo,
            # Bienes muebles (cap 5000)
            'bm_anual':         bm_cong_anual,
            'bm_anual_texto':   numero_a_letras_mx(bm_cong_anual)   if bm_cong_anual   > 0 else '',
            'bm_periodo':       bm_cong_periodo,
            'bm_periodo_texto': numero_a_letras_mx(bm_cong_periodo) if bm_cong_periodo > 0 else '',
            # Inversión pública (cap 6000)
            'ip_anual':         ip_cong_anual,
            'ip_anual_texto':   numero_a_letras_mx(ip_cong_anual)   if ip_cong_anual   > 0 else '',
            'ip_periodo':       ip_cong_periodo,
            'ip_periodo_texto': numero_a_letras_mx(ip_cong_periodo) if ip_cong_periodo > 0 else '',
            # Inversiones financieras y otras provisiones (cap 7000)
            'if_anual':         if_cong_anual,
            'if_anual_texto':   numero_a_letras_mx(if_cong_anual)   if if_cong_anual   > 0 else '',
            'if_periodo':       if_cong_periodo,
            'if_periodo_texto': numero_a_letras_mx(if_cong_periodo) if if_cong_periodo > 0 else '',
        },
        'totales':    totales,
        'categorias': categorias,
        'programas':  pivot_programas,
        'resultados_por_ur': resultados_por_ur,
        'capitulos_por_ur':  capitulos_por_ur,
        'partidas_por_ur':   partidas_por_ur,
        'metadata': {
            'fecha_archivo':          fecha_archivo,
            'mes':                    mes_archivo,
            'año':                    año_archivo,
            'registros':              len(df),
            'config':                 config,
            'es_cierre_año_anterior': es_cierre_año_anterior,
        },
        'df_procesado': df,
    }


# ============================================================================
# NOTAS DE RECURSOS CONGELADOS (las usan excel_map.py y app.py)
# ============================================================================
# No cambian ninguna cifra del cuadro: solo explican en qué renglón se
# descuenta cada peso congelado. La suma de todas las notas es igual al
# congelado total del archivo.

_ETIQUETAS_RENGLON = {
    'servicios_personales':    'Servicios personales',
    'gasto_corriente':         'Gasto corriente',
    'otros_programas':         'Otros programas de subsidios y Gastos asociados',
    'bienes_muebles':          'Bienes muebles, inmuebles e intangibles',
    'inversion_publica':       'Inversión pública',
    'inversiones_financieras': 'Inversiones financieras y otras provisiones',
}


def _renglon_cuadro(pp, capitulo, programas_especificos):
    """Renglón del Estado del Ejercicio en el que cae un registro (misma regla que el cuadro)."""
    if pp in programas_especificos:
        caps = [2000, 3000, 4000] if pp in PROGRAMAS_CON_CAPITULOS_2000_3000 else [4000]
        if capitulo in caps:
            return pp
    if capitulo == 1000:
        return 'servicios_personales'
    if capitulo in (2000, 3000):
        return 'gasto_corriente'
    if capitulo == 4000:
        return 'otros_programas'
    if capitulo == 5000:
        return 'bienes_muebles'
    if capitulo == 6000:
        return 'inversion_publica'
    if capitulo == 7000:
        return 'inversiones_financieras'
    return None


def _monto(v):
    return f'${v:,.2f} ({numero_a_letras_mx(v)})'


def construir_notas_congelados(resultados):
    """
    Devuelve {'sufijos': {renglon: numero_nota}, 'notas': [texto, ...]}.
    renglon = clave de programa (p. ej. 'S263') o de categoría
    ('servicios_personales', 'gasto_corriente', 'otros_programas',
     'bienes_muebles', 'inversion_publica', 'inversiones_financieras').
    Las notas se numeran desde 4/ en el orden en que aparecen los renglones.
    """
    config = resultados['metadata']['config']
    esp = list(config['programas_especificos'])
    df = resultados['df_procesado']

    d = df[['Pp', 'Capitulo', 'CongeladoAnual', 'CongeladoPeriodo']].copy()
    d['Renglon'] = [_renglon_cuadro(p, c, esp) for p, c in zip(d['Pp'], d['Capitulo'])]

    por_renglon = d.groupby('Renglon')[['CongeladoAnual', 'CongeladoPeriodo']].sum()
    por_renglon_pp = d.groupby(['Renglon', 'Pp'])[['CongeladoAnual', 'CongeladoPeriodo']].sum()
    por_pp = d.groupby('Pp')[['CongeladoAnual', 'CongeladoPeriodo']].sum()

    def r2(x):
        return round_like_excel(float(x), 2)

    def valores(renglon):
        if renglon in por_renglon.index:
            return r2(por_renglon.at[renglon, 'CongeladoAnual']), r2(por_renglon.at[renglon, 'CongeladoPeriodo'])
        return 0, 0

    def hay(a, p):
        return abs(a) >= 0.005 or abs(p) >= 0.005

    def frase_montos(a, p):
        t = f'El presupuesto modificado incluye un monto anual de {_monto(a)}, de recursos congelados.'
        if abs(p) >= 0.005:
            t += f' Y un monto al periodo de {_monto(p)}, de recursos congelados.'
        return t

    def desglose_por_programa(renglon):
        """'S263 $150,800.00; S292 $14,350,218.81; ...' (monto anual)"""
        if renglon not in por_renglon_pp.index.get_level_values(0):
            return ''
        sub = por_renglon_pp.loc[renglon]['CongeladoAnual']
        sub = sub[sub.abs() >= 0.005].sort_index()
        return '; '.join(f'{pp} ${r2(v):,.2f}' for pp, v in sub.items())

    # Orden de los renglones en el cuadro
    orden = ['servicios_personales', 'gasto_corriente'] + esp + [
        'otros_programas', 'bienes_muebles', 'inversion_publica', 'inversiones_financieras']

    # 1) Asignar número a cada renglón que lleva nota
    sufijos, contador = {}, 4
    for ren in orden:
        a, p = valores(ren)
        lleva = hay(a, p)
        if ren in esp and not lleva and ren in por_pp.index:
            # El programa no tiene congelado en su renglón pero sí en otro
            lleva = hay(por_pp.at[ren, 'CongeladoAnual'], por_pp.at[ren, 'CongeladoPeriodo'])
        if ren == 'inversion_publica':
            lleva = True  # siempre lleva su nota, como antes
        if lleva:
            sufijos[ren] = contador
            contador += 1

    def ref(ren):
        n = sufijos.get(ren)
        etiqueta = _ETIQUETAS_RENGLON[ren]
        return f'{etiqueta} (nota {n}/)' if n else etiqueta

    # 2) Redactar las notas
    notas = []
    for ren in orden:
        n = sufijos.get(ren)
        if n is None:
            continue
        a, p = valores(ren)

        if ren in esp:
            ta, tp = r2(por_pp.at[ren, 'CongeladoAnual']), r2(por_pp.at[ren, 'CongeladoPeriodo'])
            fuera = por_renglon_pp.xs(ren, level='Pp') if ren in por_renglon_pp.index.get_level_values(1) else None
            partes = []
            if fuera is not None:
                for otro, fila in fuera.iterrows():
                    if otro != ren and abs(fila['CongeladoAnual']) >= 0.005:
                        partes.append(f'${r2(fila["CongeladoAnual"]):,.2f} en {ref(otro)}')
            if hay(a, p):
                texto = f'{n}/ {frase_montos(a, p)}'
                if partes:
                    texto += (f' En total, el programa tiene recursos congelados por un monto anual de '
                              f'{_monto(ta)}; la diferencia corresponde a gastos de operación que se '
                              f'reportan en otro renglón: {", ".join(partes)}.')
            else:
                texto = (f'{n}/ Sin recursos congelados en este renglón. El programa tiene recursos '
                         f'congelados por un monto anual de {_monto(ta)}, correspondientes a gastos de '
                         f'operación que se reportan en: {", ".join(partes)}.')
            notas.append(texto)

        elif ren in ('servicios_personales', 'gasto_corriente', 'otros_programas'):
            texto = f'{n}/ {frase_montos(a, p)}'
            desg = desglose_por_programa(ren)
            if desg:
                texto += f' Monto anual por programa: {desg}.'
            notas.append(texto)

        else:  # bienes muebles, inversión pública, inversiones financieras
            if hay(a, p):
                notas.append(f'{n}/ {frase_montos(a, p)}')
            else:
                notas.append(f'{n}/ Sin recursos congelados para {_ETIQUETAS_RENGLON[ren]}.')

    return {'sufijos': sufijos, 'notas': notas}
