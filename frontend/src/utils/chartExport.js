/**
 * Render the SVG inside a Recharts container element to a high-DPI PNG download.
 * Used for embedding dashboard charts directly into the written assignment report.
 */
export async function exportChartContainerToPng(containerEl, filename = 'chart') {
  if (!containerEl) {
    throw new Error('Chart container is not ready for export.');
  }

  const svg =
    containerEl.querySelector('svg.recharts-surface') ||
    containerEl.querySelector('svg');
  if (!svg) {
    throw new Error('No chart SVG found to export.');
  }

  const rect = svg.getBoundingClientRect();
  const width = Math.max(Math.round(rect.width), Number(svg.getAttribute('width')) || 640);
  const height = Math.max(Math.round(rect.height), Number(svg.getAttribute('height')) || 320);

  const clone = svg.cloneNode(true);
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('width', String(width));
  clone.setAttribute('height', String(height));
  clone.setAttribute('viewBox', svg.getAttribute('viewBox') || `0 0 ${width} ${height}`);

  // Solid white backdrop so transparent charts stay readable inside Word/PDF reports.
  const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  bg.setAttribute('x', '0');
  bg.setAttribute('y', '0');
  bg.setAttribute('width', '100%');
  bg.setAttribute('height', '100%');
  bg.setAttribute('fill', '#ffffff');
  clone.insertBefore(bg, clone.firstChild);

  const serializer = new XMLSerializer();
  const svgString = serializer.serializeToString(clone);
  const svgBlob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(svgBlob);

  try {
    const img = await new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error('Failed to render chart SVG to image.'));
      image.src = url;
    });

    const scale = 2;
    const canvas = document.createElement('canvas');
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('Canvas 2D context unavailable.');
    }

    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, width, height);

    const pngUrl = canvas.toDataURL('image/png');
    const safeName = String(filename || 'chart')
      .replace(/[^a-z0-9_-]+/gi, '_')
      .replace(/^_+|_+$/g, '')
      .toLowerCase();

    const anchor = document.createElement('a');
    anchor.href = pngUrl;
    anchor.download = `${safeName || 'chart'}.png`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    URL.revokeObjectURL(url);
  }
}
