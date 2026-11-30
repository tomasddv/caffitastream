import pandas as pd
import motor


def test_combo_900487_counts_as_pure_gold():
    x=pd.DataFrame({'sku':['900487'],'marca':[''],'descripcion':['COPIA COPIA COMBO PURE GOLD'],
                    'calibre':[''],'division':[''],'unidad':['']})
    flags,_=motor.mask_por_indicador(x)
    assert bool(flags['pure_gold'].iloc[0])
    assert bool(flags['cervezas'].iloc[0])


def test_combo_900509_counts_as_zero_alcohol():
    x=pd.DataFrame({'sku':['900509'],'marca':[''],'descripcion':['COPIA COMBO 0.0 KT (JUNIO)'],
                    'calibre':[''],'division':[''],'unidad':['']})
    flags,_=motor.mask_por_indicador(x)
    assert bool(flags['cero'].iloc[0])
    assert bool(flags['cervezas'].iloc[0])


def test_copied_latones_combos_count():
    x=pd.DataFrame({'sku':['900485','900486'],'marca':['',''],'descripcion':['',''],
                    'calibre':['',''],'division':['',''],'unidad':['','']})
    flags,_=motor.mask_por_indicador(x)
    assert flags['latones'].all()
    assert flags['cervezas'].all()
