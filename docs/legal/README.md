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

Document changes agreed with the owner (7 December 2026):

- Platform Terms of Use v2.4: the contact address in clause 17 is hq@banxum.com (the document
  said support@banxum.com); the "WW REVIEW" mark in the page footer is removed. The text is
  otherwise unchanged.
