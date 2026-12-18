import { useEffect, useId, useState } from "react";
import mermaid from "mermaid";

mermaid.initialize({
  startOnLoad: false,
  theme: "dark",
  securityLevel: "loose",
});

type MermaidDiagramProps = {
  chart: string;
};

export default function MermaidDiagram({ chart }: MermaidDiagramProps) {
  const reactId = useId().replace(/:/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setSvg(null);
    setRenderError(null);
    const source = chart.trim();
    if (!source) {
      setRenderError("The Mermaid source is empty.");
      return () => {
        cancelled = true;
      };
    }

    void mermaid
      .render(`mermaid-${reactId}`, source)
      .then((result) => {
        if (!cancelled) setSvg(result.svg);
      }).catch((error: unknown) => {
        if (!cancelled) {
          setRenderError(
            error instanceof Error ? error.message : String(error),
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [chart, reactId]);

  if (renderError) {
    return (
      <pre className="mermaid-fallback" role="note">
        <strong>Diagram rendering failed</strong>
        <span>{renderError}</span>
        <code>{chart}</code>
      </pre>
    );
  }

  return (
    <div className="mermaid-scroll" aria-label="Rendered diagram" role="img">
      {svg ? (
        <div
          className="mermaid-output"
          dangerouslySetInnerHTML={{ __html: svg }}
        />
      ) : (
        <div className="mermaid-loading" role="status">
          Rendering diagram…
        </div>
      )}
    </div>
  );
}
