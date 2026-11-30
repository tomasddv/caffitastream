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
