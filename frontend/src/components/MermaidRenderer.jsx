import React, { useEffect, useRef, useState } from 'react';
import mermaid from 'mermaid';
import { ZoomIn, ZoomOut, Maximize2, Move, Download, X } from 'lucide-react';

mermaid.initialize({
  startOnLoad: false,
  theme: 'neutral',
  securityLevel: 'loose',
  fontFamily: 'Outfit, sans-serif'
});

export default function MermaidRenderer({ chartDefinition }) {
  const [svgHtml, setSvgHtml] = useState('');
  const [scale, setScale] = useState(1);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
  const [isFullScreen, setIsFullScreen] = useState(false);
  
  const containerRef = useRef(null);
  const wrapperRef = useRef(null);
  const chartId = useRef(`mermaid-${Math.floor(Math.random() * 100000)}`);

  useEffect(() => {
    if (!chartDefinition) return;
    
    let cleanChart = chartDefinition.trim();
    
    // Extract block inside ```mermaid ... ``` if it exists
    const match = cleanChart.match(/```mermaid([\s\S]*?)```/);
    if (match) {
      cleanChart = match[1].trim();
    } else {
      // Fallback cleanups
      cleanChart = cleanChart.replace(/^```[a-zA-Z]*\n?([\s\S]*?)```/g, '$1');
      cleanChart = cleanChart.replace(/---$/, ''); // Remove trailing separator
      cleanChart = cleanChart.trim();
    }
    
    const renderChart = async () => {
      try {
        // Clear previous SVG
        setSvgHtml('');
        const { svg } = await mermaid.render(chartId.current, cleanChart);
        setSvgHtml(svg);
        
        // Reset zoom
        setScale(1);
        setPosition({ x: 0, y: 0 });
      } catch (err) {
        console.error("Mermaid parsing/rendering error:", err);
        setSvgHtml(`<div class="p-4 text-red-500 text-sm">Failed to parse diagram: ${err.message || err}</div>`);
      }
    };

    renderChart();
  }, [chartDefinition]);

  const handleZoomIn = () => setScale(prev => Math.min(prev + 0.15, 3));
  const handleZoomOut = () => setScale(prev => Math.max(prev - 0.15, 0.4));
  const handleReset = () => {
    setScale(1);
    setPosition({ x: 0, y: 0 });
  };

  const handleMouseDown = (e) => {
    if (e.target.closest('.mermaid-controls')) return;
    setIsDragging(true);
    setDragStart({ x: e.clientX - position.x, y: e.clientY - position.y });
  };

  const handleMouseMove = (e) => {
    if (!isDragging) return;
    setPosition({
      x: e.clientX - dragStart.x,
      y: e.clientY - dragStart.y
    });
  };

  const handleMouseUp = () => {
    setIsDragging(false);
  };

  const handleDownloadSVG = () => {
    if (!svgHtml) return;
    const blob = new Blob([svgHtml], { type: 'image/svg+xml' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'database-schema.svg';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mermaid-viewer" ref={containerRef}>
      <div className="mermaid-controls">
        <button className="mermaid-control-btn" onClick={handleZoomIn}>
          <ZoomIn size={14} /> Zoom In
        </button>
        <button className="mermaid-control-btn" onClick={handleZoomOut}>
          <ZoomOut size={14} /> Zoom Out
        </button>
        <button className="mermaid-control-btn" onClick={() => setIsFullScreen(true)}>
          <Maximize2 size={14} /> Full View
        </button>
        <button className="mermaid-control-btn" onClick={handleDownloadSVG}>
          <Download size={14} /> Export SVG
        </button>
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '11px', color: '#64748b' }}>
          <Move size={12} /> Drag to Pan / Scroll Wheel to Zoom
        </div>
      </div>
      
      <div 
        className="mermaid-canvas"
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
        style={{ cursor: isDragging ? 'grabbing' : 'grab' }}
      >
        {svgHtml ? (
          <div 
            ref={wrapperRef}
            className="mermaid-svg-wrapper"
            style={{
              transform: `translate(${position.x}px, ${position.y}px) scale(${scale})`,
            }}
            dangerouslySetInnerHTML={{ __html: svgHtml }}
          />
        ) : (
          <div className="pipeline-step running">Loading diagram...</div>
        )}
      </div>

      {/* Full View Modal Overlay */}
      {isFullScreen && (
        <div className="mermaid-fullscreen-overlay">
          <div className="mermaid-controls">
            <button className="mermaid-control-btn" onClick={handleZoomIn}>
              <ZoomIn size={14} /> Zoom In
            </button>
            <button className="mermaid-control-btn" onClick={handleZoomOut}>
              <ZoomOut size={14} /> Zoom Out
            </button>
            <button className="mermaid-control-btn" onClick={handleReset}>
              <Maximize2 size={14} /> Reset Zoom
            </button>
            <button className="mermaid-control-btn" onClick={handleDownloadSVG}>
              <Download size={14} /> Export SVG
            </button>
            <button className="mermaid-control-btn close-btn" onClick={() => setIsFullScreen(false)} style={{ background: '#ef4444', color: 'white', borderColor: '#ef4444' }}>
              <X size={14} /> Close Full View
            </button>
            <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '11px', color: '#64748b' }}>
              <Move size={12} /> Drag to Pan / Scroll Wheel to Zoom
            </div>
          </div>
          
          <div 
            className="mermaid-canvas"
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            onMouseLeave={handleMouseUp}
            style={{ cursor: isDragging ? 'grabbing' : 'grab', height: 'calc(100vh - 60px)', flexGrow: 1 }}
          >
            {svgHtml && (
              <div 
                ref={wrapperRef}
                className="mermaid-svg-wrapper"
                style={{
                  transform: `translate(${position.x}px, ${position.y}px) scale(${scale})`,
                }}
                dangerouslySetInnerHTML={{ __html: svgHtml }}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
