"""Write the fixed, flat purchasing tables with only the CAD Python standard library."""
from decimal import Decimal
from pathlib import Path
from string import ascii_uppercase
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZipInfo


MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml."
WIDTHS = {
    "Value": 23, "Quantity": 13, "Per kit": 12, "Per board": 14, "Unit": 11,
    "Manufacturer Part Number": 25, "Manufacturer": 24, "DigiKey Part Number": 31,
    "Reference Designator": 30, "Description": 54, "Footprint": 46, "Source": 53,
}


def relationship(parent, kind, target, **options):
    key = f"rId{len(parent) + 1}"
    ET.SubElement(parent, "Relationship", Id=key, Type=f"{REL}/{kind}", Target=target, **options)
    return key


def write_xml(book, name, root):
    # Fixed ZIP timestamps and uncompressed XML keep byte comparisons stable across CAD hosts.
    book.writestr(ZipInfo(name), ET.tostring(root, encoding="utf-8", xml_declaration=True))


def write_sheet(book, filename, rows):
    sheet = ET.Element("worksheet", xmlns=MAIN, **{"xmlns:r": REL})
    view = ET.SubElement(ET.SubElement(sheet, "sheetViews"), "sheetView", workbookViewId="0")
    ET.SubElement(view, "pane", state="frozen", ySplit="1", topLeftCell="A2", activePane="bottomLeft")
    cols = ET.SubElement(sheet, "cols")
    headers = rows[0]
    for i, label in enumerate(headers, 1):
        ET.SubElement(cols, "col", min=str(i), max=str(i), width=str(WIDTHS[label]), customWidth="1")
    data = ET.SubElement(sheet, "sheetData")
    links = ET.Element("hyperlinks")
    rels = ET.Element("Relationships", xmlns=PACKAGE + "/relationships")
    for i, values in enumerate(rows, 1):
        if len(values) != len(headers) or len(headers) > len(ascii_uppercase):
            raise ValueError(f"Unexpected columns in {filename} row {i}")
        height = "48" if "Source" in headers and i > 1 else "32"
        row = ET.SubElement(data, "row", r=str(i), ht=height, customHeight="1")
        for col, label, value in zip(ascii_uppercase, headers, values):
            address = f"{col}{i}"
            # Write quantities as literal numbers. Text must stay text even for numeric-looking MPNs.
            if isinstance(value, Decimal):
                cell = ET.SubElement(row, "c", r=address, t="n", s="3")
                ET.SubElement(cell, "v").text = str(value)
            else:
                cell = ET.SubElement(row, "c", r=address, t="inlineStr", s="1" if i == 1 else "2")
                ET.SubElement(ET.SubElement(cell, "is"), "t").text = value
                if label == "Source" and value.startswith("https://"):
                    key = relationship(rels, "hyperlink", value, TargetMode="External")
                    ET.SubElement(links, "hyperlink", ref=address, **{"r:id": key})
    ET.SubElement(sheet, "autoFilter", ref=f"A1:{ascii_uppercase[len(headers) - 1]}{len(rows)}")
    if len(links):
        sheet.append(links)
        write_xml(book, "xl/worksheets/_rels/" + filename + ".rels", rels)
    write_xml(book, "xl/worksheets/" + filename, sheet)


def write_workbook(path, sheets):
    types = ET.Element("Types", xmlns=PACKAGE + "/content-types")
    ET.SubElement(types, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(types, "Override", PartName="/xl/workbook.xml", ContentType=TYPE + "sheet.main+xml")
    ET.SubElement(types, "Override", PartName="/xl/styles.xml", ContentType=TYPE + "styles+xml")
    root = ET.Element("Relationships", xmlns=PACKAGE + "/relationships")
    relationship(root, "officeDocument", "xl/workbook.xml")
    workbook = ET.Element("workbook", xmlns=MAIN, **{"xmlns:r": REL})
    tabs = ET.SubElement(workbook, "sheets")
    rels = ET.Element("Relationships", xmlns=PACKAGE + "/relationships")
    relationship(rels, "styles", "styles.xml")
    with ZipFile(path, "w") as book:
        book.writestr(ZipInfo("xl/styles.xml"), Path(__file__).with_name("bom-styles.xml").read_bytes())
        for i, (name, rows) in enumerate(sheets.items(), 1):
            filename = f"sheet{i}.xml"
            key = relationship(rels, "worksheet", "worksheets/" + filename)
            ET.SubElement(tabs, "sheet", name=name, sheetId=str(i), **{"r:id": key})
            ET.SubElement(types, "Override", PartName="/xl/worksheets/" + filename, ContentType=TYPE + "worksheet+xml")
            write_sheet(book, filename, rows)
        write_xml(book, "[Content_Types].xml", types)
        write_xml(book, "_rels/.rels", root)
        write_xml(book, "xl/workbook.xml", workbook)
        write_xml(book, "xl/_rels/workbook.xml.rels", rels)
