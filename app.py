"""DDV · Tablero conectado automáticamente a los dos TXT de Google Drive."""
from __future__ import annotations
import base64
import html
import tempfile
from datetime import date
import os
import re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
# Asegurar que se importe el motor del MISMO repositorio que app.py.
# En Streamlit Cloud y durante las actualizaciones, una copia antigua del
# motor puede generar ImportError si se mezclaron archivos de distintas versiones.
import sys
BASE = Path(__file__).resolve().parent
if str(BASE) in sys.path:
    sys.path.remove(str(BASE))
sys.path.insert(0, str(BASE))
from padron import cargar_padron
import gestion_combos as gc
import fuentes_mensuales as fm
import comparacion_mtd as cm

_ENGINE_EXPORTS = (
    'DIA_ID', 'BULTOS_ID', 'NOMBRES', 'OBJETIVOS', 'leer_tsv', 'prepare',
    'compute_sales', 'detalle_tbd_ung', 'detalle_innovaciones',
    'compradores_innovaciones_core', 'validate_reconciliation',
    'promotor_breakdown', 'PROMOTOR_LABELS', 'set_runtime_profile', 'set_copy_aliases',
)
try:
    import motor as _ddv_motor
    _actual_motor = Path(_ddv_motor.__file__).resolve()
    _expected_motor = (BASE / 'motor.py').resolve()
    if _actual_motor != _expected_motor:
        raise RuntimeError('Se encontró otro módulo motor distinto al del repositorio.')
    # Verificar todas las funciones que esta versión de app.py necesita.
    # Streamlit puede conservar en memoria un módulo importado antes de que
    # termine un redeploy; intentar releer el motor desde el archivo actualizado.
    _missing = [name for name in _ENGINE_EXPORTS if not hasattr(_ddv_motor, name)]
    if _missing:
        import importlib
        _ddv_motor = importlib.reload(_ddv_motor)
        _missing = [name for name in _ENGINE_EXPORTS if not hasattr(_ddv_motor, name)]
        if _missing:
            raise RuntimeError('Funciones faltantes en motor.py: ' + ', '.join(_missing))
except Exception as _startup_error:
    st.set_page_config(page_title='DDV | Revisión del despliegue', page_icon='⚠️')
    st.error('La versión del motor de indicadores no coincide con la de la aplicación.')
    st.warning('No se muestran resultados porque podría calcularse incorrectamente la composición de los combos.')
    st.code(str(_startup_error))
    st.info('Reemplazá **app.py y motor.py juntos** desde el mismo parche y usá Manage app → Reboot app. No hace falta reemplazar combo_componentes.csv.')
    st.stop()

(DIA_ID, BULTOS_ID, NOMBRES, OBJETIVOS, leer_tsv, prepare, compute_sales,
 detalle_tbd_ung, detalle_innovaciones, compradores_innovaciones_core,
 validate_reconciliation, promotor_breakdown, PROMOTOR_LABELS) = (
    getattr(_ddv_motor, name) for name in _ENGINE_EXPORTS[:13]
)
from reporte_clientes import (
    REPORTE_CLIENTES_ID, leer_reporte_clientes_xlsx, enriquecer_padron_1890,
    clientes_clie_people, filtrar_padron_people,
)
st.set_page_config(page_title='DDV | Indicadores automáticos',page_icon='📊',layout='wide')

NOVIEMBRE_2026_OBJETIVOS={
    'pure_gold':354,'mi':361,'cero':599,'cervezas':1179,'latones':879,
    'core':323,'ung':10324,'h2oh':359,'redbull':345,
}
NOVIEMBRE_2026_NOMBRES={'core':'CCC 269','redbull':'CCC BLACK'}

def objetivos_periodo(ym:tuple[int,int], padron_len:int|None=None)->dict[str,int]:
    goals=dict(OBJETIVOS)
    if ym==(2026,11):
        goals.update(NOVIEMBRE_2026_OBJETIVOS)
        if padron_len is not None:
            goals['1890']=int(round(padron_len*0.80))
    return goals

def nombres_periodo(ym:tuple[int,int])->dict[str,str]:
    names=dict(NOMBRES)
    if ym==(2026,11):
        names.update(NOVIEMBRE_2026_NOMBRES)
    elif ym>(2026,12):
        names['redbull']='CCC PEPSI BLACK'
    return names

def armonizar_rows_periodo(rows, ym:tuple[int,int], padron_len:int|None=None):
    goals=objetivos_periodo(ym,padron_len)
    names=nombres_periodo(ym)
    out=[]
    for row in rows:
        r=dict(row)
        r['nombre']=names.get(r['id'], r.get('nombre', r['id']))
        goal=goals.get(r['id'], r.get('objetivo'))
        r['objetivo']=goal
        real=r.get('real')
        if real is not None and goal not in (None,0):
            r['alcance']=real/goal
            r['faltan']=max(0,goal-real)
        if r['id']=='1890' and real is not None and padron_len:
            r['cobertura']=real/padron_len
        out.append(r)
    return out
st.markdown("""<style>
/* Paleta clara con todos los caracteres en negro, incluso en widgets y avisos. */
:root {color-scheme:light;}
html, body, .stApp, .stApp * {color:#000000 !important;}
.stApp, [data-testid="stAppViewContainer"] {background:#f7f9fc !important;}
[data-testid="stSidebar"] {background:#f1f4f8 !important;}
.block-container {padding-top:1rem;max-width:1650px;}
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-primary"],
[data-testid="stDownloadButton"] button,
[data-testid="stFormSubmitButton"] button {
  background:#ffffff !important;border:1px solid #92a1b2 !important;
}
[data-testid="stTabs"] button, [data-testid="stTabs"] button * {
  color:#000000 !important;
}
[data-testid="stTabs"] button[aria-selected="true"] {background:#e8eef5 !important;}
[data-testid="stMetricValue"], [data-testid="stMetricLabel"],
[data-testid="stCaptionContainer"], [data-testid="stDataFrame"] * {
  color:#000000 !important;
}
[data-baseweb="select"] *, [data-baseweb="popover"] *,
[data-baseweb="tooltip"] *, [data-testid="stTooltipContent"] * {
  color:#000000 !important;
}
[data-baseweb="popover"], [data-baseweb="tooltip"],
[data-testid="stTooltipContent"] {background:#ffffff !important;}
</style>""",unsafe_allow_html=True)

@st.cache_data(ttl=300,show_spinner=False)
def drive_txt(file_id:str):
    urls=[('https://drive.google.com/uc',{'export':'download','id':file_id}),
          (f'https://drive.google.com/uc?export=download&id={file_id}',None)]
    failures=[]
    for url,params in urls:
        try:
            r=requests.get(url,params=params,timeout=90,allow_redirects=True)
            r.raise_for_status()
            data=r.content
            if len(data)<5000 or data[:1000].lower().find(b'<html')>=0:
                raise ValueError('Drive devolvió una página web, no el archivo TXT')
            return data
        except Exception as e:
            failures.append(str(e))
    try:
        import gdown
        with tempfile.TemporaryDirectory() as tmp:
            target=os.path.join(tmp,'venta.txt')
            downloaded=gdown.download(id=file_id,output=target,quiet=True,use_cookies=False)
            if not downloaded: raise ValueError('gdown no pudo acceder al archivo')
            data=Path(target).read_bytes()
            if len(data)<5000 or b'<html' in data[:1000].lower(): raise ValueError('Drive entregó HTML en vez de TXT')
            return data
    except Exception as e:
        failures.append(str(e))
    raise RuntimeError('No pude descargar el TXT desde Drive. '+ '; '.join(failures))

@st.cache_data(ttl=300,show_spinner=False)
def resolver_fuentes_mensuales(hoy:date):
    try:
        entries=fm.completar_inventario(fm.inventario_publico())
    except Exception as exc:
        # Conservar la operación actual aun cuando Google no permita listar
        # la carpeta; nunca usar este fallback para fingir meses futuros.
        entries=dict(fm.FALLBACK)
        return fm.fuentes_por_periodo(entries,hoy),str(exc)
    return fm.fuentes_por_periodo(entries,hoy),None


@st.cache_data(ttl=300,show_spinner=False)
def load_month(ym:tuple[int,int],vol_id:str|None,bul_id:str|None,current_ym:tuple[int,int]|None=None):
    if not vol_id and not bul_id:
        raise ValueError(f'No encuentro archivos para {fm.periodo_nombre(ym)} en Drive.')
    calendario=datetime.now(ZoneInfo('America/Argentina/Buenos_Aires'))
    cierre=ym!=(current_ym or (calendario.year,calendario.month))
    if vol_id and bul_id:
        vol=fm.filtrar_y_validar_mes(leer_tsv(drive_txt(vol_id)),ym)
        bul=fm.filtrar_y_validar_mes(leer_tsv(drive_txt(bul_id)),ym)
        ok,exp=validate_reconciliation(vol,bul)
        if not ok:
            raise ValueError('Los TXT del mismo mes no están sincronizados: '+exp)
        return vol,bul,False
    if cierre and vol_id and not bul_id:
        vol=fm.filtrar_y_validar_mes(leer_tsv(drive_txt(vol_id)),ym)
        return vol,fm.volumen_para_conteo(vol),True
    raise ValueError(f'Para calcular {fm.periodo_nombre(ym)} faltan los TXT de volumen y bultos.')


@st.cache_data(ttl=300,show_spinner=False)
def catalogo_combos_mes_cerrado(vol_id:str,ym:tuple[int,int]):
    """Nombres de combos del cierre anterior para reconocer COPIA en CHESS."""
    base=fm.filtrar_y_validar_mes(leer_tsv(drive_txt(vol_id)),ym)
    data=prepare(base)
    return data.loc[data['sku'].astype(str).str.fullmatch(r'900\d{3}'),['sku','descripcion']].drop_duplicates()


@st.cache_data(ttl=300, show_spinner=False)
def load_reporte_clientes():
    # Misma fuente de Drive, archivo XLSX. Nunca se guarda una copia de clientes en GitHub.
    return leer_reporte_clientes_xlsx(drive_txt(REPORTE_CLIENTES_ID))


def picture(k):
    path=BASE/'assets'/f'{k}.png'
    return 'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode('ascii') if path.exists() else ''


DECEMBER_PICTURES={
    'andes_ccc':('andes_origen',0),'andes_tbd':('andes_origen',1),'andes_vol':('andes_origen',2),
    'redbull':('redbull_h2oh_convivencia',0),'h2oh':('redbull_h2oh_convivencia',1),
    'convivencia':('redbull_h2oh_convivencia',2),
}


def fnum(v,decimals=0):
    if v is None or isinstance(v,float) and v!=v:return '—'
    if decimals or isinstance(v,float) and not v.is_integer():return f'{v:,.{max(decimals,1)}f}'.replace(',','X').replace('.',',').replace('X','.')
    return f'{v:,.0f}'.replace(',','.')


def vs_mes_html(k:str, comparacion:dict[str,dict]|None, fecha_referencia:date|None):
    """Comparativo acumulado por tarjeta. Un origen sin datos nunca se presenta como cero."""
    if not comparacion or k not in comparacion or fecha_referencia is None:
        return '<div class="vs-mtd"><span>VS MES ANTERIOR · SIN DATOS</span></div>'
    dato=comparacion[k]
    if dato.get('anterior') is None or dato.get('actual') is None:
        return '<div class="vs-mtd"><span>VS MES ANTERIOR · SIN DATOS</span></div>'
    anterior=dato['anterior'];actual=dato['actual'];delta=dato['delta']
    decimals=1 if k=='andes_vol' else 0
    delta_text=('+' if delta>0 else '')+fnum(delta,decimals)
    pct=('sin base %' if anterior==0 else '—') if dato['delta_pct'] is None else (
        ('+' if dato['delta_pct']>0 else '')+f"{dato['delta_pct']:.1%}".replace('.',','))
    advertencia=' · PROVISORIO' if dato.get('provisional') else ''
    return (f'<div class="vs-mtd"><span>VS {fecha_referencia:%d/%m/%Y}{advertencia}</span>'
            f'<strong>Anterior {fnum(anterior,decimals)} · MTD {fnum(actual,decimals)}</strong>'
            f'<strong>Δ {delta_text} ({pct})</strong></div>')


def cards_html(results,comparacion=None,fecha_referencia=None):
    out=[]
    for d in results:
        pct='—' if d['alcance'] is None else f'{d["alcance"]:.0%}'
        cov='—' if d['cobertura'] is None else f'{d["cobertura"]:.0%}'
        color='#b91c1c' if d['alcance'] is None or d['alcance']<0.8 else '#0f766e'
        progress=min(100,max(0,(d['alcance'] or 0)*100))
        cells=''.join(f'<div class="line"><span>{html.escape(label)}</span><strong class="{css}">{html.escape(str(value))}</strong></div>' for label,value,css in [
            ('Objetivo',fnum(d['objetivo'],1 if d['id']=='andes_vol' else 0),''),('Real parcial' if d.get('parcial') else 'Real',fnum(d['real'],1 if d['id']=='andes_vol' else 0),''),
            ('Alcance',pct,'attention'),('Faltan',fnum(d['faltan'],1 if d['id']=='andes_vol' else 0),''),('Cobertura',cov,'')])
        sprite=globals().get('DECEMBER_PICTURES',{}).get(d['id'])
        if sprite and 'andes_ccc' in globals().get('OBJETIVOS',{}):
            source,index=sprite
            media=(f'<div class="img sprite" role="img" aria-label="{html.escape(d["nombre"])}" '
                   f'style="background-image:url({picture(source)});background-position:{index*50}% 50%"></div>')
        else:
            image=picture(d['id'])
            media=f'<div class="img"><img src="{image}" alt="{html.escape(d["nombre"])}"/></div>' if image else '<div class="img"></div>'
        out.append(f'''<article class="card">{media}
        <div class="heading">{html.escape(d['nombre'])}</div><div class="stats">{cells}
        <div class="bar"><div style="width:{progress:.1f}%;background:{color}"></div></div>
        {vs_mes_html(d['id'],comparacion,fecha_referencia)}
        <p>{html.escape(d['estado'])}</p></div></article>''')
    return ''.join(out)

STYLE='''<style>*{box-sizing:border-box;color:#000}body{font:14px Arial,sans-serif;color:#000;background:transparent;margin:0}
.group-title{font-size:15px;line-height:1.25;margin:4px 0 10px;font-weight:700}
.group{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:12px;margin-bottom:18px}
.card{background:white;border:1px solid #dae1e9;border-radius:10px;overflow:hidden;min-width:0}
.img{height:95px;background:white;display:flex;align-items:center;justify-content:center;padding:7px}
.img img{height:auto;width:auto;max-height:82px;max-width:95%;object-fit:contain}
.img.sprite{height:125px;background-repeat:no-repeat;background-size:300% auto;padding:0}
.heading{background:#e9eef4;color:#000;text-align:center;font-weight:700;font-size:13px;min-height:42px;display:flex;align-items:center;justify-content:center;padding:6px}
.stats{padding:8px 11px}.line{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #e6edf2;padding:6px 0;font-size:13px;gap:6px}
.line strong{font-size:14px;color:#000}.line strong.attention{color:#000}
.bar{height:5px;border-radius:6px;background:#e7edf3;margin:10px 0 8px;overflow:hidden}.bar div{height:100%}
.vs-mtd{border-top:1px solid #dde5ee;padding-top:7px;margin-top:5px;display:flex;flex-direction:column;gap:2px;line-height:1.3;min-height:56px}
.vs-mtd span{font-size:10px;font-weight:700;color:#000}.vs-mtd strong{font-size:11px;color:#000;overflow-wrap:anywhere}
p{margin:0;min-height:27px;font-size:10px;color:#000}
@media(max-width:1050px){.group{display:flex;overflow-x:auto}.card{min-width:185px;flex:1}}</style>'''


def promotor_table_html(df: pd.DataFrame):
    color_map={
        'Ccc H2oh':'#6eb6ff','Ccc Red bull':'#9db2ff','Ccc Black':'#9db2ff','Ccc Stella Pure Gold':'#87d59d',
        'Ccc Michelob':'#2f8fef','Ccc 0.0':'#f0b4bd','Ccc Innovaciones Core':'#90d7a3','Ccc 269':'#90d7a3',
        'Ccc 1890 P1/P4':'#f3c66d','Ccc Latones':'#ffd166','Ccc Cervezas':'#c7d2fe','Tbd Ung':'#b7a6ff',
        'Ccc Brahma FT':'#f7aa85','Ccc Andes Origen':'#eeb667','Tbd Andes Origen':'#efcf8d',
        'Volumen Andes (hL)':'#d29b50','Conv. Pepsi & Black':'#83c7d8','Ccc Red Bull':'#9db2ff'
    }
    cols=list(df.columns)
    metric_cols=cols[1:]
    # Cada encabezado usa exactamente el PNG de la primera solapa.
    by_label={nombre:codigo for codigo,nombre in PROMOTOR_LABELS.items()}
    max_by_col={c:max(1,float(df.iloc[:-1][c].max()) if len(df)>1 else 1) for c in metric_cols}
    header_cells=[]
    for c in cols:
        codigo=by_label.get(c)
        if codigo:
            img=picture(codigo)
            image_tag=f'<img src="{img}" alt="{html.escape(c)}" />' if img else ''
            header_cells.append(f'<th><div class="head-content">{image_tag}<span>{html.escape(c)}</span></div></th>')
        else:
            header_cells.append(f'<th class="th-name">{html.escape(c)}</th>')
    head=''.join(header_cells)
    body=[]
    for _,row in df.iterrows():
        is_total=str(row['Promotores']).lower()=='totales'
        tds=[f"<td class='name{' total' if is_total else ''}'>{html.escape(str(row['Promotores']))}</td>"]
        for c in metric_cols:
            if pd.isna(row[c]):
                tds.append("<td class='metric'><span>Sin datos</span></td>")
                continue
            v=float(row[c])
            w=(v/max_by_col[c])*100 if max_by_col[c] else 0
            bar=color_map.get(c,'#cbd5e1')
            cls='metric total' if is_total else 'metric'
            shown=f'{v:.1f}'.replace('.',',') if c==PROMOTOR_LABELS.get('andes_vol') else f'{v:.0f}'
            tds.append(f"<td class='{cls}'><div class='cellbar'><div class='fill' style='width:{w:.1f}%;background:{bar}'></div><span>{shown}</span></div></td>")
        body.append('<tr>'+''.join(tds)+'</tr>')
    style='''<style>
    *{box-sizing:border-box;color:#000!important}
    body{margin:0;background:white;font-family:Arial,sans-serif}
    .prom-wrap{overflow-x:auto;max-width:100%;background:#fff;border:1px solid #cbd5e1}
    table.prom{border-collapse:collapse;min-width:1460px;width:100%;font-family:Arial,sans-serif;font-size:14px;background:white}
    table.prom th,table.prom td{border:1px solid #97a3b0;padding:0;color:#000!important}
    table.prom th{background:#edf1f6;color:#000!important;padding:5px 8px;text-align:center;font-weight:700;vertical-align:bottom}
    .head-content{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:3px;min-height:90px}
    .head-content img{width:110px;height:64px;object-fit:contain}
    .head-content span{display:block;min-height:30px;font-size:12px;line-height:1.2;color:#000!important}
    table.prom th.th-name{background:#dde4ec;vertical-align:bottom;padding-bottom:10px;min-width:108px}
    table.prom td.name{padding:6px 8px;background:#e9edf1;font-weight:600;white-space:nowrap;text-align:left}
    table.prom td.name.total{font-weight:700;background:#dce3ea}
    table.prom td.metric{min-width:115px;background:#f8fafc}
    table.prom td.metric.total{background:#efefef;font-weight:700}
    .cellbar{position:relative;height:28px;display:flex;align-items:center;justify-content:center;overflow:hidden}
    .cellbar .fill{position:absolute;left:2px;top:3px;bottom:3px;border-radius:0;opacity:.65}
    .cellbar span{position:relative;z-index:2;font-weight:700;color:#000!important}
    </style>'''
    html_table=style+"<div class='prom-wrap'><table class='prom'><thead><tr>"+head+"</tr></thead><tbody>"+''.join(body)+"</tbody></table></div>"
    return html_table

st.title('Distribuidora del Valle | Indicadores comerciales')
st.caption('Fuente: Drive · Mes corriente o cierre del mes anterior · Incluye combos conocidos · Padrón P1 + P4')
def cargar_padron_periodo(ym:tuple[int,int]):
    """Congela los padrones cerrados para no alterar coberturas históricas."""
    if ym == (2026, 10):
        return cargar_padron(BASE / 'clientes_p1_p4_2026_10.csv')
    if ym == (2026, 11):
        return cargar_padron(BASE / 'clientes_p1_p4_2026_11.csv')
    # Para meses futuros: el padrón actualizado manualmente del proyecto.
    return cargar_padron(BASE / 'clientes_p1_p4.csv')

hoy_ar=datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()
try:
    fuentes_calendario,_=resolver_fuentes_mensuales(hoy_ar)
    fuente_viva=fuentes_calendario[(hoy_ar.year,hoy_ar.month)]
    live_id=fuente_viva['volumen'] or fuente_viva['bultos']
    if not live_id:
        raise ValueError('No se encontro ventadiaria en Drive.')
    fecha_operativa=fm.fecha_periodo_ventas(leer_tsv(drive_txt(live_id)))
except Exception:
    st.error('No pude determinar el periodo de ventadiaria. Actualiza la pagina para reintentar la lectura de Drive.')
    st.stop()
current_ym=(fecha_operativa.year,fecha_operativa.month)
previous_ym=fm.mes_anterior(fecha_operativa)
period_options={'📈 Mes corriente · '+fm.periodo_nombre(current_ym):current_ym,
                '🔒 Mes anterior cerrado · '+fm.periodo_nombre(previous_ym):previous_ym}
with st.sidebar:
    st.header('Período de ventas')
    vista_label=st.radio('Vista',list(period_options),key='vista_mensual')
    selected_ym=period_options[vista_label]
    padron=cargar_padron_periodo(selected_ym)
    _ddv_motor.set_runtime_profile(selected_ym)
    if st.button('🔄 Actualizar desde Drive',use_container_width=True):
        drive_txt.clear(); resolver_fuentes_mensuales.clear(); load_month.clear()
        catalogo_combos_mes_cerrado.clear(); load_reporte_clientes.clear(); st.rerun()
    st.caption('Se leen automáticamente los nombres de los TXT en la carpeta de Drive, sin mezclar meses. La caché vence a los 5 minutos.')
    st.metric('Padrón P1 + P4', f'{len(padron):,}'.replace(',','.'))

copias_automaticas={}
copias_reconocidas=pd.DataFrame()
copias_por_revisar=pd.DataFrame()
error_referencia_copias=''
try:
    with st.spinner(f'Cargando {fm.periodo_nombre(selected_ym)} y clasificación de clientes desde Drive...'):
        fuentes,error_inventario=resolver_fuentes_mensuales(fecha_operativa)
        if error_inventario:
            st.warning('No se pudo listar automáticamente toda la carpeta de Drive. Se usan IDs de contingencia ya verificados. '
                       'Para próximos cierres es necesario poder consultar la carpeta. Detalle: '+error_inventario)
        periodo_fuente=fuentes[selected_ym]
        vol,bultos,cierre_parcial=load_month(selected_ym,periodo_fuente['volumen'],periodo_fuente['bultos'],current_ym)
        reporte_clientes=load_reporte_clientes()
        excluidos_people=clientes_clie_people(reporte_clientes)
        padron_activo=filtrar_padron_people(padron,excluidos_people)
        excluidos_p1p4=len(padron)-len(padron_activo)
        reporte_ok=True
    prep=prepare(bultos)
    fechas=prep['fecha'].dropna()
    if fechas.empty: raise ValueError('No se identificaron fechas de venta.')
    ultimo=fechas.max().date(); primero=fechas.min().date()
    minimo_mes,maximo_mes=fm.periodo_bounds(selected_ym)
    corte_default=ultimo
    if corte_default < primero: raise ValueError('No hay ventas válidas hasta el día seleccionado.')
    with st.sidebar:
        st.success(f'{fm.periodo_nombre(selected_ym)} · {len(bultos):,} registros'.replace(',','.'))
        st.caption(f'Ventas: {primero:%d/%m/%Y} al {ultimo:%d/%m/%Y}')
        if ultimo>hoy_ar: st.info('El periodo operativo sigue la ultima fecha facturada del archivo de venta.')
        periodo=st.date_input('Rango dentro del mes',value=(primero,corte_default),
                              min_value=minimo_mes,max_value=maximo_mes,key=f'rango_{selected_ym[0]}_{selected_ym[1]}')
    if isinstance(periodo,(tuple,list)) and len(periodo)==2:
        desde,hasta=periodo
    else:
        desde,hasta=primero,corte_default
    if desde>hasta: raise ValueError('El inicio del período es posterior al fin.')
    if cierre_parcial:
        st.warning('⚠️ **Cierre histórico provisional:** existe `ventadiaria '+fm.MES_NOMBRES[selected_ym[1]-1]+'.txt` '
                   'pero NO el archivo `ventadiaria bultos '+fm.MES_NOMBRES[selected_ym[1]-1]+'.txt`. '
                   'Los CCC/TBD se estiman con volúmenes e importes: los combos con volumen 0 se aproximan por signo del importe. '
                   'No se puede certificar el resultado ni mostrar bultos reales hasta guardar el TXT de bultos del mes cerrado.')
    if selected_ym==current_ym:
        st.caption('📈 **Avance del mes corriente:** solamente ventas de '+fm.periodo_nombre(current_ym)+'.')
    else:
        st.caption('🔒 **Cierre del mes anterior:** solamente ventas de '+fm.periodo_nombre(previous_ym)+'.')
    # Regla CHESS validada: todo combo que empieza con COPIA reutiliza el
    # desglose/familia del mismo nombre del mes anterior, cuando el cruce es único.
    # Se hace ANTES de calcular CCC y TBD; los nuevos códigos no afectan octubre.
    _ddv_motor.set_copy_aliases({})
    anterior_busqueda=fm.mes_anterior(date(selected_ym[0],selected_ym[1],1))
    cierre_anterior=fuentes.get(anterior_busqueda,{})
    if selected_ym==current_ym and cierre_anterior.get('volumen'):
        try:
            ref_mes_anterior=catalogo_combos_mes_cerrado(cierre_anterior['volumen'],anterior_busqueda)
            catalogo_componente=gc.leer_catalogo(BASE/'combo_componentes.csv')
            conocidos=set(_ddv_motor.COMBOS)|set(catalogo_componente['codigo'].map(gc.cod))
            copias_automaticas,copias_reconocidas,copias_por_revisar=gc.detectar_copias_mes(
                prep.loc[prep['fecha'].dt.date.between(desde,hasta)],ref_mes_anterior,conocidos)
            _ddv_motor.set_copy_aliases(copias_automaticas)
        except Exception as exc:
            error_referencia_copias=str(exc)
    elif selected_ym==current_ym:
        error_referencia_copias='No está disponible el archivo ventadiaria del mes anterior en Drive.'
    rows,detail,combos,xf=compute_sales(bultos,padron_activo,desde,hasta,excluir_clientes=excluidos_people,volumen=vol)
    rows=armonizar_rows_periodo(rows,selected_ym,len(padron_activo))
    detail=enriquecer_padron_1890(detail,reporte_clientes)
    valid_ok=True
    reporte_error=''
except Exception as e:
    st.error('No pude calcular los indicadores de '+fm.periodo_nombre(selected_ym)+': '+str(e))
    st.info('La vista del otro mes puede seguir funcionando. Se requiere REPORTE DE CLIENTES para excluir CLIE PEOPLE.')
    rows=[{'id':k,'nombre':NOMBRES[k],'objetivo':goal,'real':None,'alcance':None,'faltan':None,'cobertura':None,'estado':'SIN DATOS DE DRIVE'} for k,goal in OBJETIVOS.items()]
    rows=armonizar_rows_periodo(rows,selected_ym,len(padron))
    detail=None; combos=None; valid_ok=False; xf=None; ultimo=None; reporte_ok=False; reporte_error=""
    excluidos_people=set(); excluidos_p1p4=0; padron_activo=padron; cierre_parcial=False

# VS MTD: mismo número de día, mismos criterios comerciales del mes seleccionado.
# Para 1890 cada mes usa su padrón histórico, y CLIE PEOPLE se excluye de ambos.
comparacion_mtd={}
fecha_comparacion=None
comparacion_estado='Sin mes previo disponible'
comparacion_provisional=False
if valid_ok:
    try:
        inicio_mtd=date(selected_ym[0], selected_ym[1], 1)
        # La pantalla puede estar filtrada a un rango parcial; el VS siempre empieza el día 1.
        if desde>inicio_mtd:
            mtd_rows,_,_,_=compute_sales(bultos,padron_activo,inicio_mtd,hasta,
                                         excluir_clientes=excluidos_people,volumen=vol)
        else:
            mtd_rows=rows
        ym_referencia=cm.mes_previo(selected_ym)
        inicio_ref,fin_ref=cm.rango_referencia(selected_ym,hasta)
        referencia_fuentes=fuentes.get(ym_referencia)
        if referencia_fuentes and referencia_fuentes.get('volumen'):
            ref_vol,ref_bultos,ref_provisional=load_month(
                ym_referencia,referencia_fuentes.get('volumen'),referencia_fuentes.get('bultos'),current_ym)
            ref_padron=cargar_padron_periodo(ym_referencia)
            ref_padron=filtrar_padron_people(ref_padron,excluidos_people)
            # Deliberadamente NO cambiar set_runtime_profile: Pepsi Black y CCC 269
            # deben contrastarse con las mismas familias en el mes anterior.
            ref_rows,_,_,_=compute_sales(ref_bultos,ref_padron,inicio_ref,fin_ref,
                                         excluir_clientes=excluidos_people,volumen=ref_vol)
            comparacion_mtd=cm.variaciones(mtd_rows,ref_rows,provisional=ref_provisional)
            fecha_comparacion=fin_ref
            comparacion_provisional=ref_provisional
            comparacion_estado=('Provisional: falta el TXT histórico de bultos' if ref_provisional
                                else 'Fuentes verificadas')
        else:
            comparacion_estado='No hay ventas del mes anterior disponibles en Drive'
    except Exception as error_vs:
        # El histórico nunca debe bloquear los resultados actuales.
        comparacion_mtd={};fecha_comparacion=None
        comparacion_estado='No se pudo calcular el mes anterior: '+str(error_vs)

# La alerta no agrega solapas: permanece visible arriba de los tres tableros.
if valid_ok:
    try:
        catalogo_actual=gc.leer_catalogo(BASE/'combo_componentes.csv')
        codigos_catalogados=set(catalogo_actual['codigo'].map(gc.cod))
        codigos_conocidos=set(_ddv_motor.COMBOS)|codigos_catalogados
        ventas_alerta=prep.loc[prep['fecha'].dt.date.between(desde,hasta)].copy()
        if error_referencia_copias:
            st.warning('No pude comprobar las copias del mes anterior. Podrían mostrarse como pendientes. '+error_referencia_copias)
        if not copias_reconocidas.empty:
            st.success(f'✅ {len(copias_reconocidas)} combos COPIA reconocidos automáticamente por su original del mes anterior. Ya se incluyen en los CCC/TBD correspondientes.')
            with st.expander('🔁 Ver equivalencias automáticas de combos COPIA'):
                copias_ver=copias_reconocidas.copy()
                umap=_ddv_motor.obtener_componentes_ung()
                catalogados=set(catalogo_actual['codigo'])
                copias_ver['SKU UNG heredados']=copias_ver['Código copia'].map(lambda x:len(umap.get(x,())))
                copias_ver['Detalle']=copias_ver['Combo original'].map(
                    lambda source:'Desglose de SKU en catálogo' if source in catalogados or source in _ddv_motor.COMBO_UNG_SKUS
                    else 'Familia comercial identificada; componentes por verificar')
                st.dataframe(copias_ver,use_container_width=True,hide_index=True)
                st.caption('Las copias heredan la clasificación del código original; no se crean SKU ficticios ni se duplica el cliente.')
        if not copias_por_revisar.empty:
            st.warning(f'Hay {len(copias_por_revisar)} combos COPIA cuyo origen no se pudo identificar con seguridad. Revisalos manualmente.')
            with st.expander('Ver copias que requieren validación'):
                st.dataframe(copias_por_revisar,use_container_width=True,hide_index=True)
        combos_nuevos=gc.combos_sin_catalogar(ventas_alerta,codigos_conocidos)
        if not combos_nuevos.empty:
            cantidad=len(combos_nuevos)
            st.warning(f'⚠️ **{cantidad} combo(s) nuevos sin clasificar en la venta diaria.** '
                       'Pueden estar afectando CCC o TBD. Abrí **Registrar composición de combos** para cargar sus SKU.')
            with st.sidebar:
                st.warning(f'⚠️ {cantidad} combo(s) sin clasificar. Revisá el catálogo en la pantalla principal.')
        else:
            st.success('Catálogo de combos: no hay códigos nuevos sin clasificar en el período seleccionado.',icon='✅')
        codigos_vendidos=ventas_alerta.loc[ventas_alerta['sku'].astype(str).str.fullmatch(r'900\d{3}'),'sku'].unique().tolist()
        descripciones_combos=ventas_alerta.loc[ventas_alerta['sku'].isin(codigos_vendidos)].sort_values('fecha').drop_duplicates('sku',keep='last').set_index('sku')['descripcion'].to_dict()
        codigos_nuevos=combos_nuevos['Código combo'].tolist()
        opciones=codigos_nuevos+sorted(set(codigos_vendidos)-set(codigos_nuevos))
        with st.expander('🧩 Registrar composición de combos · detección automática y carga manual',expanded=bool(codigos_nuevos)):
            st.caption('Los combos que comienzan con COPIA se asocian al original de igual nombre del mes anterior y no requieren una carga nueva. '
                       'El resto sigue sujeto a revisión. La detección examina todos los combos vendidos, pero los indicadores excluyen CLIE PEOPLE.')
            if not combos_nuevos.empty:
                st.dataframe(combos_nuevos,use_container_width=True,hide_index=True)
            if opciones:
                codigo_editar=st.selectbox('Combo para completar o revisar',opciones,
                    format_func=lambda k:f'{"⚠️ NUEVO · " if k in codigos_nuevos else ""}{k} · {descripciones_combos.get(k, "Combo")}',key='combo_edicion_codigo')
                anteriores=catalogo_actual.loc[catalogo_actual['codigo'].eq(codigo_editar)]
                sugerencia=', '.join(anteriores['articulo_componente'].tolist()) if not anteriores.empty else ''
                listado_skus=st.text_area('SKU que contiene el combo (separados por coma o salto de línea)',
                    value=sugerencia,key=f'combo_skus_{codigo_editar}',placeholder='Ejemplo: 49807, 47707')
                if st.button('1. Preparar componentes',key='preparar_combo',use_container_width=True):
                    try:
                        referencia=gc.referencia_articulos(prep)
                        st.session_state['combo_borrador']=gc.borrador_filas(codigo_editar,listado_skus,referencia,catalogo_actual)
                        st.session_state['combo_borrador_codigo']=codigo_editar
                    except ValueError as err:st.error(str(err))
                if st.session_state.get('combo_borrador_codigo')==codigo_editar:
                    st.caption('Revisá nombre, unidad de negocio, marca, calibre y división. '
                               'Esos campos determinan a qué CCC/TBD aporta cada SKU.')
                    editado=st.data_editor(st.session_state['combo_borrador'],hide_index=True,
                        disabled=['codigo','articulo_componente'],use_container_width=True,
                        num_rows='fixed',key=f'componentes_editor_{codigo_editar}')
                    try:
                        referencia=gc.referencia_articulos(prep)
                        nuevo=gc.construir_filas(codigo_editar, listado_skus, referencia,editado)
                        hay_antes=not anteriores.empty
                        if codigo_editar in _ddv_motor.COMBO_UNG_SKUS:
                            verificados=set(_ddv_motor.COMBO_UNG_SKUS[codigo_editar])
                            enviados=set(nuevo.loc[nuevo['unidad_negocio'].map(_ddv_motor.canon).eq('UNG'),'articulo_componente'])
                            if verificados != enviados:
                                raise ValueError('Este combo tiene un desglose UNG verificado en el motor. No se puede reemplazar con SKU contradictorios.')
                        catalogo_resultante=gc.fusionar_catalogo(catalogo_actual,nuevo,reemplazar=hay_antes)
                        salida=gc.csv_catalogo(catalogo_resultante)
                        st.info(f'Validación: {len(nuevo)} SKU para el combo {codigo_editar}. '
                                'Se contarán automáticamente según sus familias cuando el catálogo actualizado esté activo.')
                        st.download_button('Descargar combo_componentes.csv actualizado',
                            salida,file_name='combo_componentes.csv',mime='text/csv',key=f'catalogo_descargar_{codigo_editar}')
                        st.caption('Si no configuraste el guardado automático, subí este CSV a la raíz del repositorio '
                                   'reemplazando el archivo anterior y confirmá con Commit changes.')
                        try:
                            secretos=st.secrets
                            token=str(secretos.get('GITHUB_TOKEN',''))
                            pin_configurado=str(secretos.get('COMBO_EDITOR_PIN',''))
                            github_repo=str(secretos.get('GITHUB_REPO','tomasddv/caffitastream'))
                            github_branch=str(secretos.get('GITHUB_BRANCH','main'))
                        except Exception:
                            token='';pin_configurado='';github_repo='tomasddv/caffitastream';github_branch='main'
                        if token and pin_configurado:
                            pin=st.text_input('PIN de administrador para guardar en GitHub',type='password',key='combo_pin')
                            if st.button('2. Guardar composición permanentemente en GitHub',type='primary',key='combo_guardar'):
                                aprobado,_=gc.permisos_edicion(secretos,pin)
                                if not aprobado:st.error('PIN incorrecto. No se guardaron cambios.')
                                else:
                                    try:
                                        link=gc.guardar_csv_github(salida,token,github_repo,github_branch,
                                            original=(BASE/'combo_componentes.csv').read_bytes())
                                        st.success('Composición guardada en GitHub. Streamlit Cloud actualizará la app con el nuevo catálogo.')
                                        st.markdown(f'[Ver commit en GitHub]({link})')
                                        st.session_state.pop('combo_borrador',None)
                                        st.session_state.pop('combo_borrador_codigo',None)
                                    except Exception as err:st.error('Error al guardar en GitHub: '+str(err))
                        else:
                            st.info('Guardado permanente en un clic: configurá GITHUB_TOKEN y COMBO_EDITOR_PIN '
                                    'en Settings → Secrets de Streamlit Cloud. Se mantiene disponible la descarga manual del CSV.')
                    except (ValueError,KeyError) as err:
                        st.error('No se puede guardar este desglose: '+str(err))
            else:st.info('No aparecen combos vendidos en este período.')
    except Exception as err:
        st.error('No se pudo revisar el catálogo de combos: '+str(err))

tab_general, tab_promotor, tab_ranking = st.tabs(['📊 Indicadores generales','👥 CCC y TBD por promotor','🏆 Ranking'])

with tab_general:
    st.caption('**VS mes anterior · mismo día:** acumulado desde el día 1 de cada mes, usando la misma definición comercial. El padrón de 1890 corresponde a cada mes histórico.')
    if valid_ok and comparacion_provisional:
        st.warning('VS mes anterior **provisorio**: no existe `ventadiaria bultos octubre.txt` en Drive. La referencia usa ventas por volumen y puede diferir del cierre auditado.')
    elif valid_ok and not comparacion_mtd:
        st.info('VS mes anterior sin datos: '+comparacion_estado)
    if selected_ym==(2026,12):
        by_id={row['id']:row for row in rows}
        sections=(('Indicadores principales',[by_id[k] for k in ('cervezas','core','pure_gold','brahma_ft')]),
                  ('Bonus Andes Origen',[by_id[k] for k in ('andes_ccc','andes_tbd','andes_vol')]),
                  ('Red Bull, H2OH! y convivencia',[by_id[k] for k in ('redbull','h2oh','convivencia')]))
        cards=(f'<h2 class="group-title">{title}</h2>'
               +f'<div class="group" style="--n:{len(items)}">'
               +cards_html(items,comparacion_mtd,fecha_comparacion)+'</div>' for title,items in sections)
        cards_height=1700
    else:
        cards=('<div class="group" style="--n:3">'+cards_html(rows[:3],comparacion_mtd,fecha_comparacion)+'</div>',
               '<div class="group" style="--n:7">'+cards_html(rows[3:],comparacion_mtd,fecha_comparacion)+'</div>')
        cards_height=805
    components.html(STYLE+''.join(cards),height=cards_height,scrolling=True)
    if valid_ok:
        st.caption(f'Exclusión automática: {len(excluidos_people)} clientes CLIE PEOPLE fuera de TODOS los indicadores; {excluidos_p1p4} pertenecían al padrón P1/P4. Objetivos comerciales del período seleccionado.')
        summary=pd.DataFrame(rows)
        st.caption(f'Período: **{fm.periodo_nombre(selected_ym)}** · Selección: **{desde:%d/%m/%Y} al {hasta:%d/%m/%Y}** · {len(xf):,} registros evaluados'.replace(',','.'))
        if selected_ym==(2026,12):
            if by_id['andes_vol'].get('parcial'):
                pending_codes=', '.join(by_id['andes_vol']['combos_pendientes'])
                st.warning('Volumen Andes parcial: incluye HL directos y combos validados. Falta confirmar el aporte de los combos '+pending_codes+'. El volumen mostrado no es el total definitivo.')
            with st.expander('Auditoria de clientes y SKU Andes Origen'):
                andes_pairs=_ddv_motor.detalle_andes(xf)
                customer_names=reporte_clientes[['cliente_codigo','razon_social_reporte']].rename(
                    columns={'cliente_codigo':'cliente','razon_social_reporte':'Cliente'})
                andes_audit=andes_pairs.merge(customer_names,on='cliente',how='left',validate='many_to_one').rename(
                    columns={'cliente':'Codigo cliente','sku':'SKU Andes'})
                st.caption('CCC: clientes unicos. TBD: combinaciones unicas de cliente y SKU Andes con compra neta positiva. Incluye componentes confirmados de combos.')
                st.dataframe(andes_audit,use_container_width=True,hide_index=True)
                st.download_button('Descargar clientes y SKU Andes',
                    data=andes_audit.to_csv(index=False,sep=';').encode('utf-8-sig'),
                    file_name=f'auditoria_andes_{hasta:%Y%m%d}.csv',mime='text/csv')
        st.subheader('Seguimiento y detalle')
        resumen_vista=summary[['nombre','objetivo','real','alcance','faltan','cobertura','estado']].copy()
        resumen_vista['MTD hasta corte']=None
        resumen_vista['Mes anterior mismo día']=None
        resumen_vista['Variación vs mes anterior']=None
        resumen_vista['Variación %']=None
        for idx,row in summary.iterrows():
            dato=comparacion_mtd.get(row['id'])
            if dato and dato['actual'] is not None and dato['anterior'] is not None:
                resumen_vista.at[idx,'MTD hasta corte']=dato['actual']
                resumen_vista.at[idx,'Mes anterior mismo día']=dato['anterior']
                resumen_vista.at[idx,'Variación vs mes anterior']=dato['delta']
                resumen_vista.at[idx,'Variación %']=(f"{dato['delta_pct']:+.1%}".replace('.',',')
                    if dato['delta_pct'] is not None else 'Sin base')
        for campo in ['alcance','cobertura']:
            resumen_vista[campo]=resumen_vista[campo].map(lambda v:f'{v:.1%}' if pd.notna(v) else '—')
        st.dataframe(resumen_vista,use_container_width=True,hide_index=True)
        st.download_button('Descargar indicadores CSV',resumen_vista.to_csv(index=False).encode('utf-8-sig'),file_name='ddv_indicadores_con_vs_mensual.csv',mime='text/csv')

        # Conciliación comprobable por comprador: la tabla usa exactamente las
        # mismas máscaras y netos que el motor general, sin otros KPI ni nuevas solapas.
        with st.expander('Auditoría CCC Red Bull y H2OH! · clientes, SKU y combos' if selected_ym==(2026,12) else 'Auditoría CCC BLACK y H2OH! · clientes, SKU y combos'):
            st.caption('Mismo rango que los KPI generales. CLIE PEOPLE excluidos. Un cliente suma 1 si su volumen neto de la familia es positivo; devoluciones incluidas. Los combos aparecen por código, y las copias heredan la familia del original confirmado.')
            nombre_negro=nombres_periodo(selected_ym)['redbull']
            indicador_auditar=st.selectbox('Indicador', [nombre_negro,'CCC H2OH!'],key='auditoria_ccc_categoria')
            k_auditar='redbull' if indicador_auditar==nombre_negro else 'h2oh'
            flags_auditar,combos_auditar=_ddv_motor.mask_por_indicador(xf)
            detalle_auditado=xf.loc[
                flags_auditar[k_auditar] & xf['cliente'].ne(''),
                ['cliente','sku','descripcion','promotor','bultos']
            ].copy()
            detalle_auditado['Origen']=detalle_auditado['sku'].str.match(r'^900\d{3}$').map(
                {True:'Combo', False:'SKU directo'})
            clientes_netos=detalle_auditado.groupby('cliente')['bultos'].sum()
            compradores_validos=set(clientes_netos[clientes_netos.gt(0)].index)
            detalle_auditado=detalle_auditado.loc[detalle_auditado['cliente'].isin(compradores_validos)]
            detalle_auditado=(detalle_auditado.groupby(
                ['cliente','sku','descripcion','promotor','Origen'],as_index=False)['bultos'].sum())
            detalle_auditado['Neto de la familia por cliente']=detalle_auditado['cliente'].map(clientes_netos)
            fantasia=reporte_clientes.set_index('cliente_codigo')['nombre_fantasia'].to_dict()
            detalle_auditado['Nombre de fantasía']=detalle_auditado['cliente'].map(fantasia).fillna('Sin dato en reporte')
            detalle_auditado=detalle_auditado.rename(columns={
                'cliente':'Código cliente','sku':'Código SKU / combo',
                'descripcion':'Descripción','promotor':'Promotor','bultos':'Bultos netos línea'})
            visible=['Código cliente','Nombre de fantasía','Promotor','Código SKU / combo',
                     'Descripción','Origen','Bultos netos línea','Neto de la familia por cliente']
            detalle_auditado=detalle_auditado[visible].sort_values(['Código cliente','Código SKU / combo'])
            real_tarjeta=next(r['real'] for r in rows if r['id']==k_auditar)
            st.metric('Clientes únicos con compra neta positiva',len(compradores_validos))
            if len(compradores_validos)!=real_tarjeta:
                st.error('La auditoría no coincide con la tarjeta: revisá el motor antes de usar este resultado.')
            st.dataframe(detalle_auditado,use_container_width=True,hide_index=True,height=350)
            st.download_button('📥 Descargar compradores y SKU para auditar',
                detalle_auditado.to_csv(index=False).encode('utf-8-sig'),
                file_name=f'auditoria_ccc_{k_auditar}_{selected_ym[0]}_{selected_ym[1]:02d}.csv',
                mime='text/csv',key='csv_auditoria_black_h2oh')

        solo_269=selected_ym>=(2026,11)
        core_titulo='CCC 269' if solo_269 else 'Innovaciones Core · Brahma y Quilmes 269 cc + Brahma FT'
        core_caption=('Real = clientes únicos con compra neta positiva de Brahma y Quilmes 269 cc. Un mismo cliente cuenta una sola vez, aunque compre varios SKU y bultos.' if solo_269 else 'Real = clientes únicos con compra neta positiva de cualquier innovación. Un mismo cliente cuenta una sola vez, aunque compre varios SKU y bultos.')
        st.subheader(core_titulo)
        st.caption(core_caption)
        innov_pares, innov_resumen, innov_pendientes=detalle_innovaciones(xf)
        if solo_269:
            innov_pares=innov_pares[innov_pares['familia'].str.contains('269',regex=False,na=False)]
            innov_resumen=innov_resumen[innov_resumen['familia'].str.contains('269',regex=False,na=False)]
            innov_pendientes=innov_pendientes[innov_pendientes['descripcion'].str.contains(r'\b269\b',regex=True,na=False)]
        c1,c2,c3=st.columns(3)
        compradores_core_actual=compradores_innovaciones_core(xf)
        c1.metric('Clientes compradores 269' if solo_269 else 'Clientes compradores de innovaciones',len(compradores_core_actual))
        goals_actual=objetivos_periodo(selected_ym,len(padron_activo))
        c2.metric('Objetivo comercial',goals_actual['core'])
        c3.metric('Alcance',f'{len(compradores_core_actual) / goals_actual["core"]:.1%}')
        st.dataframe(innov_resumen.rename(columns={'familia':'Producto','clientes':'Clientes','skus':'SKU distintos vendidos'}),use_container_width=True,hide_index=True)
        st.caption('El CCC también incluye los combos reconocidos por familia. Los componentes desconocidos no se atribuyen a SKU individuales.')
        with st.expander('Ver y descargar detalle de innovaciones por cliente y SKU'):
            st.dataframe(innov_pares,use_container_width=True,hide_index=True)
            st.download_button('Descargar clientes / SKU Innovaciones',innov_pares.to_csv(index=False).encode('utf-8-sig'),file_name='innovaciones_core_clientes_sku.csv',mime='text/csv')
            if not innov_pendientes.empty:
                st.warning('Hay combos relacionados con innovaciones cuyo desglose SKU no está confirmado. No se atribuyen productos sin evidencia.')
                st.dataframe(innov_pendientes,use_container_width=True,hide_index=True)
                st.download_button('Descargar combos de innovación por revisar',innov_pendientes.to_csv(index=False).encode('utf-8-sig'),file_name='innovaciones_core_combos_pendientes.csv',mime='text/csv')

        st.subheader('TBD UNG · SKU distintos por cliente')
        st.caption('Cada par cliente + código SKU de UNG suma 1 en el período, sin importar los bultos. Un SKU repetido, comprado directo o en combos documentados, se cuenta una sola vez.')
        tbd_pares, tbd_pendientes=detalle_tbd_ung(xf)
        k1,k2,k3=st.columns(3)
        k1.metric('TBD UNG calculado',f'{len(tbd_pares):,}'.replace(',','.'))
        k2.metric('Clientes compradores UNG',int(tbd_pares['cliente'].nunique()))
        k3.metric('Combos pendientes de desglose',int(len(tbd_pendientes)))
        with st.expander('Ver detalle cliente + SKU, y combos sin composición confirmada'):
            st.dataframe(tbd_pares,use_container_width=True,hide_index=True)
            st.download_button('Descargar cliente–SKU UNG',tbd_pares.to_csv(index=False).encode('utf-8-sig'),file_name='tbd_ung_cliente_sku.csv',mime='text/csv')
            if not tbd_pendientes.empty:
                st.warning('El Real de TBD UNG es parcial: estos combos contienen UNG pero todavía no tienen códigos componentes confirmados. No se los calcula como un SKU ficticio.')
                st.dataframe(tbd_pendientes,use_container_width=True,hide_index=True)
                st.download_button('Descargar combos UNG pendientes',tbd_pendientes.to_csv(index=False).encode('utf-8-sig'),file_name='tbd_ung_combos_pendientes.csv',mime='text/csv')

        st.subheader('1890 · P1 y P4 | Gestión por promotor')
        a,b,c=st.columns(3)
        a.metric('Clientes P1/P4 elegibles',len(padron_activo))
        b.metric('Compraron 1890',int(detail['estado_1890'].eq('Compró').sum()))
        c.metric('No compraron 1890',int(detail['estado_1890'].eq('No compró').sum()))
        st.caption(f'CLIE PEOPLE excluidos del padrón: {excluidos_p1p4}. Compras: TXT de {fm.periodo_nombre(selected_ym)}. Fantasía, subcanal y promotor: REPORTE DE CLIENTES de Drive.')
        if reporte_ok:
            sin_cruce=int(detail['estado_cruce'].eq('No figura en reporte').sum())
            sin_promotor=int(detail['promotor'].eq('Sin asignar').sum())
            if sin_cruce or sin_promotor:
                st.warning(f'Reporte de clientes: {len(detail)-sin_cruce} de {len(detail)} clientes vinculados. '
                           f'{sin_cruce} sin coincidencia y {sin_promotor} sin promotor asignado. '
                           'Estos clientes permanecen visibles para revisión.')
            # Filtros independientes del resultado comercial, sin modificar el Real general.
            promotores=['Todos']+sorted(detail['promotor'].dropna().unique().tolist(),
                                       key=lambda v:(v=='Sin asignar',v.casefold()))
            col_filtro1,col_filtro2=st.columns(2)
            with col_filtro1:
                promotor_1890=st.selectbox('Promotor asignado', promotores, key='p1p4_filtro_promotor')
            with col_filtro2:
                estado_1890=st.selectbox('Estado de compra 1890', ['Todos','No compró','Compró'],key='p1p4_filtro_compra')
            listado=detail.copy()
            if promotor_1890!='Todos':
                listado=listado[listado['promotor'].eq(promotor_1890)]
            if estado_1890!='Todos':
                listado=listado[listado['estado_1890'].eq(estado_1890)]
            ver=listado.rename(columns={
                'cliente_codigo':'Código de cliente', 'nombre_fantasia':'Nombre de fantasía',
                'razon_social':'Razón social', 'promotor':'Promotor', 'ruta_venta':'Ruta',
                'estado_1890':'Estado 1890', 'bultos_neto_1890':('Volumen neto 1890 (hL; provisional)' if cierre_parcial else 'Bultos netos 1890'),
                'estado_cruce':'Coincidencia con reporte',
            })
            cantidad_col='Volumen neto 1890 (hL; provisional)' if cierre_parcial else 'Bultos netos 1890'
            visible=[c for c in ['Código de cliente','Nombre de fantasía','Razón social',
                       'Promotor','Ruta','Estado 1890',cantidad_col,'Coincidencia con reporte'] if c in ver.columns]
            ver=ver[visible].sort_values(['Promotor','Estado 1890','Nombre de fantasía'],kind='stable')
            f1,f2,f3=st.columns(3)
            f1.metric('Clientes filtrados',len(ver))
            f2.metric('Compraron',int(listado['estado_1890'].eq('Compró').sum()))
            f3.metric('Pendientes de compra',int(listado['estado_1890'].eq('No compró').sum()))
            st.dataframe(ver,use_container_width=True,hide_index=True,height=400)
            nombre_seguro=re.sub(r'[^a-z0-9]+','_',promotor_1890.lower()).strip('_') if promotor_1890!='Todos' else 'todos'
            cdesc1,cdesc2=st.columns(2)
            with cdesc1:
                st.download_button('📥 Descargar listado filtrado',ver.to_csv(index=False).encode('utf-8-sig'),
                    file_name=f'1890_p1_p4_{nombre_seguro}.csv',mime='text/csv',key='1890_descargar_filtrado')
            pendientes=listado[listado['estado_1890'].eq('No compró')].copy().rename(columns={
                'cliente_codigo':'Código de cliente','nombre_fantasia':'Nombre de fantasía',
                'razon_social':'Razón social','promotor':'Promotor','ruta_venta':'Ruta',
                'estado_1890':'Estado 1890','estado_cruce':'Coincidencia con reporte',
            })
            cols_pend=[c for c in ['Código de cliente','Nombre de fantasía','Razón social','Promotor','Ruta',
                                   'Estado 1890','Coincidencia con reporte'] if c in pendientes.columns]
            with cdesc2:
                st.download_button('📥 Descargar solo los que NO compraron',pendientes[cols_pend].to_csv(index=False).encode('utf-8-sig'),
                    file_name=f'1890_p1_p4_pendientes_{nombre_seguro}.csv',mime='text/csv',key='1890_descargar_pendientes')
            with st.expander('Resumen de compra 1890 por promotor'):
                resumen_1890=(detail.groupby(['promotor','estado_1890']).size().unstack(fill_value=0)
                              .reindex(columns=['Compró','No compró'],fill_value=0).reset_index())
                resumen_1890['Total']=resumen_1890['Compró']+resumen_1890['No compró']
                resumen_1890['Cobertura']=resumen_1890['Compró'].div(resumen_1890['Total'].replace(0,pd.NA))
                st.dataframe(resumen_1890,use_container_width=True,hide_index=True)
                st.download_button('Descargar resumen por promotor',resumen_1890.to_csv(index=False).encode('utf-8-sig'),
                                   file_name='1890_resumen_por_promotor.csv',mime='text/csv',key='1890_descargar_resumen')
        else:
            st.error('No se pudo leer REPORTE DE CLIENTES desde Drive: '+reporte_error)
            st.info('La cobertura de 1890 sigue calculada desde las ventas, pero se suspende el filtro por promotor hasta poder verificar la asignación de clientes.')
            with st.expander('Ver listado sin asignación de promotores'):
                st.dataframe(detail,use_container_width=True,hide_index=True)
        with st.expander('Auditoría de combos incluidos y pendientes'):
            st.caption('Un cliente que compró dos combos con el mismo producto cuenta UNA vez por indicador. El producto de un combo puede aportar a múltiples indicadores. La composición incompleta no se supone.')
            st.dataframe(combos,use_container_width=True,hide_index=True)
            st.download_button('Descargar auditoría de combos',combos.to_csv(index=False).encode('utf-8-sig'),file_name='combos_ddv_revision.csv',mime='text/csv')
        if tbd_pendientes.empty:
            st.success('TBD UNG: los combos reconocidos como UNG que tuvieron ventas están desglosados. Revisá también los combos de familia desconocida en la auditoría.')
        else:
            st.warning(f'TBD UNG parcial: faltan composiciones SKU de {len(tbd_pendientes)} combos vendidos durante el período seleccionado.')
        st.info('Validaciones comerciales todavía abiertas: Brahma FT se reconoce por nombre/sabor hasta confirmar sus códigos, y los combos de 1890 requieren composición específica si aparecen. La cobertura de otros indicadores no tiene universo oficial definido. Un combo nuevo que aparezca en Drive puede requerir validar su composición en CHESS.')
    else:
        st.caption('Los objetivos se muestran aun cuando Google Drive no esté disponible.')

INDICADORES_PROMOTORES=list(OBJETIVOS)

with tab_promotor:
    st.subheader('CCC y TBD por promotor')
    st.caption('Indicadores sin CLIE PEOPLE · CCC = clientes únicos con compra · TBD = pares cliente–SKU únicos · Volumen en hL. Ventas desde Google Drive.')
    if valid_ok:
        vol_preparado=prepare(vol)
        vol_visible=vol.loc[vol_preparado['fecha'].dt.date.between(desde,hasta) & ~vol_preparado['cliente'].isin(excluidos_people)].copy()
        matriz=promotor_breakdown(xf, INDICADORES_PROMOTORES, padron_activo, volumen=vol_visible)
        altura=max(440,min(990,140+34*(len(matriz)+1)))
        components.html(promotor_table_html(matriz), height=altura, scrolling=True)
        with st.expander('Ver tabla accesible y descargar CSV'):
            st.dataframe(matriz,use_container_width=True,hide_index=True)
        st.download_button('Descargar KPI por promotor',matriz.to_csv(index=False).encode('utf-8-sig'),file_name='ddv_indicadores_por_promotor.csv',mime='text/csv',key='csv_10_promotores')
        st.caption('La fila Totales representa los clientes y SKU únicos de toda la distribuidora (coincide con los indicadores generales). Si un cliente compra con varios promotores, la suma de filas puede ser mayor. Los combos sin composición SKU confirmada no se suman al TBD.')
    else:
        st.info('Sin datos de Drive no se puede construir la vista por promotor.')

with tab_ranking:
    st.subheader('Ranking de promotores')
    st.caption('Ranking sin clientes CLIE PEOPLE. Usa los mismos cálculos y período que la tabla por promotor.')
    if valid_ok:
        indicador_rank=st.selectbox('Indicador del ranking',INDICADORES_PROMOTORES,format_func=lambda k:PROMOTOR_LABELS.get(k,NOMBRES.get(k,k)),index=0,key='seleccion_ranking')
        col_indicador=PROMOTOR_LABELS.get(indicador_rank,NOMBRES.get(indicador_rank,indicador_rank))
        seleccion=matriz[['Promotores',col_indicador]].copy() if 'matriz' in locals() else promotor_breakdown(xf,[indicador_rank],padron_activo)
        seleccion=seleccion.loc[~seleccion['Promotores'].isin(['Totales','Sin promotor'])].copy()
        seleccion=seleccion.dropna(subset=[col_indicador])
        seleccion=seleccion.sort_values([col_indicador,'Promotores'],ascending=[False,True],kind='stable').reset_index(drop=True)
        seleccion.insert(0,'Posición',seleccion[col_indicador].rank(method='min',ascending=False).astype(int))
        seleccion=seleccion.rename(columns={col_indicador:'Resultado'})
        if not seleccion.empty:
            st.dataframe(seleccion,use_container_width=True,hide_index=True,column_config={
                'Posición':st.column_config.NumberColumn('Puesto',format='%d'),
                'Promotores':st.column_config.TextColumn('Promotor'),
                'Resultado':st.column_config.ProgressColumn('Resultado',min_value=0,max_value=max(1,float(seleccion['Resultado'].max())),format='%.1f' if indicador_rank=='andes_vol' else '%d'),
            })
            st.download_button('Descargar ranking CSV',seleccion.to_csv(index=False).encode('utf-8-sig'),file_name=f'ddv_ranking_{indicador_rank}.csv',mime='text/csv',key='csv_ranking')
        else:
            st.info('El período no contiene promotores con ventas identificadas.')
        if indicador_rank=='ung' and not detalle_tbd_ung(xf)[1].empty:
            st.warning('TBD UNG es parcial: hay combos vendidos sin desglosar en SKU.')
        st.caption('Los puestos se asignan según resultado descendente: los empates comparten posición. No se aplican objetivos por promotor porque solo tenemos objetivos generales de distribuidora.')
    else:
        st.info('Para armar el ranking es necesario conectar las ventas de Drive.')
