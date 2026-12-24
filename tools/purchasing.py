"""Produce purchasing lists from the same grouped rows as the manufacturing BOMs."""
import csv
from decimal import Decimal

from bom_xlsx import write_workbook


WORKBOOK = "SignalStreamer-BOM.xlsx"
ORDER = "Distributor-BOM.csv"
HEADERS = ("Manufacturer Part Number", "Quantity", "Manufacturer", "DigiKey Part Number",
           "Reference Designator", "Value", "Description")
KIT_HEADERS = ("Value", "Per kit", "Unit", "Reference Designator", "Manufacturer",
               "Manufacturer Part Number", "DigiKey Part Number", "Description", "Footprint", "Source")


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def kit_materials(rows, assembled):
    # KiCad gives the cuts separate identifiers. Buy one length of the same wire.
    by_ref = {row["References"]: row for row in rows}
    primary, secondary = by_ref["H206"], by_ref.pop("H209")
    for field in ("Value", "Unit", "Manufacturer", "Manufacturer part number", "DigiKey Part Number", "Source"):
        if primary[field] != secondary[field]:
            raise ValueError(f"Different magnet wire {field} at H206 and H209. Review the kit cuts.")
    quantity = "Quantity per unit"
    by_ref["H206"] = {
        **primary, "References": "H206, H209",
        quantity: Decimal(primary[quantity]) + Decimal(secondary[quantity]),
        "Description": primary["Description"] + " " + secondary["Description"],
    }
    # H201 identifies the substrate inside the PCBA, never a second loose board.
    board = by_ref.pop("H201")
    if assembled:
        board = {
            **board, "Value": "Populated PCB",
            "Description": "SignalStreamer Rev 1.2 PCBA. Includes all parts listed on the Installed SMD tab.",
        }
    return [board, *by_ref.values()]


def order_line(row):
    quantity = Decimal(row["Quantity per unit"])
    if (not row["Manufacturer part number"] or not row["Manufacturer"] or row["Unit"] != "piece"
            or quantity != len(row["References"].split(", "))):
        raise ValueError(f"Check order quantity, manufacturer and part number for {row['References']}")
    return (row["Manufacturer part number"], quantity, row["Manufacturer"], row["DigiKey Part Number"],
            row["References"], row["Value"], row["Description"])


def material_line(row):
    return (row["Value"], Decimal(row["Quantity per unit"]), row["Unit"], row["References"],
            row["Manufacturer"], row["Manufacturer part number"], row["DigiKey Part Number"],
            row["Description"], row["Footprint"], row["Source"])


def write_purchasing(output):
    smd, tht = output / "SMD-PCBA", output / "THT-Kit"
    completion = read_rows(smd / "Completion-BOM.csv")
    hand = read_rows(tht / "Kit-BOM.csv")
    # A nonempty supplier number alone does not identify a distributor part.
    # Exclude the PCB, custom case, bagged screws, winding stock and installed SMDs.
    orders = {}
    kits = {}
    for name, folder, parts in (("SMD", smd, completion), ("THT", tht, hand)):
        loose = [order_line(row) for row in parts
                 if row["Assembly"] == "Hand installation" or row["References"].startswith("LP")]
        orders[name + " order"] = [HEADERS, *loose]
        with (folder / ORDER).open("w", newline="", encoding="utf-8") as stream:
            csv.writer(stream, lineterminator="\n").writerows(orders[name + " order"])
        kits[name + " kit"] = [KIT_HEADERS, *map(material_line, kit_materials(parts, folder == smd))]
    installed = [("Value", "Per board", *KIT_HEADERS[2:]), *map(material_line, read_rows(smd / "PCBA-BOM.csv"))]
    write_workbook(output / WORKBOOK, {**orders, **kits, "Installed SMD": installed})
