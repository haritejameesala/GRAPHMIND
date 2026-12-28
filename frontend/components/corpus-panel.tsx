import type { ChangeEvent, FormEvent } from "react";
import type { DocumentRecord } from "../lib/types";
import { DocumentTable } from "./shared";

export function CorpusPanel(props: {
  documents: DocumentRecord[];
  filter: string;
  onFilterChange: (value: string) => void;
  selectedFile: File | null;
  onFileChange: (event: ChangeEvent<HTMLInputElement>) => void;
  paperTitle: string;
  onTitleChange: (value: string) => void;
  arxivId: string;
  onArxivIdChange: (value: string) => void;
  publicationYear: string;
  onPublicationYearChange: (value: string) => void;
  onUpload: (event: FormEvent<HTMLFormElement>) => void;
  uploading: boolean;
  uploadMessage: string;
}) {
  return (
    <section className="page-content">
      <div className="intro-block">
        <div className="section-kicker">SOURCE MANAGEMENT</div>
        <h2>Build and inspect your research corpus.</h2>
        <p>Upload text-based PDFs to extract page-preserving chunks and local embeddings. The original PDF is not stored by the API after ingestion.</p>
      </div>

      <section className="surface-card upload-card">
        <div className="card-heading">
          <div><div className="section-kicker">INGESTION</div><h3>Add a research paper</h3></div>
          <span className="subtle-tag">PDF · 50 MiB max</span>
        </div>
        <form className="upload-form" onSubmit={props.onUpload}>
          <label className="upload-drop" htmlFor="paper-file">
            <span className="upload-icon">↑</span>
            <strong>{props.selectedFile ? props.selectedFile.name : "Choose a PDF file"}</strong>
            <small>{props.selectedFile
              ? (props.selectedFile.size / (1024 * 1024)).toFixed(2) + " MiB selected"
              : "Text-based PDFs only. Scanned documents requiring OCR are not supported."}</small>
            <input
              id="paper-file"
              type="file"
              accept="application/pdf,.pdf"
              onChange={props.onFileChange}
            />
          </label>
          <div className="upload-fields">
            <label>
              Paper title
              <input
                value={props.paperTitle}
                onChange={(event) => props.onTitleChange(event.target.value)}
                placeholder="Title as printed in the paper"
                minLength={2}
                maxLength={300}
                required
              />
            </label>
            <label>
              arXiv ID <span className="optional-label">OPTIONAL</span>
              <input
                value={props.arxivId}
                onChange={(event) => props.onArxivIdChange(event.target.value)}
                placeholder="e.g. 2305.14314"
                maxLength={40}
              />
            </label>
            <label>
              Publication year <span className="optional-label">OPTIONAL</span>
              <input
                type="number"
                min={1900}
                max={2100}
                value={props.publicationYear}
                onChange={(event) => props.onPublicationYearChange(event.target.value)}
                placeholder="e.g. 2024"
              />
            </label>
            <button className="primary-button" type="submit" disabled={props.uploading || !props.selectedFile}>
              {props.uploading ? "Ingesting paper…" : "Upload and index"} <span>→</span>
            </button>
          </div>
        </form>
        {props.uploadMessage ? <div className="notice">{props.uploadMessage}</div> : null}
      </section>

      <section className="surface-card">
        <div className="card-heading">
          <div>
            <div className="section-kicker">INDEXED SOURCES</div>
            <h3>All papers ({props.documents.length.toLocaleString("en-IN")})</h3>
          </div>
          <input
            className="search-filter"
            value={props.filter}
            onChange={(event) => props.onFilterChange(event.target.value)}
            placeholder="Filter by title or arXiv ID"
            aria-label="Filter papers"
          />
        </div>
        <DocumentTable documents={props.documents} />
      </section>
    </section>
  );
}
