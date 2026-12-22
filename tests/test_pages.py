from hospital990.pages import find_pages, locate_pages, parse_tsv

# Top-strip OCR text in the shape Tesseract produced for a real 62-page filing.
F1 = "rom 990 Return of Organization Exempt From Income Tax OMB No. 1585-0047"
F2 = "Form 990 (2021) Page2 HEMI Statement of Program Service Accomplishments"
F5 = "Form 990 (2021) Page 5 GEXREN Statements Regarding Other IRS Filings"
H1 = "[efile GRAPHIC print - DO NOT PROCESS] SCHEDULE H Hospitals (OMB No, 1545-0047"
H2 = "Schedule H (Form 990) 2021 Page 2 EEEESE Community Building Activities"
H3 = "Schedule H (Form 990) 2021 Page 3 EEEER Facility tnformation"
H4 = "Schedule H (Form 990) 2021 Page 4 BEER Facility tnformation (continued)"


def test_find_pages_from_headers():
    strips = [F1, F2, "", "", F5, "", H1, H2, H3, H4, ""]
    pm = find_pages(strips)
    assert pm.pages == {"f990_p1": 0, "f990_p2": 1, "sch_h_p1": 6, "sch_h_p2": 7, "sch_h_p3": 8}
    assert pm.notes == []
    assert pm.found == [0, 1, 6, 7, 8]


def test_find_pages_falls_back_when_first_page_title_unreadable():
    strips = [F1, F2, "", "garbled", H2, H3]
    pm = find_pages(strips)
    assert pm.pages["sch_h_p1"] == 3
    assert pm.pages["sch_h_p2"] == 4
    assert any("page 1 title not read" in n for n in pm.notes)


def test_find_pages_falls_back_when_later_header_unreadable():
    strips = [F1, F2, H1, "garbled", "garbled"]
    pm = find_pages(strips)
    assert pm.pages["sch_h_p2"] == 3 and pm.pages["sch_h_p3"] == 4
    assert len(pm.notes) == 2


def test_find_pages_reports_missing_schedule_h():
    pm = find_pages([F1, F2, F5])
    assert pm.missing == ["sch_h_p1", "sch_h_p2", "sch_h_p3"]
    assert "Schedule H not found" in pm.notes


def test_parse_tsv_groups_lines_and_averages_confidence():
    cols = "level page_num block_num par_num line_num word_num left top width height conf text"
    header = "\t".join(cols.split())
    rows = [
        "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tTotal",
        "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t70\trevenue",
        "4\t1\t1\t1\t2\t0\t0\t0\t1\t1\t-1\t",
        "5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t80\t1,234",
    ]
    r = parse_tsv("\n".join([header, *rows]))
    assert r.text == "Total revenue\n1,234"
    assert r.words == 3
    assert r.mean_conf == 80.0


def test_find_pages_tolerates_scan_noise():
    # Strips read from a noisy scan-variant filing (202323179349304097).
    strips = [
        F1,
        "plcidldeedl Sods Page 2 HEXMMIEE statement of Program Service Accomplishments",
        "",
        "file GRAPHIC print - DO NOT PROCESS | As Filed Data -] CHEDULEH Hospitals [OMB No.",
        "chedule H (Form 990) 2022 Li EY EEMETE community Building Activities Complete",
        "poctstactnielinhth Merch edated Hau ad Page 3 KEEN Facitity torormation",
    ]
    pm = find_pages(strips)
    assert pm.pages["sch_h_p1"] == 3
    assert pm.pages["sch_h_p2"] == 4
    assert pm.pages["sch_h_p3"] == 5


def test_section_title_finds_page_3_but_not_its_continuation():
    strips = [
        F1,
        F2,
        "garbled",
        "garbled",
        "x Facility Information (continued)",
        "Facility Information",
    ]
    pm = find_pages(strips)
    assert pm.pages["sch_h_p3"] == 5
    assert pm.pages["sch_h_p1"] == 3


def test_locate_pages_stops_after_schedule_h_page_3():
    strips = [F1, F2, "", "", H1, H2, H3, H4, "", "", ""]
    read = []

    def reader(i):
        read.append(i)
        return strips[i]

    pm, n = locate_pages(reader, len(strips))
    assert pm.pages["sch_h_p1"] == 4 and pm.pages["sch_h_p3"] == 6
    assert n == 7 and read == list(range(7))


def test_locate_pages_reads_everything_when_schedule_h_is_missing():
    strips = [F1, F2, F5, "", ""]
    pm, n = locate_pages(lambda i: strips[i], len(strips))
    assert n == 5 and pm.missing == ["sch_h_p1", "sch_h_p2", "sch_h_p3"]
