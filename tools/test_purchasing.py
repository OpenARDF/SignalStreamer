"""Check the Rev 1.2 purchasing outputs without requiring a CAD installation."""
import unittest
import xml.etree.ElementTree as ET
from decimal import Decimal
from zipfile import ZipFile

from export_manufacturing import ROOT
from purchasing import read_rows


SAVED = ROOT / "Manufacturing" / "1.2-prototype"


class PurchasingTest(unittest.TestCase):
    def test_all_magnet_wire_is_24_awg(self):
        for source in ("SMD-PCBA/Completion-BOM.csv", "THT-Kit/Kit-BOM.csv"):
            wire = [r for r in read_rows(SAVED / source) if r["References"] in ("H206", "H209")]
            self.assertEqual({r["Value"] for r in wire}, {"Magnet Wire #24"})
            self.assertEqual(sum(Decimal(r["Quantity per unit"]) for r in wire), Decimal("3.35"))
        self.assertIn("Sec: 2T #24", (ROOT / "KiCad/SignalStreamer.kicad_sch").read_text())

    def test_distributor_lines(self):
        common = {"J105": 1, "RV101": 1}
        for variant, extra in (("SMD-PCBA", {"LP1": 5}),
                               ("THT-Kit", {"C201": 11, "D201": 2, "D203": 5, "D204": 4, "R201": 5})):
            path = SAVED / variant / "Distributor-BOM.csv"
            self.assertTrue(path.exists(), f"Missing distributor export for {variant}")
            rows = read_rows(path)
            self.assertEqual(len(rows), len(common) + len(extra))
            self.assertEqual({r["Reference Designator"].split(", ")[0]: int(r["Quantity"])
                              for r in rows}, {**common, **extra})
            for row in rows:
                for key in ("Manufacturer", "Manufacturer Part Number", "DigiKey Part Number"):
                    self.assertTrue(row[key].strip(), row)

    def test_product_links(self):
        # Keep the product pages on the reference tabs, outside the distributor upload columns.
        for source in ("SMD-PCBA/Completion-BOM.csv", "SMD-PCBA/PCBA-BOM.csv", "THT-Kit/Kit-BOM.csv"):
            for row in read_rows(SAVED / source):
                if row["DigiKey Part Number"]:
                    self.assertTrue(row["Source"].startswith("https://"), row["References"])
                    self.assertIn("/" + row["Manufacturer part number"] + "/", row["Source"])

    def test_purchasing_workbook(self):
        path = SAVED / "SignalStreamer-BOM.xlsx"
        self.assertTrue(path.exists(), "Missing Excel purchasing BOM")
        with ZipFile(path) as archive:
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            self.assertEqual([s.get("name") for s in workbook.findall(".//{*}sheet")],
                             ["SMD order", "THT order", "SMD kit", "THT kit", "Installed SMD"])
            for index, count in enumerate((3, 7, 12, 16, 5), 1):
                worksheet = ET.fromstring(archive.read(f"xl/worksheets/sheet{index}.xml"))
                rows = worksheet.findall(".//{*}row")
                self.assertEqual(len(rows), count + 1)
                header = [c.findtext("{*}is/{*}t") for c in rows[0]]
                self.assertEqual(header[:2], ["Manufacturer Part Number", "Quantity"] if index <= 2
                                 else ["Value", "Per board" if index == 5 else "Per kit"])
                # Import tools need numeric quantities, even when Excel has never opened the file.
                for row in rows[1:]:
                    qty = row.find("{*}c[2]")
                    self.assertIn(qty.get("t"), (None, "n"))
                    self.assertGreater(Decimal(qty.findtext("{*}v")), 0)
                    self.assertIsNone(qty.find("{*}f"))

                def values(row):
                    return [cell.findtext("{*}v") or cell.findtext("{*}is/{*}t") for cell in row]

                if index <= 2:
                    variant = ("SMD-PCBA", "THT-Kit")[index - 1]
                    source = read_rows(SAVED / variant / "Distributor-BOM.csv")
                    self.assertEqual([values(row) for row in rows[1:]],
                                     [[r[field] for field in header] for r in source])
                elif index <= 4:
                    parts = {values(row)[3]: values(row)[:3] for row in rows[1:]}
                    self.assertEqual(parts["H206, H209"], ["Magnet Wire #24", "3.35", "m"])
                    self.assertEqual(parts["H201"][0], "Populated PCB" if index == 3 else "PCB")


if __name__ == "__main__":
    unittest.main()
