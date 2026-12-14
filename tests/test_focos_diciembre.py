import pandas as pd
from datetime import date

import motor


def sale(client, sku, description, brand, caliber, amount=1):
    return {"cliente": client, "sku": sku, "descripcion": description, "marca": brand,
            "calibre": caliber, "bultos": amount, "promotor": "Alex"}


def test_andes_ccc_and_tbd_include_mixed_latones_combos():
    rows = pd.DataFrame([
        sale("1", "31206", "ANDES ORIGEN RUBIA 710", "ANDES ORIGEN RUBIA", "710 CC LATAS"),
        sale("1", "900481", "COMBO LATONES MIX", "", ""),
        sale("2", "900512", "COMBO LATONES MIX", "", ""),
        sale("3", "2439", "ECO DE LOS ANDES", "ECO DE LOS ANDES", "1500 CC PET"),
    ])
    pairs = motor.detalle_andes(rows)
    assert set(pairs["cliente"]) == {"1", "2"}
    assert len(pairs) == 2


def test_pepsi_coexistence_counts_two_or_four_skus_once_per_client():
    rows = pd.DataFrame([
        sale("1", "30644", "PEPSI 1500", "PEPSI", "1500 CC PET"),
        sale("1", "30645", "PEPSI 2000", "PEPSI", "2000 CC PET"),
        sale("2", "30790", "PEPSI BLACK 1500", "PEPSI BLACK", "1500 CC PET"),
        sale("2", "30789", "PEPSI BLACK 2000", "PEPSI BLACK", "2000 CC PET"),
        sale("3", "900408", "COMBO PEPSI", "", ""),
        sale("3", "900524", "COMBO BLACK", "", ""),
        sale("4", "30644", "PEPSI 1500", "PEPSI", "1500 CC PET"),
        sale("5", "30644", "PEPSI 1500", "PEPSI", "1500 CC PET"),
        sale("5", "30645", "PEPSI 2000", "PEPSI", "2000 CC PET"),
        sale("5", "30645", "PEPSI 2000", "PEPSI", "2000 CC PET", -1),
    ])
    result = motor.convivencia_pepsi_black(rows)
    assert dict(zip(result["cliente"], result["skus_convivientes"])) == {"1": 2, "2": 2, "3": 4}


def test_december_goals_and_andes_volume_from_both_sources():
    def raw(client, sku, description, brand, amount):
        return {"Cod. Cliente": client, "Código": sku, "Descripción.2": description,
                "Descripción.3": brand, "Descripción.4": "710 CC LATAS", "Descripción.5": "CERVEZAS",
                "Descripción.8": "CERVEZAS", "Cantidades Totales": str(amount),
                "Descripción Período": "10-dic-26", "Vendedor": "205", "Descripción Vendedor": "ALEXANDER ROJAS"}
    bultos=pd.DataFrame([
        raw("1","31206","ANDES ORIGEN RUBIA 710","ANDES ORIGEN RUBIA",2),
        raw("2","900481","COMBO LATONES MIX","",3),
    ])
    volumen=pd.DataFrame([
        raw("1","31206","ANDES ORIGEN RUBIA 710","ANDES ORIGEN RUBIA",0.2272),
        raw("2","900481","COMBO LATONES MIX","",1.0),
    ])
    padron=pd.DataFrame({"cliente_codigo":["1","2"]})
    try:
        motor.set_runtime_profile((2026,12))
        assert motor.OBJETIVOS=={'cervezas':2277,'core':331,'pure_gold':379,'brahma_ft':394,'andes_ccc':859,
                                 'andes_tbd':3119,'andes_vol':1027.0,'convivencia':210,
                                 'redbull':360,'h2oh':405}
        rows,_,_,x=motor.compute_sales(bultos,padron,date(2026,12,1),date(2026,12,11),volumen=volumen)
        by_id={row['id']:row for row in rows}
        assert len(rows)==10
        assert by_id['andes_ccc']['real']==2
        assert by_id['andes_tbd']['real']==2
        assert abs(by_id['andes_vol']['real']-(0.2272+3*0.0284))<1e-9
        assert by_id['andes_vol']['objetivo']==1027.0
        assert by_id['convivencia']['objetivo']==210
        prepared_volume=motor.promotor_breakdown(x,['andes_ccc','andes_tbd','andes_vol'],padron,volumen=volumen)
        assert prepared_volume.loc[prepared_volume['Promotores'].eq('Totales'),'Volumen Andes (hL)'].iloc[0]==0.3
    finally:
        motor.set_runtime_profile()


def test_december_brahma_ft_and_red_bull_with_confirmed_combos():
    x=pd.DataFrame([
        {**sale("1","32471","BRAHMA FT LIMON","BRAHMA FT LIMON","473 CC LATAS"),"division":"CERVEZAS","unidad":"CERVEZAS"},
        {**sale("2","900516","COMBO BRAHMA FT","",""),"division":"","unidad":""},
        {**sale("3","16371","RED BULL REGULAR","RED BULL","250 CC LATAS"),"division":"BEB ENERGIZANTES","unidad":"UNG"},
        {**sale("4","900533","COMBO ENERGIZANTES","",""),"division":"","unidad":""},
        {**sale("5","30789","PEPSI BLACK 2000","PEPSI BLACK","2000 CC PET"),"division":"GASEOSAS","unidad":"UNG"},
    ])
    try:
        motor.set_runtime_profile((2026,12))
        flags,_=motor.mask_por_indicador(x)
        assert flags['brahma_ft'].tolist()==[True,True,False,False,False]
        assert flags['redbull'].tolist()==[False,False,True,True,False]
    finally:
        motor.set_runtime_profile()


def test_andes_confirmed_latones_copies_are_included_once_per_sku():
    x=pd.DataFrame([
        sale('1','900485','COMBO LATONES','','',2),
        sale('1','900486','COMBO LATONES','','',1),
        sale('2','900486','COMBO LATONES','','',1),
    ])
    pairs=motor.detalle_andes(x)
    assert set(map(tuple,pairs[['cliente','sku']].to_numpy()))=={('1','31206'),('2','31206')}


def test_andes_unknown_combo_quantity_never_assumes_whole_case():
    raw=pd.DataFrame([{'Cod. Cliente':'1','Código':'31206','Descripción.2':'ANDES ORIGEN RUBIA',
        'Descripción.3':'ANDES ORIGEN RUBIA','Descripción.4':'710 CC LATAS','Descripción.5':'CERVEZAS',
        'Descripción.8':'CERVEZAS CMQ','Cantidades Totales':'1','Descripción Período':'10-dic-26'}])
    x=pd.DataFrame([sale('1','900512','COPIA COMBO LATONES','','',1)])
    assert motor.volumen_andes(raw,x) == 1
    assert motor.volumen_andes(raw,x,por_promotor=True).sum() == 1
    assert motor.factores_volumen_andes(x)[1] == ['900512']


def test_andes_four_units_are_not_a_sixteen_unit_case():
    raw=pd.DataFrame([{'Cod. Cliente':'1','Código':'31206','Descripción.2':'ANDES ORIGEN RUBIA',
        'Descripción.3':'ANDES ORIGEN RUBIA','Descripción.4':'710 CC LATAS','Descripción.5':'CERVEZAS',
        'Descripción.8':'CERVEZAS CMQ','Cantidades Totales':'1','Descripción Período':'10-dic-26'}])
    x=pd.DataFrame([sale('1','900485','COMBO LATONES','','',1)])
    assert abs(motor.volumen_andes(raw,x)-1.0284)<1e-9
