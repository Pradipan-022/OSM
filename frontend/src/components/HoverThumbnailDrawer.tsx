import type { DocumentPage } from "../types/document";

type HoverThumbnailDrawerProps = {
  pages: DocumentPage[];
  activePageNumber: number;
  isOpen: boolean;
  onSelectPage: (pageNumber: number) => void;
  onMouseEnter: () => void;
  onMouseLeave: () => void;
};

export default function HoverThumbnailDrawer({
  pages,
  activePageNumber,
  isOpen,
  onSelectPage,
  onMouseEnter,
  onMouseLeave,
}: HoverThumbnailDrawerProps) {
  return (
    <aside
      aria-label="Document pages"
      aria-hidden={!isOpen}
      className={`thumbnail-drawer${isOpen ? " is-open" : ""}`}
      onMouseEnter={onMouseEnter}
      onMouseLeave={onMouseLeave}
    >
      <div className="thumbnail-drawer-heading">
        <span>Pages</span>
        <span>{pages.length}</span>
      </div>
      <div className="thumbnail-list">
        {pages.map((page) => (
          <button
            aria-current={page.page_number === activePageNumber ? "page" : undefined}
            aria-label={`Go to page ${page.page_number}`}
            className={`page-thumbnail${page.page_number === activePageNumber ? " is-active" : ""}`}
            key={page.id}
            onClick={() => onSelectPage(page.page_number)}
            tabIndex={isOpen ? 0 : -1}
            type="button"
          >
            <img
              alt=""
              height={page.height}
              loading="lazy"
              src={page.image_url}
              width={page.width}
            />
            <span className="thumbnail-page-number">{page.page_number}</span>
          </button>
        ))}
      </div>
    </aside>
  );
}
