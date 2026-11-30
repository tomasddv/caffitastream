from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

import fuentes_mensuales as fm


@pytest.mark.parametrize('fecha,anterior', [('2026-12-01',(2026,11)),('2027-01-01',(2026,12))])
def test_periodo_sigue_facturacion(fecha, anterior):
    prepared=pd.DataFrame({'fecha':pd.to_datetime([fecha])})
    with patch('motor.prepare',return_value=prepared):
        operativo=fm.fecha_periodo_ventas(pd.DataFrame())
    assert fm.mes_anterior(operativo)==anterior
    fuentes=fm.fuentes_por_periodo({'ventadiaria.txt':'viva','ventadiaria noviembre.txt':'cierre'},operativo)
    assert fuentes[(operativo.year,operativo.month)]['volumen']=='viva'
    if anterior==(2026,11):
        assert fuentes[anterior]['volumen']=='cierre'
        assert (2026,10) not in fuentes


def test_sin_fechas_no_inventa_periodo():
    with patch('motor.prepare',return_value=pd.DataFrame({'fecha':pd.to_datetime([])})):
        with pytest.raises(ValueError,match='fechas'):
            fm.fecha_periodo_ventas(pd.DataFrame())


def test_renamed_november_closure_and_live_december():
    files={'venta noviembre.txt':'nov-hl','ventadiaria bultos noviembre.txt':'nov-b',
           'ventadiaria.txt':'dec-hl','ventadiaria bultos.txt':'dec-b'}
    assert fm.filename_info('venta noviembre.txt')==('volumen',11)
    assert fm.filename_info('venta_reporte_octubre.xlsx') is None
    assert fm.filename_info('venta cualquier cosa noviembre.txt') is None
    fuentes=fm.fuentes_por_periodo(files,date(2026,12,1))
    assert fuentes[(2026,11)]=={'volumen':'nov-hl','bultos':'nov-b'}
    assert fuentes[(2026,12)]=={'volumen':'dec-hl','bultos':'dec-b'}


def test_public_inventory_wins_over_renamed_fallback():
    files={'venta noviembre.txt':'new-closure','ventadiaria.txt':'1I-vewZKeotS02twpDgSnmAbYjKT4mlXG',
           'ventadiaria bultos  .txt':'169T6XFTCJpPManqx3dUR_-0nR1rJ4TZT'}
    entries=fm.completar_inventario(files)
    assert 'ventadiaria noviembre.txt' not in entries
    assert 'ventadiaria bultos noviembre.txt' not in entries
    assert fm.fuentes_por_periodo(entries,date(2026,12,1))[(2026,11)]['volumen']=='new-closure'


@pytest.mark.parametrize('reverse',[False,True])
def test_exact_live_bultos_wins_over_old_spaced_copy(reverse):
    pairs=[('ventadiaria bultos  .txt','old'),('ventadiaria bultos.txt','current'),
           ('ventadiaria.txt','volume')]
    if reverse:
        pairs.reverse()
    fuentes=fm.fuentes_por_periodo(dict(pairs),date(2026,11,30))
    assert fuentes[(2026,11)]=={'volumen':'volume','bultos':'current'}


def test_ambiguous_live_copies_still_raise():
    with pytest.raises(ValueError,match='duplicadas'):
        fm.fuentes_por_periodo({'ventadiaria bultos .txt':'a',
                               'venta diaria bultos.txt':'b'},date(2026,11,30))
