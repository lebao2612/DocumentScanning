import React from 'react';
import { ChartData, ThemeSpec } from '../types';

interface SlideChartVisualProps {
  chartData: ChartData;
  theme: ThemeSpec;
}

export const SlideChartVisual: React.FC<SlideChartVisualProps> = ({ chartData, theme }) => {
  const palette = [
    theme.primary,
    theme.secondary,
    theme.accent,
    '#10B981',
    '#EC4899',
    '#8B5CF6',
  ];

  const categories = chartData.categories || [];
  const seriesList =
    chartData.chart_type === 'pie'
      ? (chartData.series || []).slice(0, 1)
      : (chartData.series || []).slice(0, 4);

  if (!categories.length || !seriesList.length) {
    return (
      <div
        className="w-full h-full flex items-center justify-center text-xs italic"
        style={{ color: theme.text_secondary }}
      >
        Chưa có dữ liệu biểu đồ
      </div>
    );
  }

  const gridColor = theme.is_dark ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.10)';
  const axisTextColor = theme.text_secondary;
  const labelTextColor = theme.text_primary;

  // ========================================================
  // PIE CHART
  // ========================================================
  if (chartData.chart_type === 'pie') {
    const rawVals = categories.map((_, idx) => Math.max(0, Number(seriesList[0].values?.[idx] ?? 0)));
    const total = rawVals.reduce((a, b) => a + b, 0) || 1;
    const cx = 195;
    const cy = 148;
    const r = 112;
    let startAngle = -Math.PI / 2;

    const slices = categories.map((cat, idx) => {
      const val = rawVals[idx];
      const frac = val / total;
      const angle = frac * Math.PI * 2;
      const endAngle = startAngle + angle;
      const midAngle = startAngle + angle / 2;

      const x1 = cx + r * Math.cos(startAngle);
      const y1 = cy + r * Math.sin(startAngle);
      const x2 = cx + r * Math.cos(endAngle);
      const y2 = cy + r * Math.sin(endAngle);
      const largeArc = angle > Math.PI ? 1 : 0;

      const path =
        frac >= 0.999
          ? `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx - 0.01} ${cy - r} Z`
          : `M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2} Z`;

      const lx = cx + r * 0.65 * Math.cos(midAngle);
      const ly = cy + r * 0.65 * Math.sin(midAngle);
      startAngle = endAngle;

      return {
        cat,
        val,
        pct: Math.round(frac * 100),
        color: palette[idx % palette.length],
        path,
        lx,
        ly,
      };
    });

    return (
      <svg viewBox="0 0 560 300" className="w-full h-full" preserveAspectRatio="xMidYMid meet">
        {slices.map((sl, idx) => (
          <g key={idx}>
            <path
              d={sl.path}
              fill={sl.color}
              stroke={theme.card_bg}
              strokeWidth="2.5"
            />
            {sl.pct >= 7 && (
              <text
                x={sl.lx}
                y={sl.ly + 4}
                textAnchor="middle"
                fill="#FFFFFF"
                fontSize="13"
                fontWeight="700"
              >
                {sl.pct}%
              </text>
            )}
          </g>
        ))}

        {/* Right-side Legend */}
        <g transform="translate(345, 58)">
          {slices.map((sl, idx) => (
            <g key={idx} transform={`translate(0, ${idx * 34})`}>
              <rect x="0" y="0" width="14" height="14" rx="3.5" fill={sl.color} />
              <text
                x="22"
                y="11"
                fill={labelTextColor}
                fontSize="13"
                fontWeight="600"
              >
                {sl.cat.length > 20 ? `${sl.cat.slice(0, 19)}…` : sl.cat}
              </text>
              <text
                x="22"
                y="25"
                fill={axisTextColor}
                fontSize="11"
              >
                {sl.val} {chartData.unit || ''} ({sl.pct}%)
              </text>
            </g>
          ))}
        </g>
      </svg>
    );
  }

  // ========================================================
  // BAR & LINE CHARTS
  // ========================================================
  const allVals = seriesList.flatMap((s) =>
    categories.map((_, idx) => Number(s.values?.[idx] ?? 0))
  );
  const rawMax = Math.max(...allVals, 1);
  const maxVal = rawMax <= 10 ? Math.ceil(rawMax * 1.15) : Math.ceil((rawMax * 1.15) / 5) * 5;
  const minVal = Math.min(0, ...allVals);
  const span = Math.max(1, maxVal - minVal);

  const svgW = 560;
  const svgH = 300;
  const showLegend = seriesList.length > 1;
  const padLeft = 48;
  const padRight = 18;
  const padTop = 26;
  const padBottom = showLegend ? 62 : 40;
  const plotW = svgW - padLeft - padRight;
  const plotH = svgH - padTop - padBottom;

  const yPos = (val: number) => padTop + plotH - ((val - minVal) / span) * plotH;
  const ticks = 4;
  const yTicks = Array.from({ length: ticks + 1 }, (_, i) => minVal + (span * i) / ticks);

  const slotW = plotW / Math.max(1, categories.length);

  return (
    <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full h-full" preserveAspectRatio="xMidYMid meet">
      {/* Horizontal gridlines + Y labels */}
      {yTicks.map((tv, i) => {
        const y = yPos(tv);
        const formatted = Number.isInteger(tv) ? String(tv) : tv.toFixed(1);
        return (
          <g key={i}>
            <line
              x1={padLeft}
              y1={y}
              x2={svgW - padRight}
              y2={y}
              stroke={gridColor}
              strokeWidth="1"
              strokeDasharray={i === 0 ? undefined : '4 3'}
            />
            <text
              x={padLeft - 8}
              y={y + 4}
              textAnchor="end"
              fill={axisTextColor}
              fontSize="11.5"
              fontWeight="500"
            >
              {formatted}
            </text>
          </g>
        );
      })}

      {/* BAR CHART SERIES */}
      {chartData.chart_type === 'bar' && (() => {
        const nSer = seriesList.length;
        const groupPad = Math.min(18, slotW * 0.22);
        const barGap = nSer > 1 ? 4 : 0;
        const barW = Math.max(
          10,
          Math.min(48, (slotW - groupPad * 2 - barGap * (nSer - 1)) / Math.max(1, nSer))
        );
        const totalGroupW = barW * nSer + barGap * (nSer - 1);

        return categories.map((cat, cIdx) => {
          const groupLeft = padLeft + cIdx * slotW + (slotW - totalGroupW) / 2;
          return (
            <g key={cIdx}>
              {seriesList.map((ser, sIdx) => {
                const val = Number(ser.values?.[cIdx] ?? 0);
                const x = groupLeft + sIdx * (barW + barGap);
                const y = yPos(Math.max(val, 0));
                const zeroY = yPos(0);
                const h = Math.max(2, Math.abs(zeroY - y));
                const color = palette[sIdx % palette.length];
                return (
                  <g key={sIdx}>
                    <rect
                      x={x}
                      y={y}
                      width={barW}
                      height={h}
                      rx="4"
                      fill={color}
                    />
                    <text
                      x={x + barW / 2}
                      y={y - 6}
                      textAnchor="middle"
                      fill={labelTextColor}
                      fontSize="11.5"
                      fontWeight="700"
                    >
                      {val}
                    </text>
                  </g>
                );
              })}
              <text
                x={padLeft + cIdx * slotW + slotW / 2}
                y={padTop + plotH + 18}
                textAnchor="middle"
                fill={axisTextColor}
                fontSize="12"
                fontWeight="600"
              >
                {cat.length > 14 ? `${cat.slice(0, 13)}…` : cat}
              </text>
            </g>
          );
        });
      })()}

      {/* LINE CHART SERIES */}
      {chartData.chart_type === 'line' && (() => {
        const xOf = (cIdx: number) => padLeft + cIdx * slotW + slotW / 2;
        return (
          <>
            {seriesList.map((ser, sIdx) => {
              const color = palette[sIdx % palette.length];
              const pts = categories.map((_, cIdx) => {
                const val = Number(ser.values?.[cIdx] ?? 0);
                return { x: xOf(cIdx), y: yPos(val), val };
              });
              const pathD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');
              const areaD =
                seriesList.length === 1 && pts.length > 1
                  ? `${pathD} L ${pts[pts.length - 1].x} ${yPos(minVal)} L ${pts[0].x} ${yPos(minVal)} Z`
                  : '';

              return (
                <g key={sIdx}>
                  {areaD && <path d={areaD} fill={color} opacity="0.10" />}
                  <path
                    d={pathD}
                    fill="none"
                    stroke={color}
                    strokeWidth="3"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  {pts.map((p, pIdx) => (
                    <g key={pIdx}>
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r="5"
                        fill={theme.card_bg}
                        stroke={color}
                        strokeWidth="2.8"
                      />
                      <text
                        x={p.x}
                        y={p.y - 10}
                        textAnchor="middle"
                        fill={labelTextColor}
                        fontSize="11.5"
                        fontWeight="700"
                      >
                        {p.val}
                      </text>
                    </g>
                  ))}
                </g>
              );
            })}

            {categories.map((cat, cIdx) => (
              <text
                key={cIdx}
                x={xOf(cIdx)}
                y={padTop + plotH + 18}
                textAnchor="middle"
                fill={axisTextColor}
                fontSize="12"
                fontWeight="600"
              >
                {cat.length > 14 ? `${cat.slice(0, 13)}…` : cat}
              </text>
            ))}
          </>
        );
      })()}

      {/* BOTTOM LEGEND (multi-series) */}
      {showLegend && (
        <g transform={`translate(${padLeft}, ${svgH - 22})`}>
          {seriesList.map((ser, sIdx) => {
            const color = palette[sIdx % palette.length];
            const xOff = sIdx * Math.min(165, Math.floor(plotW / seriesList.length));
            return (
              <g key={sIdx} transform={`translate(${xOff}, 0)`}>
                <rect x="0" y="0" width="12" height="12" rx="3" fill={color} />
                <text x="18" y="10" fill={labelTextColor} fontSize="11.5" fontWeight="600">
                  {(ser.name || `Chuỗi ${sIdx + 1}`).slice(0, 22)}
                </text>
              </g>
            );
          })}
        </g>
      )}
    </svg>
  );
};
