export type ExtractionBlockType = "txt" | "eq" | "diag" | "sketch";
export type DocumentStatus = "ingested" | "extracting" | "extracted" | "failed";
export type DocumentViewMode = "blocks" | "unified";
export type NormalizedBBox = [number, number, number, number];

export interface ExtractionBlock {
  id: string;
  order_index: number;
  block_type: ExtractionBlockType;
  bbox: NormalizedBBox;
  markdown_content: string;
  crop_url: string | null;
}

export interface DocumentPage {
  id: string;
  page_number: number;
  width: number;
  height: number;
  image_url: string;
  blocks: ExtractionBlock[];
}

export interface DocumentDetail {
  id: string;
  filename: string;
  mime_type: string;
  file_size_bytes: number;
  page_count: number;
  status: DocumentStatus;
  created_at: string;
  pages: DocumentPage[];
}
