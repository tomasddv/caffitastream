import pandas as pd
import motor


def test_combo_900487_counts_as_pure_gold():
    x=pd.DataFrame({'sku':['900487'],'marca':[''],'descripcion':['COPIA COPIA COMBO PURE GOLD'],
                    'calibre':[''],'division':[''],'unidad':['']})
    flags,_=motor.mask_por_indicador(x)
    assert bool(flags['pure_gold'].iloc[0])
    assert bool(flags['cervezas'].iloc[0])
