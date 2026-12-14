"""Motor de indicadores DDV: columnas fijas del export real de CHESS (sin mapeo manual).

Los KPI no definidos comercialmente se muestran como no validados, nunca como cero.
Los combos aportan a varios KPI cuando la composición conocida confirma producto.
"""
from __future__ import annotations
from pathlib import Path
import re
import unicodedata
import io
import pandas as pd

RAIZ=Path(__file__).resolve().parent
DIA_ID='1I-vewZKeotS02twpDgSnmAbYjKT4mlXG'
BULTOS_ID='169T6XFTCJpPManqx3dUR_-0nR1rJ4TZT'
EXPECTED={"Cod. Cliente","Código","Descripción.2","Descripción.3","Descripción.4","Descripción.5","Descripción.8","Cantidades Totales","Descripción Período"}
DEFAULT_OBJETIVOS={"pure_gold":259,"mi":340,"cero":526,"cervezas":1179,"1890":941,"latones":832,"core":376,"ung":10113,"h2oh":326,"redbull":270}
DEFAULT_NOMBRES={"pure_gold":"CCC SA PURE GOLD","mi":"CCC MI","cero":"CCC 0.0%","cervezas":"CERVEZAS","1890":"Cobertura 1890 P1 & P4","latones":"CCC LATONES","core":"CCC INNOVACIONES CORE","ung":"TBD UNG","h2oh":"CCC H2OH!","redbull":"CCC RED BULL"}
DEFAULT_PROMOTOR_LABELS={
    'h2oh':'Ccc H2oh','redbull':'Ccc Red bull','pure_gold':'Ccc Stella Pure Gold',
    'mi':'Ccc Michelob','cero':'Ccc 0.0','core':'Ccc Innovaciones Core',
    '1890':'Ccc 1890 P1/P4','latones':'Ccc Latones','cervezas':'Ccc Cervezas','ung':'Tbd Ung'
}
OBJETIVOS=dict(DEFAULT_OBJETIVOS)
NOMBRES=dict(DEFAULT_NOMBRES)
PROMOTOR_LABELS=dict(DEFAULT_PROMOTOR_LABELS)
ACTIVE_PROFILE='default'

def set_runtime_profile(ym=None):
    """Ajusta nombres, objetivos visuales y reglas especiales por período."""
    global ACTIVE_PROFILE
    period=tuple(ym or ())
    profile='2026-11' if period==(2026,11) else ('2026-12' if period==(2026,12) else ('269' if len(period)==2 and period>(2026,12) else 'default'))
    ACTIVE_PROFILE=profile
    set_copy_aliases({})
    OBJETIVOS.clear(); OBJETIVOS.update(DEFAULT_OBJETIVOS)
    NOMBRES.clear(); NOMBRES.update(DEFAULT_NOMBRES)
    PROMOTOR_LABELS.clear(); PROMOTOR_LABELS.update(DEFAULT_PROMOTOR_LABELS)
    if profile in {'2026-11','2026-12','269'}:
        NOMBRES['core']='CCC 269'
        PROMOTOR_LABELS['core']='Ccc 269'
        NOMBRES['redbull']='CCC PEPSI BLACK'
        PROMOTOR_LABELS['redbull']='Ccc Pepsi Black'
    if profile=='2026-11':
        OBJETIVOS.update({'pure_gold':354,'mi':361,'cero':599,'latones':879,'core':323,'ung':10324,'h2oh':359,'redbull':345})
        NOMBRES['redbull']='CCC BLACK'
        PROMOTOR_LABELS['redbull']='Ccc Black'
    if profile=='2026-12':
        OBJETIVOS.clear();OBJETIVOS.update({
            'cervezas':2277,
            'core':331,'pure_gold':379,'brahma_ft':394,
            'andes_ccc':859,'andes_tbd':3119,'andes_vol':1027.0,
            'redbull':360,'h2oh':405,'convivencia':210,
        })
        NOMBRES.update({
            'cervezas':'CCC TOTAL CZA',
            'brahma_ft':'CCC BRAHMA FT','andes_ccc':'CCC ANDES ORIGEN',
            'andes_tbd':'TBD ANDES ORIGEN','andes_vol':'VOLUMEN ANDES ORIGEN (hL)',
            'convivencia':'CONV. PEPSI & BLACK','redbull':'CCC RED BULL',
        })
        PROMOTOR_LABELS.update({
            'cervezas':'Ccc Total CZA',
            'brahma_ft':'Ccc Brahma FT','andes_ccc':'Ccc Andes Origen',
            'andes_tbd':'Tbd Andes Origen','andes_vol':'Volumen Andes (hL)',
            'convivencia':'Conv. Pepsi & Black','redbull':'Ccc Red Bull',
        })
    return profile
PROMOTOR_ALIASES={
    'FEDERICO BISS':'Fede','MATIAS GARCIA':'Mati','SIRI MARTIN':'Martin','NICOLAS POCHETINO':'Nico',
    'VILLAGRA ENZO':'Enzo','NICASTRO LUCAS':'Lucas','GASTON FABRE':'Gaston','MENDEZ CARLOS':'Carlos',
    'PABLO ALVAREZ':'Pablo','JUAN MANUEL GIMENEZ':'Juanma','MARIANO HERRERA':'Mariano',
    'ALEXANDER ROJAS':'Alex','FERNANDO FIELG':'Fer','':'Sin promotor'
}
PROMOTOR_ORDER=['Fede','Mati','Martin','Nico','Enzo','Lucas','Gaston','Carlos','Pablo','Juanma','Mariano','Alex','Fer','Sin promotor']

# Estas asignaciones son una fotografía conservadora de combos del catálogo del repositorio.
# Solamente se incluye en el KPI cuando el nombre o desglose ERP disponible permite concluir su pertenencia.
# Los combos de composición incompleta se muestran en Diagnóstico, no se inventan productos ocultos.
COMBOS={
 '900098':('ung',),'900226':(),
 '900299':('cervezas','latones'),'900311':('cervezas','latones'),
 '900329':('cervezas',),'900355':('ung',),
 '900376':('ung',),'900377':('ung',),
 '900381':('cervezas','pure_gold'),'900385':('ung',),
 '900391':('ung',),'900392':('ung',),'900393':('cervezas','pure_gold'),
 '900397':('ung',),'900398':('ung',),'900399':('cervezas','cero'),
 '900404':('ung','h2oh'),'900405':('ung',),'900406':('ung',),
 '900407':('cervezas','mi'),'900408':('ung',),'900409':('ung',),'900410':('ung',),
 '900411':('ung',),'900421':(),'900422':(),
 '900423':('ung','redbull'),'900424':('ung','redbull'),'900425':(), '900427':(),
 '900428':('cervezas','latones'), '900429':('cervezas','pure_gold'),
 '900430':('cervezas','pure_gold'), '900433':('ung',),
 '900435':('ung',),'900436':('ung',),'900438':('ung',),
 '900439':('ung','redbull'),'900440':('ung',),'900441':('ung','redbull'),
 '900444':('ung',), # mixto ECO + 2 UNG; sí aporta a distribución UNG
 '900445':('cervezas',),'900455':('ung','redbull'),
 '900456':('ung','redbull'),'900459':('ung',),'900460':('cervezas',),
 '900461':('cervezas','cero'),'900463':('cervezas','pure_gold'),
 '900464':('cervezas',),
 # Combo nuevo Michelob 3 calibres (ventas desde 22/10/2026).
 # Confirmado por el usuario: incluye lata Michelob Ultra 710cc (SKU 49827),
 # por lo tanto aporta a CCC Michelob, CCC Latones y CCC Cervezas.
 # No deducimos los otros dos componentes ni sus cantidades sin captura ERP.
 '900472':('cervezas','mi','latones'),
 # Composiciones familiares explícitas en los nombres de los nuevos combos de CHESS.
 # Se validó la contribución a CCC; los artículos individuales deben confirmarse
 # antes de incorporarlos como SKU de TBD o desglose de Innovaciones.
 '900466':('cervezas','latones'),      # Combo Latones Brahma y Quilmes Patagonia BDV
 '900471':('cervezas','pure_gold','cero'), # Porrones 0.0 + Pure Gold
 '900473':('cervezas','core'),         # Brahma y Quilmes 269 cc SUR
 # Conciliación del reporte oficial 19/10/2026: familias reconocibles
 # por nombre de combo; NO se inventan componentes SKU desconocidos.
 '900457':('ung','redbull'),           # Combo RB; captura CHESS: 3 SKU visibles (pese al nombre 4 SKU)
 '900465':('ung','h2oh'),             # Saborizadas Patagonia: CCC H2OH
 '900467':('ung',),                   # Gatorade K+T octubre; captura CHESS verificada
 '900469':('ung',),                   # PET 500 octubre; captura CHESS verificada
 '900470':('cervezas','core'),        # Brahma FT: CCC Innovaciones Core
 '900474':('cervezas','pure_gold'),   # PURE GOLD lata 473 cc + botella 330 cc; confirmado 29/10
 '900487':('cervezas','pure_gold'),   # CHESS: Pure Gold 330 cc + 473 cc, captura confirmada.
 '900509':('cervezas','cero'),        # Copia COMBO 0.0 KT (JUNIO), familia confirmada por el usuario.
 '900485':('cervezas','latones'),     # Copia Bajo Drop: composicion 710 cc confirmada en CHESS.
 '900486':('cervezas','latones'),     # Copia FEB OP3: composicion 710 cc confirmada en CHESS.
 '900488':('cervezas','core'),        # Copia de 900473: Brahma y Quilmes 269 cc SUR.
}

# Desglose por *código exacto* según notas ERP del catálogo de combos de DDV.
# Confirmados en capturas de CHESS, 15/10/2026.
# El 900098 aporta sólo el SKU 7476 de Paso de los Toros Tónica a UNG;
# el gin 76363 no es un SKU UNG. El 900355 tiene otra variante de gin, igualmente no UNG.
COMBO_UNG_SKUS = {
    '900098': ('7476',),                              # gin + tónica, sólo tónica es UNG
    '900355': ('7476',),                              # gin AREA SUR + tónica; gin 77979 no es UNG
    '900376': ('1418','1422','11522'),                # Gatorade K+T SEP
    '900377': ('1413','1418','1422','11522'),         # Gatorade AS SEP
    '900391': ('591','627','22619'),                 # Mirinda SUR
    '900392': ('14624','14625','14638'),             # Gatorade 750cc
    '900397': ('30481','30648','30793','31074'),    # Latas PAT SUR
    '900404': ('29814','29816'),                     # H2OH! saborizadas
    '900408': ('30644','30645'),                     # Pepsi SUR
    '900409': ('30972','47489'),                     # 7UP PAT
    '900410': ('7475','30644','30972'),             # 1500cc PAT
    '900398': ('25645','30663','30791','30974'),
    '900438': ('30789','30790'),
    '900439': ('11522','16371'),
    '900440': ('1416','1418','11522','30647','30970'),
    '900441': ('16371','26422','29799'),
    '900444': ('30645','47489'),
    '900455': ('16371','22256'),
    '900456': ('16371','16372','26422','29799','32710','58089'),
    '900459': ('30791','30793'),
    # Capturas CHESS 27/10/2026; UNG SKU distintos, independientemente de las unidades.
    '900457': ('16371','22256','32710'),          # RB 4 SKUS (CHESS muestra 3 artículos)
    '900465': ('29815','29816'),                  # H2OH! saborizadas Patagonia
    '900467': ('1418','1422','11522'),            # Gatorade K+T OCT
    '900469': ('25645','30663','30791','30974'),# PET 500 OCT PAT 4
}

# Las copias renombradas de combos del mes anterior heredan la composición
# y familia del original, pero NO se escriben como filas duplicadas en el CSV.
# Se recalculan por período y permanecen revisables en la vista del tablero.
COMBOS_BASE=dict(COMBOS)
COPIAS_AUTOMATICAS:dict[str,str]={}
COPIAS_CONFIRMADAS_NOVIEMBRE = {
    '900498':'900444', '900494':'900392', '900500':'900468',
    '900501':'900469', '900491':'900410', '900499':'900465',
    '900490':'900408', '900493':'900391', '900495':'900439',
    '900496':'900438', '900492':'900377', '900489':'900470',
}

def set_copy_aliases(aliases:dict[str,str]|None=None):
    """Activa copias de CHESS identificadas inequívocamente por descripción."""
    COPIAS_AUTOMATICAS.clear()
    COMBOS.clear();COMBOS.update(COMBOS_BASE)
    for copia,original in {**COPIAS_CONFIRMADAS_NOVIEMBRE,**(aliases or {})}.items():
        copia=str(copia)
        original=str(original)
        if copia in COMBOS_BASE or copia==original:
            continue  # Un desglose explícito siempre tiene prioridad.
        COPIAS_AUTOMATICAS[copia]=original
        COMBOS[copia]=tuple(COMBOS_BASE.get(original,()))

# Innovaciones Core confirmadas por el usuario (15/10/2026).
INNOVACIONES_269 = {'63068': 'Quilmes Clásica 269 cc', '15624': 'Brahma 269 cc'}
INNOVACIONES_FAMILIAS = (
    'Quilmes Clásica 269 cc', 'Brahma 269 cc',
    'Brahma FT Limón', 'Brahma FT Pomelo',
)
# SKUs precisos deducidos del texto y marcas de ventadiaria (no por coincidencias difusas).
SKU_1890={'29740','29743','51290'}


def canon(val):
    return re.sub(r'[^A-Z0-9]+', ' ',unicodedata.normalize('NFKD',str(val or '')).encode('ascii','ignore').decode('ascii').upper()).strip()


def normalizar_promotor(nombre:str):
    limpio=canon(nombre)
    return PROMOTOR_ALIASES.get(limpio, limpio.title() if limpio else 'Sin promotor')


def leer_tsv(raw:bytes):
    for cod in ('utf-8-sig','cp1252','latin1'):
        try:
            df=pd.read_csv(io.BytesIO(raw),sep='\t',encoding=cod,dtype=str,low_memory=False).fillna('')
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('No se pudo detectar la codificación del archivo Drive')
    falta=EXPECTED-set(df.columns)
    if falta:
        raise ValueError('La fuente de ventas cambió: faltan columnas '+', '.join(sorted(falta)))
    return df


def decimal(s):
    text=s.astype(str).str.strip()
    comma=text.str.contains(',',regex=False,na=False)
    text=text.where(~comma,text.str.replace('.','',regex=False).str.replace(',','.',regex=False))
    return pd.to_numeric(text,errors='coerce').fillna(0)


def prepare(df):
    from padron import normalizar_serie
    x=pd.DataFrame(index=df.index)
    x['cliente']=normalizar_serie(df['Cod. Cliente'])
    x['sku']=df['Código'].astype(str).str.strip().str.lstrip('0').replace('', '0')
    x['descripcion']=df['Descripción.2'].astype(str).str.upper().str.strip()
    x['marca']=df['Descripción.3'].astype(str).str.upper().str.strip()
    x['calibre']=df['Descripción.4'].astype(str).str.upper().str.strip()
    x['division']=df['Descripción.5'].astype(str).str.upper().str.strip()
    x['sabor']=df['Descripción.7'].astype(str).str.upper().str.strip() if 'Descripción.7' in df.columns else ''
    x['unidad']=df['Descripción.8'].astype(str).str.upper().str.strip()
    x['bultos']=decimal(df['Cantidades Totales'])
    x['vendedor']=df['Vendedor'].astype(str).str.strip() if 'Vendedor' in df.columns else ''
    x['vendedor_descripcion']=df['Descripción Vendedor'].astype(str).str.upper().str.strip() if 'Descripción Vendedor' in df.columns else ''
    x['promotor']=x['vendedor_descripcion'].map(normalizar_promotor)
    months={'ENE':1,'FEB':2,'MAR':3,'ABR':4,'MAY':5,'JUN':6,'JUL':7,'AGO':8,'SEP':9,'OCT':10,'NOV':11,'DIC':12,
            'JAN':1,'APR':4,'AUG':8,'DEC':12}
    parts=df['Descripción Período'].str.strip().str.upper().str.extract(r'^(\d{1,2})[-/ ]([A-Z]{3})[-/ ](\d{2,4})$')
    y=pd.to_numeric(parts[2],errors='coerce');y=y.where(y>=100,2000+y)
    x['fecha']=pd.to_datetime(pd.DataFrame({'year':y,'month':parts[1].map(months),'day':pd.to_numeric(parts[0],errors='coerce')}),errors='coerce')
    if x['fecha'].isna().all():
        raise ValueError('No se reconocieron fechas en "Descripción Período"')
    return x


def clasificar_innovacion(sku, descripcion='', marca='', calibre='', division='', sabor=''):
    sku = str(sku).strip().lstrip('0')
    if sku in INNOVACIONES_269:
        return INNOVACIONES_269[sku]
    d, b, c, div, sabor_norm = (canon(x) for x in (descripcion, marca, calibre, division, sabor))
    is_brahma = b == 'BRAHMA' or bool(re.search(r'\bBRAHMA\b', d))
    is_quilmes_clasica = b in ('QUILMES', 'QUILMES CLASICA') or bool(re.search(r'\bQUILMES\s+CLASICA\b',d))
    is_269 = bool(re.search(r'\b269\b',c)) or bool(re.search(r'\b269\b',d))
    if is_269 and (div == 'CERVEZAS' or b in ('BRAHMA','QUILMES','QUILMES CLASICA')):
        if is_brahma: return 'Brahma 269 cc'
        if is_quilmes_clasica: return 'Quilmes Clásica 269 cc'
    marca_ft = bool(re.search(r'\bFT\b|\bFRESH\s+TWIST\b|\bFRUIT\s+TWIST\b',d+' '+b))
    if is_brahma and marca_ft:
        texto_sabor=d+' '+sabor_norm
        if re.search(r'\bLIMON\b',texto_sabor): return 'Brahma FT Limón'
        if re.search(r'\bPOMELO\b',texto_sabor): return 'Brahma FT Pomelo'
    return ''


def obtener_componentes_innovaciones():
    path=RAIZ/'combo_componentes.csv'
    if not path.exists():
        return {}
    cat=pd.read_csv(path,dtype=str,encoding='utf-8-sig').fillna('')
    columnas={'codigo','articulo_componente','descripcion','marca','calibre','division'}
    if not columnas.issubset(set(cat.columns)):
        raise ValueError('combo_componentes.csv no tiene las columnas necesarias: '+str(sorted(columnas-set(cat.columns))))
    result={}
    for r in cat.to_dict('records'):
        sku=str(r['articulo_componente']).strip().lstrip('0')
        grupo=clasificar_innovacion(sku,r['descripcion'],r['marca'],r['calibre'],r['division'])
        if grupo:
            codigo=str(r['codigo']).strip().lstrip('0')
            result.setdefault(codigo, {})[sku]=grupo
    for copia,original in COPIAS_AUTOMATICAS.items():
        if original in result:
            result[copia]=dict(result[original])
    return result


def obtener_componentes_ung() -> dict[str, tuple[str, ...]]:
    """Desgloses UNG de CHESS verificados, con CSV como catálogo extensible.

    Nunca toma nombres de combos para inventar SKU. El CSV permite mantener
    nuevos combos sin tocar código; si contradice un desglose ya verificado,
    se detiene el cálculo para evitar métricas silenciosamente incorrectas.
    """
    componentes={k:tuple(dict.fromkeys(v)) for k,v in COMBO_UNG_SKUS.items()}
    path=RAIZ/'combo_componentes.csv'
    if not path.exists():
        for copia,original in COPIAS_AUTOMATICAS.items():
            if original in componentes:componentes[copia]=componentes[original]
        return componentes
    catalogo=pd.read_csv(path,dtype=str,encoding='utf-8-sig').fillna('')
    requeridas={'codigo','articulo_componente','unidad_negocio'}
    faltantes=requeridas-set(catalogo.columns)
    if faltantes:
        raise ValueError('Catálogo de combos: faltan columnas '+', '.join(sorted(faltantes)))
    catalogo['codigo']=catalogo['codigo'].astype(str).str.strip().str.lstrip('0')
    catalogo['articulo_componente']=catalogo['articulo_componente'].astype(str).str.strip().str.lstrip('0')
    catalogo['unidad_negocio']=catalogo['unidad_negocio'].map(canon)
    ungs=catalogo.loc[catalogo['unidad_negocio'].eq('UNG') & catalogo['articulo_componente'].ne('')]
    for codigo,group in ungs.groupby('codigo',sort=False):
        skus=tuple(dict.fromkeys(group['articulo_componente']))
        if codigo in componentes:
            if set(componentes[codigo])!=set(skus):
                raise ValueError(f'Composición UNG contradictoria del combo {codigo}: catálogo y motor no coinciden.')
        else:
            componentes[codigo]=skus
    for copia,original in COPIAS_AUTOMATICAS.items():
        if original in componentes:componentes[copia]=componentes[original]
    return componentes


def mascara_pepsi_black(sku:pd.Series, marca:pd.Series, descripcion:pd.Series)->pd.Series:
    """Identifica Pepsi Black aunque CHESS marque la familia 2250 como PEPSI.

    SKU 13950: PEPSI PET X8 2250 BLACK / marca PEPSI, verificado en ventas.
    Se exige presencia de PEPSI y BLACK en nombre o marca (o SKU 13950),
    para evitar identificar Pepsi regular o cualquier producto negro ajeno.
    """
    marca=marca.fillna('').astype(str).str.upper()
    descripcion=descripcion.fillna('').astype(str).str.upper()
    sku=sku.fillna('').astype(str)
    texto=marca+' '+descripcion
    return (sku.eq('13950') | (texto.str.contains(r'\bPEPSI\b',regex=True)
                               & texto.str.contains(r'\bBLACK\b',regex=True)))


def familias_por_componentes() -> dict[str,set[str]]:
    """Familias comerciales derivadas ÚNICAMENTE del desglose SKU del ERP."""
    path=RAIZ/'combo_componentes.csv'
    if not path.exists(): return {}
    cat=pd.read_csv(path,dtype=str,encoding='utf-8-sig').fillna('')
    req={'codigo','articulo_componente','unidad_negocio','descripcion','marca','calibre','division'}
    if not req.issubset(cat):
        raise ValueError('Catálogo de combos incompleto para clasificar familias.')
    found={}
    for row in cat.to_dict('records'):
        codigo=str(row['codigo']).strip().lstrip('0')
        sku=str(row['articulo_componente']).strip().lstrip('0')
        marca=canon(row['marca']); desc=canon(row['descripcion'])
        calibre=canon(row['calibre']); division=canon(row['division'])
        unidad=canon(row['unidad_negocio'])
        grupos=set()
        if unidad=='UNG':grupos.add('ung')
        if division=='CERVEZAS' or unidad in {'CZA','CERVEZAS'}:grupos.add('cervezas')
        if sku in SKU_1890 or marca=='QUILMES 1890':grupos.add('1890')
        if 'STELLA ARTOIS PURE GOLD' in marca or 'PURE GOLD' in desc:grupos.add('pure_gold')
        if 'MICHELOB' in marca or 'MICHELOB' in desc:grupos.add('mi')
        if 'BRAHMA' in marca+' '+desc and re.search(r'\bFT\b|FRESH TWIST|FRUIT TWIST',marca+' '+desc):grupos.add('brahma_ft')
        if marca in {'STELLA ARTOIS 0 0','QUILMES 0 0','CORONA CERO'} or re.search(r'\b0 0\b',desc):grupos.add('cero')
        if re.search(r'\b710 CC LATAS\b',calibre):grupos.add('latones')
        if marca=='H2OH' or 'H2OH' in desc:grupos.add('h2oh')
        if ACTIVE_PROFILE in {'2026-11','269'}:
            if sku=='13950' or ('PEPSI' in (marca+' '+desc) and 'BLACK' in (marca+' '+desc)):
                grupos.add('redbull')
        else:
            if 'RED BULL' in marca or 'RED BULL' in desc:grupos.add('redbull')
        if ACTIVE_PROFILE in {'2026-11','2026-12','269'}:
            if sku in INNOVACIONES_269:grupos.add('core')
        else:
            if clasificar_innovacion(sku,row['descripcion'],row['marca'],row['calibre'],row['division']):grupos.add('core')
        if grupos: found.setdefault(codigo,set()).update(grupos)
    for copia,original in COPIAS_AUTOMATICAS.items():
        if original in found:found[copia]=set(found[original])
    return found


def componentes_foco_diciembre() -> dict[str, list[dict]]:
    path=RAIZ/'combo_componentes.csv'
    if not path.exists():return {}
    catalogo=pd.read_csv(path,dtype=str,encoding='utf-8-sig').fillna('')
    columnas={'codigo','articulo_componente','descripcion','marca','calibre','hl_por_combo'}
    if not columnas.issubset(catalogo):raise ValueError('Catálogo incompleto para focos de diciembre')
    resultado={}
    for row in catalogo.to_dict('records'):
        resultado.setdefault(row['codigo'].strip().lstrip('0'),[]).append(row)
    for copia,original in COPIAS_AUTOMATICAS.items():
        if original in resultado:resultado[copia]=resultado[original]
    return resultado


def es_andes(marca='',descripcion='') -> bool:
    return bool(re.search(r'\bANDES\s+ORIGEN\b',canon(str(marca)+' '+str(descripcion))))


def detalle_andes(x:pd.DataFrame, por_promotor:bool=False) -> pd.DataFrame:
    dims=(['promotor'] if por_promotor else [])+['cliente','sku']
    base=x.loc[x['cliente'].ne('')].copy()
    neto=base.groupby(dims,as_index=False)['bultos'].sum()
    neto=neto.loc[neto['bultos'].gt(0)]
    atributos=base.drop_duplicates(dims)[dims+['marca','descripcion']]
    neto=neto.merge(atributos,on=dims,how='left')
    directos=neto.loc[~neto['sku'].str.match(r'^900\d{3}$') &
                       neto.apply(lambda row:es_andes(row['marca'],row['descripcion']),axis=1),dims].copy()
    catalogo=componentes_foco_diciembre()
    combo_rows=[]
    for row in neto.loc[neto['sku'].str.match(r'^900\d{3}$')].to_dict('records'):
        for component in catalogo.get(row['sku'],[]):
            if es_andes(component['marca'],component['descripcion']):
                combo_rows.append({**{key:row[key] for key in dims if key!='sku'},'sku':component['articulo_componente']})
    pares=pd.concat([directos,pd.DataFrame(combo_rows,columns=dims)],ignore_index=True)
    return pares.drop_duplicates(dims).reset_index(drop=True)


def convivencia_pepsi_black(x:pd.DataFrame, por_promotor:bool=False) -> pd.DataFrame:
    dims=(['promotor'] if por_promotor else [])+['cliente']
    base=x.loc[x['cliente'].ne('')].copy()
    sku_dims=dims+['sku']
    neto=base.groupby(sku_dims,as_index=False)['bultos'].sum()
    neto=neto[neto['bultos'].gt(0)]
    atributos=base.drop_duplicates(sku_dims)[sku_dims+['marca','descripcion','calibre']]
    neto=neto.merge(atributos,on=sku_dims,how='left')
    catalogo=componentes_foco_diciembre()
    rows=[]
    for row in neto.to_dict('records'):
        components=catalogo.get(row['sku']) if re.fullmatch(r'900\d{3}',row['sku']) else None
        for item in components or [row]:
            name=canon(str(item.get('marca',''))+' '+str(item.get('descripcion','')))
            if 'PEPSI' not in name:continue
            caliber=canon(item.get('calibre',''))
            text=caliber+' '+name
            size='1500' if re.search(r'\b1500\b|\b1\s*5\s*L',text) else '2000' if re.search(r'\b2000\b|\b2\s*L',text) else None
            if size is None:continue
            black='BLACK' in name or item.get('articulo_componente',row['sku']) in {'13950','30789','30790','30791','30793'}
            rows.append({**{key:row[key] for key in dims},'variante':('Black' if black else 'Regular')+' '+size})
    pairs=pd.DataFrame(rows,columns=dims+['variante']).drop_duplicates()
    if pairs.empty:return pd.DataFrame(columns=dims+['skus_convivientes'])
    grouped=pairs.groupby(dims)['variante'].agg(set)
    grouped=grouped[grouped.map(lambda values: {'Regular 1500','Regular 2000'}.issubset(values) or {'Black 1500','Black 2000'}.issubset(values))]
    result=grouped.map(len).rename('skus_convivientes').reset_index()
    return result


def factores_volumen_andes(bultos:pd.DataFrame):
    catalogo=componentes_foco_diciembre()
    factors={}
    pending=[]
    activos=bultos.groupby('sku')['bultos'].sum()
    for code,components in catalogo.items():
        hl=0.0
        completo=True
        for item in components:
            if not es_andes(item['marca'],item['descripcion']):continue
            value=pd.to_numeric(item['hl_por_combo'],errors='coerce')
            if pd.notna(value):
                hl+=float(value)
            else:
                # El envase identifica el SKU, no la cantidad que lleva el combo.
                completo=False
        if not completo and activos.get(code,0)!=0:
            pending.append(code)
        if completo and hl:
            factors[code]=hl
    return factors,sorted(pending)


def volumen_andes(volumen:pd.DataFrame|None, bultos:pd.DataFrame, por_promotor:bool=False):
    if volumen is None:return None
    vol=prepare(volumen)
    dims=(['promotor'] if por_promotor else [])
    direct=vol.loc[~vol['sku'].str.match(r'^900\d{3}$') &
                   vol.apply(lambda row:es_andes(row['marca'],row['descripcion']),axis=1)].copy()
    direct=direct.groupby(dims)['bultos'].sum() if dims else float(direct['bultos'].sum())
    factors,_=factores_volumen_andes(bultos)
    combo=bultos[bultos['sku'].isin(factors)].copy()
    combo['hl']=combo['bultos']*combo['sku'].map(factors)
    if dims:
        return direct.add(combo.groupby(dims)['hl'].sum(),fill_value=0)
    return float(direct+combo['hl'].sum())


def detalle_tbd_ung(x: pd.DataFrame, por_promotor:bool=False):
    base=x.loc[x['cliente'].ne('')].copy()
    combo=base['sku'].isin(COMBOS) | base['sku'].str.match(r'^900\d{3}$')
    dims=['cliente','sku']
    if por_promotor:
        dims=['promotor']+dims
    ventas_directas=base.loc[~combo & base['unidad'].eq('UNG')].copy()
    totales_directos=ventas_directas.groupby(dims,as_index=False)['bultos'].sum()
    directos=totales_directos.loc[totales_directos['bultos'].gt(0),dims].copy()
    directos['origen']='SKU directo'

    combos=base.loc[combo].groupby((['promotor'] if por_promotor else [])+['cliente','sku'],as_index=False)['bultos'].sum()
    combos=combos[combos['bultos'].gt(0)]
    composiciones_ung=obtener_componentes_ung()
    expansiones=[]
    for codigo,skus in composiciones_ung.items():
        clientes=combos.loc[combos['sku'].eq(codigo), (['promotor'] if por_promotor else [])+['cliente']]
        if clientes.empty:
            continue
        rep=clientes.loc[clientes.index.repeat(len(skus))].reset_index(drop=True)
        rep['sku']=list(skus)*len(clientes)
        rep['origen']=f'Combo {codigo}'
        expansiones.append(rep)
    from_combo=pd.concat(expansiones,ignore_index=True) if expansiones else pd.DataFrame(columns=dims+['origen'])
    pares=pd.concat([directos,from_combo],ignore_index=True)
    pares=pares.groupby(dims,as_index=False,sort=True).agg(origen=('origen', lambda v:', '.join(sorted(set(v)))))
    catalogo_familias=familias_por_componentes()
    pendientes=combos.loc[combos['sku'].map(lambda code:'ung' in (set(COMBOS.get(code,())) | catalogo_familias.get(code,set()))) & ~combos['sku'].isin(composiciones_ung)]
    agg_dims=(['promotor'] if por_promotor else [])+['sku']
    pendientes=pendientes.groupby(agg_dims,as_index=False).agg(clientes=('cliente','nunique'),compras_netas=('bultos','sum')).sort_values(agg_dims).reset_index(drop=True)
    return pares,pendientes


def detalle_innovaciones(x:pd.DataFrame, por_promotor:bool=False):
    cols=['cliente','sku','descripcion','marca','calibre','division','bultos']
    if por_promotor:
        cols=['promotor']+cols
    base=x.loc[x['cliente'].ne(''),cols].copy()
    base['sabor']=x.loc[base.index,'sabor'] if 'sabor' in x.columns else ''
    combo=base['sku'].isin(COMBOS) | base['sku'].str.match(r'^900\d{3}$')
    directo=base.loc[~combo].copy()
    unique=directo[['sku','descripcion','marca','calibre','division','sabor']].drop_duplicates('sku').copy()
    unique['familia']=unique.apply(lambda r:clasificar_innovacion(r['sku'],r['descripcion'],r['marca'],r['calibre'],r['division'],r['sabor']),axis=1)
    directo=directo.merge(unique[['sku','familia']],on='sku',how='left')
    directo=directo[directo['familia'].fillna('').ne('')]
    dims=(['promotor'] if por_promotor else [])+['cliente','sku','familia']
    directos=directo.groupby(dims,as_index=False)['bultos'].sum()
    directos=directos.loc[directos['bultos'].gt(0),dims].copy()
    directos['origen']='Venta directa'

    composiciones=obtener_componentes_innovaciones()
    ventas_combo=base.loc[combo].groupby((['promotor'] if por_promotor else [])+['cliente','sku'],as_index=False)['bultos'].sum()
    ventas_combo=ventas_combo[ventas_combo['bultos'].gt(0)]
    expand=[]
    for codigo,componentes in composiciones.items():
        cliente_cols=(['promotor'] if por_promotor else [])+['cliente']
        clientes=ventas_combo.loc[ventas_combo['sku'].eq(codigo),cliente_cols].drop_duplicates().to_dict('records')
        for row in clientes:
            for sku,grupo in componentes.items():
                item=row.copy(); item.update({'sku':sku,'familia':grupo,'origen':'Combo '+codigo}); expand.append(item)
    de_combos=pd.DataFrame(expand,columns=(['promotor'] if por_promotor else [])+['cliente','sku','familia','origen'])
    pares=pd.concat([directos,de_combos],ignore_index=True)
    pares=pares.groupby(dims,as_index=False,sort=True).agg(origen=('origen',lambda vals:', '.join(sorted(set(vals)))))
    posible=ventas_combo.merge(base.loc[combo,['sku','descripcion']].drop_duplicates('sku'),on='sku',how='left')
    expresion=r'\b269\b|\bBRAHMA\b.*(?:\bFT\b|\bFRESH\s+TWIST\b|\bFRUIT\s+TWIST\b)'
    posible=posible.loc[posible['descripcion'].map(canon).str.contains(expresion,regex=True,na=False) & ~posible['sku'].isin(composiciones)]
    group_dims=(['promotor'] if por_promotor else [])+['sku','descripcion']
    sin_composicion=posible.groupby(group_dims,as_index=False).agg(clientes=('cliente','nunique'))
    resumen=pd.DataFrame({'familia':list(INNOVACIONES_FAMILIAS)})
    conteo=pares.groupby('familia',as_index=False).agg(clientes=('cliente','nunique'),skus=('sku','nunique')) if not pares.empty else pd.DataFrame(columns=['familia','clientes','skus'])
    resumen=resumen.merge(conteo,on='familia',how='left').fillna({'clientes':0,'skus':0})
    if not resumen.empty:
        resumen[['clientes','skus']]=resumen[['clientes','skus']].astype(int)
    return pares, resumen, sin_composicion



def compradores_innovaciones_core(x:pd.DataFrame, por_promotor:bool=False) -> pd.DataFrame:
    """Compradores del foco Core vigente, con neteo por cliente y combo."""
    cols = (['promotor'] if por_promotor else []) + ['cliente']
    if ACTIVE_PROFILE in {'2026-11','2026-12','269'}:
        venta=x.loc[x['sku'].isin(INNOVACIONES_269) & x['cliente'].ne(''), cols+['bultos']].groupby(cols,as_index=False)['bultos'].sum()
        directos=venta.loc[venta['bultos'].gt(0), cols].drop_duplicates()
    else:
        pares, _, _ = detalle_innovaciones(x, por_promotor=por_promotor)
        directos = pares[cols].drop_duplicates()
    if ACTIVE_PROFILE in {'2026-11','2026-12','269'}:
        componentes=obtener_componentes_innovaciones()
        codigos = sorted({'900473','900488'} | {sku for sku, skus in componentes.items() if set(skus) & set(INNOVACIONES_269)} | {new for new,original in COPIAS_AUTOMATICAS.items() if original=='900473'})
    else:
        familias_catalogo=familias_por_componentes()
        codigos = sorted({sku for sku, familias in COMBOS.items() if 'core' in familias}
                         | {sku for sku, familias in familias_catalogo.items() if 'core' in familias})
    if not codigos:
        return directos
    combo = x.loc[x['sku'].isin(codigos), cols+['sku','bultos']].copy()
    if combo.empty:
        return directos
    suma = combo.groupby(cols+['sku'], as_index=False)['bultos'].sum()
    compradores = suma.loc[suma['bultos'].gt(0), cols].drop_duplicates()
    return pd.concat([directos, compradores], ignore_index=True).drop_duplicates().reset_index(drop=True)


def mask_por_indicador(x):
    sku=x['sku'];marca=x['marca'];desc=x['descripcion'];cal=x['calibre'];division=x['division'];unidad=x['unidad'];is_combo=sku.isin(COMBOS.keys()) | sku.str.match(r'^900\d{3}$')
    ordinary=~is_combo
    flags={}
    flags['pure_gold']=ordinary & (marca.eq('STELLA ARTOIS PURE GOLD')|desc.str.contains('PURE GOLD',regex=False))
    flags['mi']=ordinary & (marca.eq('MICHELOB ULTRA')|desc.str.contains('MICHELOB',regex=False))
    flags['cero']=ordinary & (marca.isin(['STELLA ARTOIS 0.0%','QUILMES 0.0%','CORONA CERO']) | desc.str.contains(r'\b0[\.,]0\b',regex=True))
    flags['cervezas']=ordinary & (unidad.str.contains('CERVEZAS',regex=False)|division.eq('CERVEZAS'))
    flags['1890']=ordinary & (sku.isin(SKU_1890)|marca.eq('QUILMES 1890'))
    flags['latones']=ordinary & cal.str.contains(r'710\s*CC\s*LATAS',regex=True)
    flags['core']=ordinary & sku.isin(INNOVACIONES_269)
    flags['ung']=ordinary & unidad.eq('UNG')
    flags['brahma_ft']=ordinary & (marca.str.contains(r'\bBRAHMA\b',regex=True) &
        (marca.str.contains(r'\bFT\b|FRESH TWIST|FRUIT TWIST',regex=True) |
         desc.str.contains(r'\bFT\b|FRESH TWIST|FRUIT TWIST',regex=True)))
    for key in ('andes_ccc','andes_tbd','andes_vol','convivencia'):
        flags[key]=pd.Series(False,index=x.index)
    # H2OH! directo: incluir sus variantes de escritura, conservar neteo de devoluciones.
    flags['h2oh']=ordinary & (marca.str.contains(r'H2OH|H2O!',regex=True)
                               | desc.str.contains(r'H2OH|H2O!',regex=True))
    if ACTIVE_PROFILE in {'2026-11','269'}:
        flags['redbull']=ordinary & mascara_pepsi_black(sku,marca,desc)
    else:
        flags['redbull']=ordinary & (marca.eq('RED BULL')|desc.str.contains('RED BULL|RB ZERO',regex=True))
    familias_catalogo=familias_por_componentes()
    for k in flags:
        if ACTIVE_PROFILE in {'2026-11','2026-12','269'} and k=='core':
            componentes=obtener_componentes_innovaciones()
            combo_skus=({'900473','900488'} | {s for s, skus in componentes.items() if set(skus) & set(INNOVACIONES_269)} | {nuevo for nuevo,original in COPIAS_AUTOMATICAS.items() if original=='900473'})
        elif ACTIVE_PROFILE in {'2026-11','269'} and k=='redbull':
            # Black: clasificar combos solo si ALGUNO de sus SKU es Pepsi Black.
            # Evita contar combos de Pepsi común, como 900408, como Pepsi Black.
            black_skus=set(x.loc[ordinary & mascara_pepsi_black(sku,marca,desc),'sku'])
            black_skus.update({'13950','30789','30790','30791','30793'})  # SKU confirmados en CHESS/ventas
            combo_skus=({code for code,components in obtener_componentes_ung().items()
                         if set(components) & black_skus}
                        | {code for code,grupo in familias_catalogo.items() if k in grupo})
        else:
            combo_skus=({s for s,v in COMBOS.items() if k in v}
                        | {s for s,v in familias_catalogo.items() if k in v})
        if k=='brahma_ft':
            combo_skus |= {code for code,rows in componentes_foco_diciembre().items()
                           if any('BRAHMA' in canon(row['marca']+' '+row['descripcion']) and
                                  re.search(r'\bFT\b|FRESH TWIST|FRUIT TWIST',canon(row['marca']+' '+row['descripcion']))
                                  for row in rows)}
        if combo_skus:
            flags[k] = flags[k] | (is_combo & sku.isin(combo_skus))
    return flags,is_combo


def compute_sales(bultos:pd.DataFrame,padron:pd.DataFrame,desde=None,hasta=None, *, excluir_clientes:set[str]|None=None, volumen:pd.DataFrame|None=None):
    """Calcula TODOS los KPI usando un único filtro de clientes excluidos.

    El DataFrame filtrado se reutiliza para detalle, promotores, ranking y TBD.
    """
    x=prepare(bultos)
    if excluir_clientes:
        x=x.loc[~x['cliente'].isin(excluir_clientes)].copy()
        padron=padron.loc[~padron['cliente_codigo'].isin(excluir_clientes)].copy()
    if desde is not None: x=x.loc[x['fecha'].dt.date>=desde].copy()
    if hasta is not None: x=x.loc[x['fecha'].dt.date<=hasta].copy()
    vol_filtrado=None
    if volumen is not None:
        vol_fechas=prepare(volumen)
        keep=pd.Series(True,index=vol_fechas.index)
        if excluir_clientes:keep &= ~vol_fechas['cliente'].isin(excluir_clientes)
        if desde is not None:keep &= vol_fechas['fecha'].dt.date>=desde
        if hasta is not None:keep &= vol_fechas['fecha'].dt.date<=hasta
        vol_filtrado=volumen.loc[keep].copy()
    flags,is_combo=mask_por_indicador(x)
    padr=set(padron['cliente_codigo'])
    output=[];compradores_por_indicador={}
    pendientes_core=pd.DataFrame(); combos_pendientes_ung=pd.DataFrame()
    for k in OBJETIVOS:
        mask=flags[k] & x['cliente'].ne('')
        if k=='1890':mask=mask & x['cliente'].isin(padr)
        if k=='core':
            _, _, pendientes_core=detalle_innovaciones(x)
            if ACTIVE_PROFILE in {'2026-11','2026-12','269'}:
                pendientes_core=pendientes_core[pendientes_core['descripcion'].map(canon).str.contains(r'\b269\b',regex=True,na=False)]
            compradores=set(compradores_innovaciones_core(x)['cliente'])
            real=len(compradores)
        elif k=='ung':
            pares_ung, combos_pendientes_ung=detalle_tbd_ung(x)
            real=int(len(pares_ung))
            compradores=set(pares_ung['cliente'])
        elif k in {'andes_ccc','andes_tbd'}:
            pares=detalle_andes(x)
            compradores=set(pares['cliente'])
            real=len(compradores) if k=='andes_ccc' else len(pares)
        elif k=='andes_vol':
            compradores=set()
            real=volumen_andes(vol_filtrado,x)
            _,andes_pendientes=factores_volumen_andes(x)
        elif k=='convivencia':
            compradores=set(convivencia_pepsi_black(x)['cliente'])
            real=len(compradores)
        else:
            venta=x.loc[mask,['cliente','bultos']]
            totales=venta.groupby('cliente',sort=False)['bultos'].sum()
            compradores=set(totales.index[totales.gt(0)])
            real=len(compradores)
        compradores_por_indicador[k]=compradores
        goal=OBJETIVOS[k]
        ratio=real/goal if real is not None else None
        coverage=real/len(padr) if k=='1890' and real is not None else None
        if k=='core':
            if ACTIVE_PROFILE in {'2026-11','2026-12','269'}:
                estado=('CALCULADO · Quilmes y Brahma 269 cc (incluye combos reconocidos)' if pendientes_core.empty else 'PARCIAL · revisar combos 269')
            else:
                estado=('PARCIAL · combos 900470 / 900473: CCC incluido; faltan SKU componentes' if (x['sku'].isin(('900470','900473')) & x['bultos'].gt(0)).any() else ('CALCULADO · Innovaciones 269 cc + Brahma FT' if pendientes_core.empty else 'PARCIAL · revisar combos de innovaciones'))
        elif k=='ung':estado=('PARCIAL · faltan SKU de '+str(len(combos_pendientes_ung))+' combos' if len(combos_pendientes_ung) else 'CALCULADO · cliente + SKU (incluye combos documentados)')
        elif k in {'andes_ccc','andes_tbd'}:estado='CALCULADO · Andes Origen directo y combos con componentes confirmados'
        elif k=='andes_vol':estado=('SIN DATOS · falta la fuente de hectolitros' if real is None else
                                   'PARCIAL · volumen validado; faltan HL Andes de combos '+', '.join(andes_pendientes) if andes_pendientes
                                   else 'CALCULADO · hL directos + volumen Andes de combos confirmados')
        elif k=='convivencia':estado='CALCULADO · cliente con par 1,5 y 2 L regular o Black (2 o 4 SKU)'
        elif k=='1890':estado='CALCULADO · combos 1890 sin composición confirmada'
        else:estado='CALCULADO · mapeo de combos conocidos'
        output.append({'id':k,'nombre':NOMBRES[k],'objetivo':goal,'real':real,'alcance':ratio,'faltan':max(0,goal-real) if real is not None else None,'cobertura':coverage,'estado':estado})
        if k=='andes_vol':
            output[-1].update(parcial=bool(andes_pendientes),combos_pendientes=andes_pendientes)
    known=x.loc[flags['1890'] & x['cliente'].isin(padr)].groupby('cliente')['bultos'].sum()
    compradores_1890=compradores_por_indicador.get('1890',set(known.index[known.gt(0)]))
    detalle=padron.copy()
    detalle['estado_1890']=detalle['cliente_codigo'].map(lambda c:'Compró' if c in compradores_1890 else 'No compró')
    detalle['bultos_neto_1890']=detalle['cliente_codigo'].map(known).fillna(0)
    combo_diagnostic=x.loc[is_combo & x['bultos'].ne(0),['sku','descripcion','cliente','bultos']].copy()
    combos_core=obtener_componentes_innovaciones()
    catalogo_familias=familias_por_componentes()
    composiciones_ung=obtener_componentes_ung()
    combo_diagnostic['familias_reconocidas']=combo_diagnostic['sku'].map(
        lambda v:', '.join(sorted(set(COMBOS.get(v,())) | catalogo_familias.get(v,set()) | ({'core'} if v in combos_core else set()))))
    combo_diagnostic['pendiente_desglose_ung']=combo_diagnostic['sku'].map(
        lambda v:'ung' in (set(COMBOS.get(v,())) | catalogo_familias.get(v,set())) and v not in composiciones_ung)
    combo_diagnostic['pendiente_desglose_core']=combo_diagnostic['sku'].map(
        lambda v:'core' in (set(COMBOS.get(v,())) | catalogo_familias.get(v,set())) and v not in combos_core)
    combo_diagnostic['revisar']=(combo_diagnostic['familias_reconocidas'].eq('')
                                  | combo_diagnostic['pendiente_desglose_ung']
                                  | combo_diagnostic['pendiente_desglose_core'])
    combo_group=combo_diagnostic.groupby(['sku','descripcion','familias_reconocidas','pendiente_desglose_ung','pendiente_desglose_core','revisar'],dropna=False,as_index=False).agg(clientes=('cliente','nunique'),combos_vendidos=('bultos','sum'))
    return output,detalle,combo_group,x


def promotor_breakdown(x:pd.DataFrame, indicadores:list[str], padron:pd.DataFrame|None=None, volumen:pd.DataFrame|None=None):
    flags,_=mask_por_indicador(x)
    if '1890' in indicadores and padron is None:
        raise ValueError('El indicador 1890 requiere el padrón P1/P4 para calcular por promotor.')
    padr=set(padron['cliente_codigo']) if padron is not None else set()
    base_promotores=[p for p in PROMOTOR_ORDER if p in set(x['promotor']) and p!='Sin promotor']
    extras=sorted(set(x['promotor'])-set(base_promotores)-{'Sin promotor'})
    promotores=base_promotores+extras
    if 'Sin promotor' in set(x['promotor']):
        promotores.append('Sin promotor')
    data=pd.DataFrame({'Promotores':promotores})
    for ind in indicadores:
        if ind=='ung':
            pares,_=detalle_tbd_ung(x,por_promotor=True)
            serie=pares.groupby('promotor').size()
        elif ind=='core':
            clientes_core=compradores_innovaciones_core(x,por_promotor=True)
            serie=clientes_core.groupby('promotor')['cliente'].nunique()
        elif ind in {'andes_ccc','andes_tbd'}:
            pares=detalle_andes(x,por_promotor=True)
            serie=pares.groupby('promotor')['cliente'].nunique() if ind=='andes_ccc' else pares.groupby('promotor').size()
        elif ind=='convivencia':
            serie=convivencia_pepsi_black(x,por_promotor=True).groupby('promotor').size()
        elif ind=='andes_vol':
            serie=volumen_andes(volumen,x,por_promotor=True)
        else:
            mask=flags[ind] & x['cliente'].ne('')
            if ind=='1890':
                mask=mask & x['cliente'].isin(padr)
            venta=x.loc[mask,['promotor','cliente','bultos']].groupby(['promotor','cliente'],as_index=False)['bultos'].sum()
            serie=venta.loc[venta['bultos'].gt(0)].groupby('promotor')['cliente'].nunique()
        values=data['Promotores'].map(serie) if serie is not None else pd.Series(float('nan'),index=data.index)
        data[PROMOTOR_LABELS.get(ind,NOMBRES.get(ind,ind))]=(values.fillna(0).round(1) if ind=='andes_vol' and serie is not None else values.fillna(0).astype(int) if serie is not None else values)
    # Totales deben conciliar con la primera solapa por unicidad global,
    # NO con suma simple de promotores (puede duplicar clientes reasignados).
    global_flags,_=mask_por_indicador(x)
    total={'Promotores':'Totales'}
    for ind in indicadores:
        col=PROMOTOR_LABELS.get(ind,NOMBRES.get(ind,ind))
        if ind=='ung':
            valor=len(detalle_tbd_ung(x)[0])
        elif ind=='core':
            valor=compradores_innovaciones_core(x)['cliente'].nunique()
        elif ind in {'andes_ccc','andes_tbd'}:
            pares=detalle_andes(x)
            valor=pares['cliente'].nunique() if ind=='andes_ccc' else len(pares)
        elif ind=='convivencia':
            valor=len(convivencia_pepsi_black(x))
        elif ind=='andes_vol':
            valor=volumen_andes(volumen,x)
        else:
            mask=global_flags[ind] & x['cliente'].ne('')
            if ind=='1890':mask=mask & x['cliente'].isin(padr)
            venta=x.loc[mask,['cliente','bultos']].groupby('cliente',sort=False)['bultos'].sum()
            valor=int(venta.gt(0).sum())
        total[col]=round(valor,1) if ind=='andes_vol' and valor is not None else int(valor) if valor is not None else None
    data=pd.concat([data,pd.DataFrame([total])],ignore_index=True)
    return data


def validate_reconciliation(vol:pd.DataFrame,bul:pd.DataFrame):
    keys=['Descripción Período','Cod. Cliente','Código','Importes Netos']
    if len(vol)!=len(bul):return False,'Las fuentes tienen diferente cantidad de filas.'
    def canonical(df):
        result=df[keys].copy()
        result[keys[0]]=prepare(df)['fecha'].dt.strftime('%Y-%m-%d')
        for key in keys[1:3]:
            result[key]=result[key].astype(str).str.strip().str.replace(r'\.0$', '',regex=True).str.lstrip('0')
        amounts=df[keys[3]].astype(str).str.strip()
        comma=amounts.str.contains(',',regex=False,na=False)
        amounts=amounts.where(~comma,amounts.str.replace('.','',regex=False).str.replace(',','.',regex=False))
        result[keys[3]]=pd.to_numeric(amounts,errors='coerce').round(2)
        if result[keys[0]].isna().any() or result[keys[3]].isna().any():
            raise ValueError('Hay fechas o importes invalidos en los TXT')
        return result
    vol=canonical(vol)
    bul=canonical(bul)
    if not vol[keys].reset_index(drop=True).equals(bul[keys].reset_index(drop=True)):
        av=vol[keys].value_counts(dropna=False).sort_index()
        ab=bul[keys].value_counts(dropna=False).sort_index()
        if not av.equals(ab):return False,'Los TXT no corresponden al mismo conjunto de ventas.'
    return True,'Fuentes alineadas (fecha, cliente, producto e importe).'
