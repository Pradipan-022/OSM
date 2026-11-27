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
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setSvg(null);
    setHasError(false);

    void mermaid
      .render(`mermaid-${reactId}`, chart.trim())
      .then((result) => {
        if (!cancelled) setSvg(result.svg);
      })
      .catch(() => {
        if (!cancelled) setHasError(true);
      });

    return () => {
      cancelled = true;
    };
  }, [chart, reactId]);

  if (hasError) {
    return (
      <pre className="mermaid-fallback" role="note">
        <code>{chart}</code>
      </pre>
    );
  }

  return (
    <div className="mermaid-scroll" aria-label="Rendered diagram">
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
