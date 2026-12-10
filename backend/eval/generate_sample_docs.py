"""Generate the three sample rental agreements used for evaluation.

All names, addresses and amounts are fictional.

    python -m eval.generate_sample_docs

Creates (one per supported file type, so extraction of each is exercised):
    eval/sample_docs/lease_koramangala_bengaluru.pdf   residential lease, 3 pages
    eval/sample_docs/leave_license_andheri_mumbai.docx leave & license, includes a table
    eval/sample_docs/commercial_lease_gachibowli.txt   shop lease, 2 pages split by form-feed
"""

from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

OUT = Path(__file__).parent / "sample_docs"

KORAMANGALA_PAGES = [
    [
        "RESIDENTIAL RENTAL AGREEMENT",
        "This Rental Agreement is made on 1 March 2026 at Bengaluru between Mr. Ramesh Iyer, residing at "
        "12 Palace Road, Bengaluru (hereinafter the Landlord) and Ms. Ananya Rao, a software engineer "
        "(hereinafter the Tenant).",
        "1. Premises. The Landlord agrees to let out Flat No. 304, Lakeview Residency, 5th Block, Koramangala, "
        "Bengaluru 560095. The flat is a semi-furnished 2BHK apartment.",
        "2. Term. The tenancy is for a period of 11 months, starting on 1 March 2026 and ending on 31 January 2027. "
        "The agreement may be renewed by mutual written consent.",
        "3. Rent. The Tenant shall pay a monthly rent of Rs. 32,000 (Rupees Thirty Two Thousand only) on or before "
        "the 5th day of every English calendar month by bank transfer to the Landlord's HDFC Bank account.",
        "4. Late Payment. If the rent is not paid by the 10th day of the month, a late fee of Rs. 500 per day "
        "shall be payable until the rent is paid in full.",
        "5. Maintenance. The Tenant shall pay the apartment association maintenance charge of Rs. 3,500 per month "
        "directly to the association. This amount is separate from the rent. Water charges are included in the "
        "maintenance charge.",
    ],
    [
        "6. Security Deposit. The Tenant has paid an interest-free refundable security deposit of Rs. 1,60,000 "
        "(Rupees One Lakh Sixty Thousand only), equal to five months' rent. The deposit shall be refunded within "
        "15 days of the Tenant vacating the premises, after deducting any unpaid rent, unpaid bills and the cost "
        "of repairing damage beyond normal wear and tear.",
        "7. Lock-in Period. The first 6 months of the tenancy are a lock-in period. If the Tenant vacates during "
        "the lock-in period, the Tenant shall pay rent for the remaining months of the lock-in period.",
        "8. Notice Period. After the lock-in period, either party may terminate this agreement by giving two "
        "months' written notice to the other party.",
        "9. Rent Escalation. On renewal, the monthly rent shall increase by 5 percent.",
        "10. Electricity. The Tenant shall pay electricity charges as per the separate BESCOM meter reading.",
        "11. Painting. At the time of vacating, the Tenant shall bear painting charges of Rs. 12,000, which may be "
        "deducted from the security deposit.",
        "12. Pets. The Tenant may keep one small pet only with the prior written consent of the Landlord, and on "
        "payment of an additional refundable pet deposit of Rs. 10,000.",
        "13. Subletting. The Tenant shall not sublet, assign or part with possession of the premises or any "
        "part of it.",
    ],
    [
        "14. Guests. The Tenant shall inform the Landlord if any guest stays in the premises for more than 14 "
        "consecutive days.",
        "15. Repairs. Minor repairs costing less than Rs. 2,000 per instance shall be borne by the Tenant. Major "
        "and structural repairs, including plumbing leaks inside walls, shall be carried out by the Landlord within "
        "7 days of being informed.",
        "16. Parking. The Tenant is allotted one covered car parking slot, number P-17, in the basement.",
        "17. Inspection. The Landlord may inspect the premises at a reasonable time after giving the Tenant at "
        "least 24 hours' notice.",
        "18. Fixtures. The premises are let out with 3 ceiling fans, 2 geysers, 6 tube lights, a modular kitchen "
        "with chimney, and 2 wardrobes.",
        "19. Jurisdiction. Any dispute arising out of this agreement shall be subject to the exclusive "
        "jurisdiction of the courts at Bengaluru.",
        "IN WITNESS WHEREOF the parties have signed this agreement on the date first written above.",
        "Landlord: Ramesh Iyer          Tenant: Ananya Rao",
    ],
]

ANDHERI_PARAGRAPHS = [
    "LEAVE AND LICENSE AGREEMENT",
    "This Leave and License Agreement is executed at Mumbai on 15 June 2026 between Mrs. Farida Shaikh "
    "(the Licensor) and Mr. Rohan Desai and Mrs. Neha Desai (together, the Licensees).",
    "1. Premises. The Licensor grants the Licensees a license to use Flat No. 1202, Sea Breeze Towers, "
    "Lokhandwala Complex, Andheri West, Mumbai 400053, a fully furnished 1BHK flat with a carpet area of "
    "650 square feet.",
    "2. Period. The license is for 24 months, from 1 July 2026 to 30 June 2028.",
    "3. License Fee. The Licensees shall pay a monthly license fee of Rs. 45,000 for the first 12 months and "
    "Rs. 47,250 for the next 12 months. The fee is payable on or before the 7th day of each month by UPI or NEFT.",
    "4. Late Payment. Any delayed payment shall carry interest at 18 percent per annum for the period of delay.",
    "5. Deposit. The Licensees have paid an interest-free refundable security deposit of Rs. 2,00,000. The "
    "deposit shall be refunded at the time the Licensees hand over the keys and vacant possession of the flat.",
    "6. Lock-in. Both parties agree to a lock-in period of 12 months, during which neither party may terminate "
    "this agreement except for breach.",
    "7. Notice. After the lock-in period, either party may terminate this agreement by giving one month's "
    "written notice.",
    "8. Termination for Default. If the license fee remains unpaid for 2 consecutive months, the Licensor may "
    "terminate this agreement by giving 15 days' notice.",
    "9. Registration. This agreement shall be registered with the Sub-Registrar of Assurances. Stamp duty and "
    "registration charges shall be shared equally by the Licensor and the Licensees.",
    "10. Police Verification. The Licensees shall submit their documents for police verification within 7 days "
    "of signing this agreement.",
    "11. Charges. Society maintenance charges and property tax shall be paid by the Licensor. Electricity and "
    "piped gas bills shall be paid by the Licensees.",
    "12. Use. The flat shall be used only for residential purposes by the Licensees and their immediate family. "
    "No commercial activity is permitted.",
    "13. Pets and Smoking. Pets are not allowed in the flat. Smoking is not permitted inside the flat.",
    "14. Air Conditioners. The Licensees shall get both air conditioners serviced twice a year at their own cost.",
    "15. Furniture and Appliances. The flat is provided with the items listed in the table below. The Licensees "
    "shall return them in good condition, subject to normal wear and tear.",
]

ANDHERI_TABLE = [
    ("Item", "Quantity", "Details"),
    ("Sofa set", "1", "3-seater, grey fabric"),
    ("Double bed", "1", "with mattress"),
    ("Refrigerator", "1", "Samsung 253 litre"),
    ("Washing machine", "1", "front load, 7 kg"),
    ("Air conditioner", "2", "1.5 ton split, bedroom and living room"),
]

GACHIBOWLI_PAGES = [
    """COMMERCIAL LEASE AGREEMENT

This Lease Agreement is made at Hyderabad on 10 January 2026 between Sri Venkata Reddy (the Lessor) and \
Brewbox Cafe LLP, represented by its designated partner Ms. Kavya Nair (the Lessee).

1. Premises. The Lessor leases to the Lessee Shop No. G-4 on the ground floor of Cyber Plaza, Gachibowli, \
Hyderabad 500032, having a super built-up area of 1,200 square feet.

2. Term. The lease is for a period of 5 years commencing on 1 February 2026.

3. Fit-out Period. The Lessee is granted a rent-free fit-out period of 60 days from the commencement date to \
carry out interior works. Rent becomes payable after the fit-out period ends.

4. Rent. The Lessee shall pay a monthly rent of Rs. 1,20,000 plus applicable GST, on or before the 10th day \
of each month. The rent shall increase by 5 percent every year on the anniversary of the commencement date.

5. Security Deposit. The Lessee has paid an interest-free refundable security deposit of Rs. 7,20,000, \
equal to six months' rent. It shall be refunded within 30 days of the Lessee handing over vacant possession.

6. Lock-in. The lease has a lock-in period of 3 years for the Lessee.

7. Notice. After the lock-in period, the Lessee may terminate the lease by giving 3 months' written notice.
""",
    """8. Permitted Use. The premises shall be used only for running a cafe and bakery. The Lessee may operate \
the cafe between 7 AM and 11 PM.

9. Common Area Maintenance. The Lessee shall pay common area maintenance (CAM) charges of Rs. 18 per square \
foot per month to the building management.

10. Electricity. The premises have a separate electricity meter with a sanctioned load of 40 kW. The Lessee \
shall pay all electricity charges.

11. Signage. The Lessee may install signage on the shop front at its own cost, after obtaining the Lessor's \
written approval of the design.

12. Licences. The Lessee shall obtain and maintain the FSSAI food licence, the trade licence and all other \
permits required to run the cafe.

13. Insurance. The Lessee shall insure its interiors, equipment and stock. The Lessor shall insure the \
building structure.

14. Restoration. On expiry or termination, the Lessee shall remove its fit-outs and restore the premises to \
bare-shell condition within 30 days.

15. Dispute Resolution. Any dispute shall be referred to arbitration by a sole arbitrator under the \
Arbitration and Conciliation Act, 1996. The seat of arbitration shall be Hyderabad.

Lessor: Venkata Reddy            For Brewbox Cafe LLP: Kavya Nair
""",
]


def make_pdf(path: Path) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, title="Residential Rental Agreement - Koramangala")
    story = []
    for i, page in enumerate(KORAMANGALA_PAGES):
        for j, para in enumerate(page):
            style = styles["Title"] if (i == 0 and j == 0) else styles["BodyText"]
            story += [Paragraph(para, style), Spacer(1, 8)]
        if i < len(KORAMANGALA_PAGES) - 1:
            story.append(PageBreak())
    doc.build(story)


def make_docx(path: Path) -> None:
    doc = Document()
    doc.add_heading(ANDHERI_PARAGRAPHS[0], level=1)
    for para in ANDHERI_PARAGRAPHS[1:]:
        doc.add_paragraph(para)
    table = doc.add_table(rows=0, cols=3)
    for row in ANDHERI_TABLE:
        cells = table.add_row().cells
        for cell, value in zip(cells, row, strict=True):
            cell.text = value
    doc.add_paragraph("Signed: Farida Shaikh (Licensor), Rohan Desai and Neha Desai (Licensees)")
    doc.save(str(path))


def make_txt(path: Path) -> None:
    path.write_text("\f".join(GACHIBOWLI_PAGES), encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_pdf(OUT / "lease_koramangala_bengaluru.pdf")
    make_docx(OUT / "leave_license_andheri_mumbai.docx")
    make_txt(OUT / "commercial_lease_gachibowli.txt")
    print(f"Wrote sample documents to {OUT}")


if __name__ == "__main__":
    main()
