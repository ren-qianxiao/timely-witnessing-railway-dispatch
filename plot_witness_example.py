"""Draw the witness example in the manuscript as editable cells and print art."""

from io import BytesIO
from xml.etree.ElementTree import Element, SubElement, indent, tostring

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from PIL import Image

from reviewer_tables import DEST


WIDTH, HEIGHT = 740, 223
INK, GRAY, LIGHT = "#1A2430", "#4C5662", "#E0E5EB"
BLUE, RED, GRID = "#0054A6", "#BB2329", "#C4CFDA"


def main():
    mpl.rcParams.update({"font.family": ["Arial", "DejaVu Sans"], "svg.fonttype": "none"})
    inches = 17.2 / 2.54
    unit = inches * 72 / WIDTH
    fig = plt.figure(figsize=(inches, inches * HEIGHT / WIDTH))
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, WIDTH), ylim=(HEIGHT, 0))
    ax.set_axis_off()
    mxfile = Element("mxfile", host="app.diagrams.net")
    page = SubElement(mxfile, "diagram", name="Shared witness failures", id="witness-prefix")
    model = SubElement(page, "mxGraphModel", grid="0", guides="1", page="0",
                       pageWidth=str(WIDTH), pageHeight=str(HEIGHT))
    graph = SubElement(model, "root")
    SubElement(graph, "mxCell", id="0")
    SubElement(graph, "mxCell", id="1", parent="0")

    def cell(x, y, w, h, label, style):
        new = SubElement(graph, "mxCell", id=f"cell-{len(graph)}", value=label,
                         style=style, vertex="1", parent="1")
        SubElement(new, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h),
                   attrib={"as": "geometry"})

    def text(x, y, width, name, *, size=12, weight="normal", color=INK, align="left"):
        origin = x if align == "left" else x+width/2
        ax.text(origin, y+8, name, va="center", ha=align, fontsize=size*unit,
                color=color, fontweight=weight)
        bold = 1 if weight == "bold" else 0
        cell(x, y, width, 16, name,
             f"text;html=0;strokeColor=none;fillColor=none;spacing=0;align={align};"
             f"verticalAlign=middle;fontFamily=Arial;fontSize={size};fontStyle={bold};fontColor={color};")

    def box(x, y, w, h, fill, stroke="none"):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=stroke, lw=0.6))
        cell(x, y, w, h, "", f"rounded=0;strokeColor={stroke};fillColor={fill};")

    text(14, 7, 710, "Longest receipt prefix under each assumed component failure", size=15, weight="bold")
    for left, tag, heading, prefixes in (
        (14, "a", "Two replies already held", (5, 0, 6)),
        (389, "b", "After a reply from witness {a,c}", (5, 3, 6)),
    ):
        text(left, 34, 14, tag, size=15, weight="bold")
        text(left+24, 34, 320, heading, size=15, weight="bold")
        box(left, 56, 336, 1, GRID)
        for i, (label, count) in enumerate(zip(("a fails", "b fails", "c fails"), prefixes, strict=True)):
            y = 70 + 35*i
            key = i == 1
            if key:
                box(left-3, y-5, 342, 26, "#F1F4F7")
            text(left+5, y, 79, label, weight="bold" if key else "normal")
            for j in range(6):
                filled = j < count
                box(left+92+27*j, y, 25, 16, BLUE if filled else "white",
                    "none" if filled else GRID)
            text(left+265, y, 59, str(count), size=14, align="center",
                 color=(BLUE if count else RED), weight="bold")
        box(left, 175, 336, 1, GRID)
        text(left+5, 187, 320, f"Minimum across the three cases: {min(prefixes)}",
             size=14, weight="bold", color=BLUE if min(prefixes) else RED)
    box(370, 35, 1, 168, LIGHT)

    base = DEST / "FigS2_witness_example"
    fig.savefig(base.with_suffix(".svg"))
    preview = BytesIO()
    fig.savefig(preview, format="png", dpi=600)
    preview.seek(0)
    with Image.open(preview) as image:
        image.convert("RGB").convert("CMYK").save(base.with_suffix(".tiff"), dpi=(600, 600),
                                                 compression="tiff_lzw")
    indent(mxfile, space="  ")
    base.with_suffix(".drawio").write_bytes(tostring(mxfile, encoding="utf-8", xml_declaration=True))


if __name__ == "__main__":
    main()
