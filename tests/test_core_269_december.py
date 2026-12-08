from datetime import date
import unittest

import pandas as pd

import motor


def sale(client, sku, description, brand="", amount="1"):
    return {
        "Cod. Cliente": client,
        "Código": sku,
        "Descripción.2": description,
        "Descripción.3": brand,
        "Descripción.4": "",
        "Descripción.5": "CERVEZAS" if not sku.startswith("900") else "",
        "Descripción.8": "",
        "Cantidades Totales": amount,
        "Descripción Período": "08-dic-26",
        "Vendedor": "205",
        "Descripción Vendedor": "ALEXANDER ROJAS",
    }


class Core269DecemberTests(unittest.TestCase):
    def test_december_counts_only_269_including_confirmed_combos(self):
        previous = motor.ACTIVE_PROFILE
        try:
            motor.set_runtime_profile((2026, 12))
            rows = [
                sale("1", "63068", "QUILMES CLASICA CAN 4X6 269CC", "QUILMES CLASICA"),
                sale("2", "32471", "BRAHMA FT LIMON CAN 4X6 473CC", "BRAHMA FT LIMON"),
                sale("3", "900517", "COMBO BRAH&QUIL 269 cc SUR"),
                sale("4", "900488", "Copia COMBO BRAH&QUIL 269 cc SUR"),
                sale("5", "900516", "COMBO BRAHMA FT"),
                sale("6", "63068", "QUILMES CLASICA CAN 4X6 269CC", "QUILMES CLASICA", "-1"),
            ]
            padron = pd.DataFrame({"cliente_codigo": [str(i) for i in range(1, 7)]})
            results, _, _, _ = motor.compute_sales(pd.DataFrame(rows), padron, date(2026, 12, 1), date(2026, 12, 8))
            core = next(row for row in results if row["id"] == "core")
            self.assertEqual(core["nombre"], "CCC 269")
            self.assertEqual(core["real"], 3)
            breakdown = motor.promotor_breakdown(motor.prepare(pd.DataFrame(rows)), ["core"], padron)
            self.assertEqual(int(breakdown.loc[breakdown["Promotores"].eq("Alex"), "Ccc 269"].iloc[0]), 3)
        finally:
            motor.set_runtime_profile((2026, 11) if previous == "2026-11" else None)


if __name__ == "__main__":
    unittest.main()
