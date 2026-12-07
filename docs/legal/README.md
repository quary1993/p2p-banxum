# Legal documents

IP of Webby-Soft SRL.

Each folder holds one legal document of the platform, as the lawyers delivered it:

- the source file (`.docx`), with only the agreed changes;
- the official PDF, made from the source file (LibreOffice, "Export as PDF");
- `body.md`: the same text for the page on the website (headings `#`, one paragraph per block);
- `manifest.json`: the document type (`category`), the name, the title, the checkbox labels and
  the file names.

The website shows the title of the document and its text. "Download PDF" gives the official
PDF. Users do not see a version number or a date (owner decision of 7 December 2026); the PDF
has its own details.

## Publish a document

A superadmin publishes a document in one of two ways:

1. In the admin console: Superadmin settings > Document templates > choose the category >
   Create version. Copy the title, `body.md` and the checkbox labels, add the PDF under
   "Official PDF" and select "Publish immediately after creation".
2. On the server, with the same result:

   ```
   python backend/manage.py publish_legal_document docs/legal/<folder> \
       --superadmin-email <superadmin email>
   ```

   The command changes nothing when the current published version already has the same title,
   text, checkbox labels and PDF.

The backend release image includes the manifest, page text and approved PDF for the Platform
Terms of Use. It does not include the lawyers' Word file. Deploying the image does not publish
the document. Publish it in each environment, then download it from the public page and compare
it with the approved file. Restoring a QA snapshot from before publication also restores the
old document list. Run the same command to publish the Terms again after that restore.

## Documents

| Folder | Category | Page | Accepted |
| --- | --- | --- | --- |
| `platform-terms-of-use` | `platform_terms_of_use` | `/legal/terms` | At registration, with its own box |
| `privacy-and-cookie-notice` | `privacy_notice` | `/legal/privacy` (`/legal/cookies` opens its section 7) | No: published for reading |
| `investor-gtc` | `registration` | `/legal/investor-terms` (also `/legal/registration`) | At registration, with two boxes |

Document changes agreed with the owner (7 December 2026):

- Platform Terms of Use v2.4: the contact address in clause 17 is hq@banxum.com (the document
  said support@banxum.com); the "WW REVIEW" mark in the page footer is removed. The text is
  otherwise unchanged.
- Privacy & Cookie Notice v1.5: the eleven blanks of the lawyers are filled with the facts of the
  platform (Didit, AWS Ireland and Zurich, Twilio, retention periods, Cookie settings, the
  unsubscribe control, no email tracking, the notice address); "Effective date [DATE]" reads
  "Effective from publication on the Platform"; "Smart Filter" is "Smart Invest"; the contact
  address is hq@banxum.com; the "WW REVIEW" footer mark is removed. Two facts stay marked
  "[to confirm]" in clause 6.1: the retention period set in Garanta's Didit account and the
  retention of the web server logs. The list of cookies is in Cookie settings
  (`frontend/src/site/cookieInventory.ts`), as clause 7.5 asks; the DB-IP credit is on the
  imprint.
- Investor GTC v3.37: the words "Draft for Walder Wyss legal review • Not for production use"
  in the title line, the "REVIEW MARKINGS" and "REVIEW NOTE" paragraphs and the
  "| WW REVIEW DRAFT" footer mark are removed. The text is otherwise unchanged. In `body.md` the
  blanks of the Party 2 table and of the formation record are variables (`{{investor.*}}`,
  `{{formation.*}}`): the investor's copy in Documents fills them from the contract formation
  record made at the KYC approval; the public page shows "[completed in your individual copy]".
  The two checkbox labels come from the "Investor declaration" of the GTC (owner decision).

## Investor GTC: the individual copy

The GTC takes effect at the later of two events: the investor accepts the GTC at registration,
and Garanta admits the account (the KYC approval by Didit or by compliance). The approval records
both events, the Contract Effective Time, the verified party particulars and the reference
`GTC/<Account ID>/v3.37/<acceptance>`. Documents > the GTC then gives the filled-in copy as a
PDF. Before admission the copy says "Pending" for Garanta's events. "Download PDF" on the public
page gives the blank official PDF. Downloads after admission return the archived PDF, not a
new rendering. The personal copy uses embedded Unicode fonts when the standard PDF fonts
cannot print the verified name or address. Do not transliterate a name or replace its letters.
The image includes Noto fonts for additional scripts. For a local installation outside Docker,
`BANXUM_DOCUMENT_FONT_DIR` can point to an additional directory of Noto fonts.
