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


def test_november_269_does_not_include_latones():
    previous=motor.ACTIVE_PROFILE
    try:
        motor.set_runtime_profile((2026,11))
        codes=['900473','900488','900485','900486','900481']
        x=pd.DataFrame({'sku':codes,'marca':['']*5,'descripcion':['']*5,
                        'calibre':['']*5,'division':['']*5,'unidad':['']*5})
        flags,_=motor.mask_por_indicador(x)
        assert flags['core'].tolist()==[True,True,False,False,False]
    finally:
        motor.set_runtime_profile((2026,11) if previous=='2026-11' else None)


def test_confirmed_november_copies_survive_closed_month_reset():
    motor.set_runtime_profile((2026,11))
    motor.set_copy_aliases({})
    assert motor.COPIAS_AUTOMATICAS['900501']=='900469'
    assert motor.COMBOS['900499']==motor.COMBOS_BASE['900465']
