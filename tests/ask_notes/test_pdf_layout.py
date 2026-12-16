"""The layout reader: lines with font and position, tables as rows, two columns in reading order."""

from pathlib import Path

from app.ask_notes.pdf_check import check_pdf
from app.ask_notes.pdf_layout import Line, Table, column_gap

FAKE_PDFS = Path(__file__).parents[2] / "eval" / "redesign" / "documents"


def layout_of(name: str) -> list[Line | Table]:
    return check_pdf((FAKE_PDFS / name).read_bytes()).layout


def lines_of(name: str) -> list[Line]:
    return [item for item in layout_of(name) if isinstance(item, Line)]


def chars(*spans: tuple[float, float], count: int = 10) -> list[dict[str, float]]:
    return [{"x0": start, "x1": end} for start, end in spans for _ in range(count)]


def test_two_columns_have_a_gap_in_the_middle() -> None:
    gap = column_gap(chars((57, 280), (310, 540)), width=595)
    assert gap is not None and 280 < gap < 310


def test_one_column_has_no_gap() -> None:
    assert column_gap(chars((57, 540)), width=595) is None


def test_a_line_across_the_middle_means_one_column() -> None:
    assert column_gap(chars((57, 280), (310, 540), (57, 540), count=1), width=595) is None


def test_a_narrow_space_between_words_is_not_a_column_gap() -> None:
    assert column_gap(chars((57, 290), (294, 540)), width=595) is None


def test_a_gap_with_text_on_one_side_only_is_not_two_columns() -> None:
    assert column_gap([*chars((57, 280), count=50), *chars((310, 330), count=1)], width=595) is None


def test_a_heading_is_bold_and_larger_than_the_body_text() -> None:
    lines = lines_of("01-knee-consultation.pdf")
    heading = next(line for line in lines if line.text == "1. History")
    body = next(line for line in lines if line.text.startswith("Pain in the left knee"))
    assert heading.bold and heading.size == 13.0
    assert not body.bold and body.size == 11.0


def test_the_running_header_and_footer_are_marked_as_margin_lines() -> None:
    lines = lines_of("11-knee-long-report.pdf")
    footers = [line for line in lines if line.text.startswith("Fictional test data")]
    assert len(footers) == 39 and all(line.in_margin and line.size == 8.0 for line in footers)
    assert not any(line.in_margin for line in lines if line.text.startswith("Session"))


def test_every_line_knows_its_page() -> None:
    pages = {line.page for line in lines_of("11-knee-long-report.pdf")}
    assert pages == set(range(1, 40))


def test_a_table_is_rows_with_a_header_row_and_its_text_is_not_also_a_line() -> None:
    layout = layout_of("03-lab-results.pdf")
    tables = [item for item in layout if isinstance(item, Table)]
    assert len(tables) == 1
    assert tables[0].rows[0] == ["Test", "Result", "Unit", "Reference range"]
    assert ["C-reactive protein", "8.2", "mg/L", "0.0 - 5.0"] in tables[0].rows
    assert not any("C-reactive protein" in item.text for item in layout if isinstance(item, Line))


def test_a_table_over_two_pages_is_one_table_per_page_each_with_the_header_row() -> None:
    tables = [item for item in layout_of("11-knee-long-report.pdf") if isinstance(item, Table)]
    assert [table.page for table in tables] == [38, 39]
    assert all(table.rows[0] == ["Week", "Pain", "Flexion", "Main exercise"] for table in tables)


def test_two_columns_are_read_left_then_right() -> None:
    texts = [line.text for line in lines_of("07-neck-two-columns.pdf") if not line.in_margin]
    assert texts.index("Background") < texts.index("Examination") < texts.index("Diagnosis") < texts.index("Advice given")
    assert "Neck stiffness and headaches for six weeks in" in texts  # a column line, not mixed with the other column


def test_the_footer_of_a_two_column_page_is_read_once_and_whole() -> None:
    footers = [line.text for line in lines_of("07-neck-two-columns.pdf") if line.in_margin]
    assert footers == ["Fictional test data. Not a real patient. Page 1 of 1"]


# ---- a table on a two-column page, in a PDF written by hand ----


def text_at(x: float, y: float, text: str, font: str = "F1", size: int = 11) -> str:
    return f"BT /{font} {size} Tf {x} {y} Td ({text}) Tj ET\n"


def grid(left: float, right: float, rows: list[float], columns: list[float]) -> str:
    """Stroked lines of a table: the rows are y values (top to bottom), the columns x values."""
    horizontal = "".join(f"{left} {y} m {right} {y} l S\n" for y in rows)
    vertical = "".join(f"{x} {rows[0]} m {x} {rows[-1]} l S\n" for x in columns)
    return horizontal + vertical


def pdf_with(stream: str) -> bytes:
    """A one-page A4 PDF with Helvetica (F1) and Helvetica-Bold (F2)."""
    body = stream.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
        b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + content + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def order_of(layout: list[Line | Table]) -> list[str]:
    return ["TABLE" if isinstance(item, Table) else item.text for item in layout]


LEFT = "The left column holds the first part of the visit notes"
RIGHT = "The right column holds the second part of the visit notes"


def test_a_table_in_the_left_column_is_read_with_the_left_column_before_the_right_one() -> None:
    stream = (
        text_at(50, 760, "Left heading", "F2", 13) + text_at(50, 740, LEFT) + text_at(50, 725, LEFT)
        + grid(50, 250, [650, 630, 610], [50, 150, 250])
        + text_at(55, 635, "Week") + text_at(155, 635, "Pain") + text_at(55, 615, "1") + text_at(155, 615, "6")
        + text_at(320, 760, "Right heading", "F2", 13) + text_at(320, 740, RIGHT) + text_at(320, 725, RIGHT)
    )
    layout = check_pdf(pdf_with(stream)).layout
    assert order_of(layout) == ["Left heading", LEFT, LEFT, "TABLE", "Right heading", RIGHT, RIGHT]
    table = next(item for item in layout if isinstance(item, Table))
    assert table.rows == [["Week", "Pain"], ["1", "6"]]


def test_a_table_across_both_columns_is_read_between_the_text_above_and_the_text_below() -> None:
    stream = (
        text_at(50, 760, LEFT) + text_at(50, 745, LEFT) + text_at(320, 760, RIGHT) + text_at(320, 745, RIGHT)
        + grid(50, 540, [650, 630, 610], [50, 295, 540])
        + text_at(55, 635, "Week") + text_at(300, 635, "Pain") + text_at(55, 615, "1") + text_at(300, 615, "6")
        + text_at(50, 580, "Below left text is here for the test of the order") + text_at(320, 580, "Below right text is here for the test of the order")
    )
    layout = check_pdf(pdf_with(stream)).layout
    assert order_of(layout) == [
        LEFT, LEFT, RIGHT, RIGHT, "TABLE",
        "Below left text is here for the test of the order", "Below right text is here for the test of the order",
    ]


BELOW_LEFT = "Below left text is here for the test of the order"
BELOW_RIGHT = "Below right text is here for the test of the order"


def wide_table_with_side_content(side: str) -> list[Line | Table]:
    """Two columns of text, then a table that crosses the middle but is not as wide as the page, with `side` beside it."""
    stream = (
        text_at(50, 760, LEFT) + text_at(50, 745, LEFT) + text_at(320, 760, RIGHT) + text_at(320, 745, RIGHT)
        + grid(200, 540, [650, 600, 560], [200, 370, 540])
        + text_at(205, 630, "Week") + text_at(375, 630, "Pain") + text_at(205, 580, "1") + text_at(375, 580, "6")
        + side
        + text_at(50, 500, BELOW_LEFT) + text_at(320, 500, BELOW_RIGHT)
    )
    return check_pdf(pdf_with(stream)).layout


def test_text_beside_a_table_that_crosses_the_middle_is_kept_and_read_after_the_table() -> None:
    layout = wide_table_with_side_content(text_at(50, 620, "Side note beside the table"))
    assert order_of(layout) == [LEFT, LEFT, RIGHT, RIGHT, "TABLE", "Side note beside the table", BELOW_LEFT, BELOW_RIGHT]


def test_a_small_table_beside_a_table_that_crosses_the_middle_is_kept_too() -> None:
    side = grid(50, 150, [640, 620, 600], [50, 100, 150]) + text_at(55, 625, "Dose") + text_at(105, 625, "mg") + text_at(55, 605, "A") + text_at(105, 605, "5")
    layout = wide_table_with_side_content(side)
    assert order_of(layout) == [LEFT, LEFT, RIGHT, RIGHT, "TABLE", "TABLE", BELOW_LEFT, BELOW_RIGHT]
    assert [item.rows for item in layout if isinstance(item, Table)][1] == [["Dose", "mg"], ["A", "5"]]
