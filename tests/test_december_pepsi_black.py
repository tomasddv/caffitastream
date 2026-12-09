import pandas as pd
import motor


def sales():
    return pd.DataFrame({
        'sku':['30793','16371','900524','900533','30645','13950'],
        'marca':['PEPSI BLACK','RED BULL','','','PEPSI','PEPSI'],
        'descripcion':['PEPSI BLACK CAN','RED BULL CAN','','','PEPSI 2000','PEPSI PET X8 2250 BLACK'],
        'calibre':['']*6,'division':['']*6,'unidad':['UNG']*6})


def test_december_counts_black_not_red_bull_including_combos():
    try:
        motor.set_runtime_profile((2026,12))
        flags,_=motor.mask_por_indicador(sales())
        assert flags['redbull'].tolist()==[True,False,True,False,False,True]
        assert motor.NOMBRES['redbull']=='CCC PEPSI BLACK'
        assert motor.PROMOTOR_LABELS['redbull']=='Ccc Pepsi Black'
        assert motor.OBJETIVOS['redbull']==270
    finally:
        motor.set_runtime_profile()


def test_october_keeps_historical_red_bull_definition():
    try:
        motor.set_runtime_profile((2026,10))
        flags,_=motor.mask_por_indicador(sales())
        assert flags['redbull'].iloc[0]==False
        assert flags['redbull'].iloc[1]==True
        assert motor.NOMBRES['redbull']=='CCC RED BULL'
    finally:
        motor.set_runtime_profile()
